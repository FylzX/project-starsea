from colorsys import hsv_to_rgb
from dataclasses import dataclass
from math import ceil, exp, hypot
from typing import Protocol


Rgb = tuple[int, int, int]


class LedOutput(Protocol):
    def write(self, frame: tuple[Rgb, ...]) -> None:
        """Receive RGB values ordered by cell ID starting at 1."""


class VirtualLedOutput:
    def __init__(self, draw):
        self.draw = draw

    def write(self, frame):
        self.draw(frame)


COLORS = {
    "Starsea": ((63, 255, 190), (43, 145, 255), (190, 149, 255)),
    "Aurora": ((91, 255, 161), (38, 220, 229), (132, 98, 255)),
    "Nebula": ((128, 77, 224), (235, 116, 242), (159, 126, 255)),
}


def color_at(palette, hue):
    if palette == "Rainbow":
        return tuple(channel * 255 for channel in hsv_to_rgb(hue % 1, 0.75, 1))
    colors = COLORS[palette]
    position = 2 * (hue % 1)
    section = int(position)
    weight = position - section
    return tuple(a + (b - a) * weight for a, b in zip(colors[section], colors[section + 1]))


@dataclass
class Ripple:
    x: float
    y: float
    start: float
    hue: float


class Lighting:
    def __init__(self, grid, settings):
        self.grid = grid
        self.settings = settings
        self.lit = set()
        self.ripples = []
        self.previous = {}
        self.previous_palms = {}
        self.last_frame = None

    def excite(self, cell, strength, hue, now):
        if strength >= cell.energy:
            cell.energy = strength
            cell.hue = hue
        cell.last_trigger = now
        self.lit.add(cell.id)

    def step(self, now, points, *, palms=None):
        dt = 0 if self.last_frame is None else max(0, now - self.last_frame)
        self.last_frame = now
        decay = exp(-dt / self.settings.afterglow)
        for cell_id in tuple(self.lit):
            cell = self.grid.cells[cell_id - 1]
            cell.energy *= decay
            if cell.energy < 0.002:
                cell.energy = 0
                self.lit.remove(cell_id)

        current = {}
        pitch = self.grid.geometry.pitch
        # Each trail uses short, evenly spaced deposits between consecutive samples.
        for key, (x, y) in points.items():
            if not self.grid.geometry.contains(x, y):
                continue
            current[key] = (x, y)
            hue = (0.10 + 0.72 * x / self.grid.geometry.width +
                   0.15 * y / self.grid.geometry.left_depth)
            old_x, old_y = self.previous.get(key, (x, y))
            distance = hypot(x - old_x, y - old_y)
            if key not in self.previous or distance > 220 or dt > 0.25:
                self.ripples.append(Ripple(x, y, now, hue))
                old_x, old_y, distance = x, y, 0
            count = max(1, ceil(distance / (pitch * 0.55)))
            for i in range(1, count + 1):
                self.deposit(old_x + (x - old_x) * i / count, old_y + (y - old_y) * i / count, hue, now)
        self.previous = current
        self.paint_palms(now, palms or {}, dt)
        self.ripples = [wave for wave in self.ripples if now - wave.start < 1.0][-40:]

        waves = {}
        for wave in self.ripples:
            age = now - wave.start
            radius = age * 455
            width = max(pitch, 28)
            for cell, distance in self.grid.near(wave.x, wave.y, radius + width):
                strength = 0.52 * (1 - age) ** 2 * max(0, 1 - abs(distance - radius) / width)
                if strength > waves.get(cell.id, (0, 0))[0]:
                    waves[cell.id] = (strength, wave.hue)

        frame = []
        for cell in self.grid.cells:
            strength, hue = waves.get(cell.id, (0, 0))
            if cell.energy >= strength:
                strength, hue = cell.energy, cell.hue
            elif not cell.active:
                cell.last_trigger = now
            cell.brightness = strength
            cell.active = strength >= 0.002
            if cell.active:
                cell.rgb = tuple(round(channel * strength * self.settings.brightness)
                                 for channel in color_at(self.settings.palette, hue))
            else:
                cell.rgb = (0, 0, 0)
            frame.append(cell.rgb)
        return tuple(frame)

    def deposit(self, x, y, hue, now):
        if not self.grid.geometry.contains(x, y):
            return
        radius = max(self.settings.radius, self.grid.geometry.pitch)
        for cell, distance in self.grid.near(x, y, radius):
            strength = (1 - distance / radius) ** 1.25
            if strength <= 0:
                continue
            self.excite_with_diffusion(cell, strength, hue, now)

    def paint_palms(self, now, palms, dt):
        current = {}
        margin = self.settings.radius * 0.20
        for key, outline in palms.items():
            xs, ys = zip(*outline)
            x, y = sum(xs) / len(xs), sum(ys) / len(ys)
            hue = (0.10 + 0.72 * x / self.grid.geometry.width +
                   0.15 * y / self.grid.geometry.left_depth)
            edges = []
            for (ax, ay), (bx, by) in zip(outline, (*outline[1:], outline[0])):
                dx, dy = bx - ax, by - ay
                length = hypot(dx, dy)
                edges.append((ax, ay, -dy / length, dx / length))

            cells = self.grid.in_bounds(min(xs) - margin, min(ys) - margin,
                                        max(xs) + margin, max(ys) + margin)
            for cell in cells:
                # The convex hull winds counterclockwise, so positive distances face inward.
                distance = min(nx * (cell.x - ax) + ny * (cell.y - ay)
                               for ax, ay, nx, ny in edges)
                if distance <= -margin:
                    continue
                strength = 1.0 if distance >= 0 else 0.55 * (1 + distance / margin) ** 2
                self.excite_with_diffusion(cell, strength, hue, now)
                current[key] = (x, y)

            old_x, old_y = self.previous_palms.get(key, (x, y))
            if key in current and (key not in self.previous_palms or
                                   hypot(x - old_x, y - old_y) > 220 or dt > 0.25):
                self.ripples.append(Ripple(x, y, now, hue))
        self.previous_palms = current

    def excite_with_diffusion(self, cell, strength, hue, now):
        self.excite(cell, strength, hue, now)
        spill = strength * self.settings.diffusion * 0.60
        if spill > 0.002:
            for neighbor in cell.neighbors:
                self.excite(self.grid.cells[neighbor - 1], spill, hue, now)
