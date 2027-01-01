from dataclasses import dataclass
from math import ceil, cos, floor, hypot, pi, sin, sqrt


@dataclass(frozen=True)
class Geometry:
    width: float = 1600
    main_depth: float = 700
    right_edge: float = 800
    left_depth: float = 1140
    left_end: float = 600
    pitch: float = 30

    def __post_init__(self):
        if not all(0 < value <= 5000 for value in vars(self).values()):
            raise ValueError("所有桌面尺寸须大于 0 且不超过 5000 mm")
        if not (self.left_end < self.width - self.right_edge and
                self.left_depth >= self.main_depth + self.radius):
            raise ValueError("桌面尺寸无法容纳内凹圆弧")
        if self.width * self.left_depth / self.pitch ** 2 > 10000:
            raise ValueError("六边形尺寸过小，请增大对边距")

    @property
    def radius(self):
        return self.width - self.right_edge - self.left_end

    def contains(self, x, y):
        if not (-1e-8 <= x <= self.width + 1e-8 and -1e-8 <= y <= self.left_depth + 1e-8):
            return False
        if y <= self.main_depth or x <= self.left_end:
            return True
        cx, cy = self.width - self.right_edge, self.main_depth + self.radius
        return x <= cx and y <= cy and hypot(x - cx, y - cy) >= self.radius - 1e-8

    def outline(self):
        cx, cy = self.width - self.right_edge, self.main_depth + self.radius
        arc = [(cx + self.radius * cos(-pi / 2 - i * pi / 64),
                cy + self.radius * sin(-pi / 2 - i * pi / 64)) for i in range(33)]
        return [(0, 0), (self.width, 0), (self.width, self.main_depth),
                *arc, (self.left_end, self.left_depth), (0, self.left_depth)]

    def reference_points(self):
        return [(0, 0), (self.width, 0), (self.width, self.main_depth), (0, self.main_depth)]


@dataclass
class Cell:
    id: int
    x: float
    y: float
    vertices: tuple
    neighbors: tuple = ()
    rgb: tuple = (0, 0, 0)
    brightness: float = 0
    active: bool = False
    last_trigger: float = float("-inf")
    energy: float = 0
    hue: float = 0


class Grid:
    def __init__(self, geometry):
        self.geometry = geometry
        self.cells = []
        self.buckets = {}
        lattice = {}
        pitch = geometry.pitch
        row_height = pitch * sqrt(3) / 2
        radius = pitch / sqrt(3)
        offsets = [(radius * cos(pi / 6 + i * pi / 3),
                    radius * sin(pi / 6 + i * pi / 3)) for i in range(6)]
        for row in range(ceil(geometry.left_depth / row_height)):
            y = radius + row * row_height
            for col in range(ceil(geometry.width / pitch)):
                x = pitch * (col + 0.5 + 0.5 * (row % 2))
                vertices = tuple((x + dx, y + dy) for dx, dy in offsets)
                if not all(geometry.contains(*point) for point in vertices):
                    continue
                # A straight hex edge can cross the cutout even if both ends fit.
                if any(self.crosses_arc(a, b) for a, b in zip(vertices, (*vertices[1:], vertices[0]))):
                    continue
                cell = Cell(len(self.cells) + 1, x, y, vertices)
                self.cells.append(cell)
                lattice[row, col] = cell.id
                self.buckets.setdefault((floor(x / pitch), floor(y / pitch)), []).append(cell)
        if not self.cells:
            raise ValueError("当前桌面尺寸无法容纳完整六边形")
        for (row, col), cell_id in lattice.items():
            shift = row % 2
            adjacent = [(row, col - 1), (row, col + 1),
                        (row - 1, col + shift - 1), (row - 1, col + shift),
                        (row + 1, col + shift - 1), (row + 1, col + shift)]
            self.cells[cell_id - 1].neighbors = tuple(lattice[p] for p in adjacent if p in lattice)

    def crosses_arc(self, a, b):
        g = self.geometry
        cx, cy = g.width - g.right_edge, g.main_depth + g.radius
        dx, dy = b[0] - a[0], b[1] - a[1]
        t = ((cx - a[0]) * dx + (cy - a[1]) * dy) / (dx * dx + dy * dy)
        return 0 < t < 1 and not g.contains(a[0] + t * dx, a[1] + t * dy)

    def in_bounds(self, left, top, right, bottom):
        pitch = self.geometry.pitch
        x0, x1 = max(0, left), min(self.geometry.width, right)
        y0, y1 = max(0, top), min(self.geometry.left_depth, bottom)
        for col in range(floor(x0 / pitch), floor(x1 / pitch) + 1):
            for row in range(floor(y0 / pitch), floor(y1 / pitch) + 1):
                for cell in self.buckets.get((col, row), ()):
                    if x0 <= cell.x <= x1 and y0 <= cell.y <= y1:
                        yield cell

    def near(self, x, y, radius):
        for cell in self.in_bounds(x - radius, y - radius, x + radius, y + radius):
            distance = hypot(cell.x - x, cell.y - y)
            if distance <= radius:
                yield cell, distance
