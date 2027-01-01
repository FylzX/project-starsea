from math import isfinite


def _quad(points):
    if len(points) != 4 or any(len(p) != 2 or not all(map(isfinite, p)) for p in points):
        raise ValueError("校准需要四个有效坐标")
    turns = []
    for i, (x, y) in enumerate(points):
        a, b = points[(i + 1) % 4], points[(i + 2) % 4]
        turns.append((a[0] - x) * (b[1] - y) - (a[1] - y) * (b[0] - x))
    if not (all(t > 1e-7 for t in turns) or all(t < -1e-7 for t in turns)):
        raise ValueError("请依次选择四个不同的凸四边形角点")


class Homography:
    def __init__(self, source, target):
        _quad(source)
        _quad(target)
        # Recenter on the first point so the fixed denominator coefficient can be 1.
        self.origin = source[0]
        rows = []
        for (x, y), (u, v) in zip(source, target):
            x, y = x - self.origin[0], y - self.origin[1]
            rows.extend([[x, y, 1, 0, 0, 0, -u * x, -u * y, u],
                         [0, 0, 0, x, y, 1, -v * x, -v * y, v]])
        for i in range(8):
            pivot = max(range(i, 8), key=lambda j: abs(rows[j][i]))
            rows[i], rows[pivot] = rows[pivot], rows[i]
            divisor = rows[i][i]
            if abs(divisor) < 1e-10:
                raise ValueError("校准点无法计算透视变换")
            rows[i] = [value / divisor for value in rows[i]]
            for j in range(8):
                if j != i:
                    factor = rows[j][i]
                    rows[j] = [a - factor * b for a, b in zip(rows[j], rows[i])]
        self.coefficients = tuple(row[-1] for row in rows)

    def map(self, x, y):
        x, y = x - self.origin[0], y - self.origin[1]
        a, b, c, d, e, f, g, h = self.coefficients
        scale = g * x + h * y + 1
        if scale <= 1e-9:
            return None
        return (a * x + b * y + c) / scale, (d * x + e * y + f) / scale
