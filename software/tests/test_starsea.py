from math import exp, hypot
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from src.starsea.calibration import Homography
from src.starsea.camera import PalmTracker
from src.starsea.geometry import Geometry, Grid
from src.starsea.lighting import Lighting
from src.starsea.settings import Calibration, CameraSettings, Effects, Settings


class GeometryTests(unittest.TestCase):
    def test_l_shape_and_tangent_arc(self):
        g = Geometry()
        for point in ((0, 0), (1600, 700), (800, 700), (600, 900), (600, 1140), (625, 790)):
            self.assertTrue(g.contains(*point), point)
        for point in ((801, 701), (601, 901), (775, 725), (1000, 1100)):
            self.assertFalse(g.contains(*point), point)

    def test_grid_cells_and_neighbors(self):
        grid = Grid(Geometry())
        self.assertGreater(len(grid.cells), 1600)
        self.assertLess(len(grid.cells), 1900)
        for i, cell in enumerate(grid.cells, 1):
            self.assertEqual(cell.id, i)
            self.assertTrue(all(grid.geometry.contains(*point) for point in cell.vertices))
            self.assertLessEqual(len(cell.neighbors), 6)
            for id_ in cell.neighbors:
                neighbor = grid.cells[id_ - 1]
                self.assertIn(i, neighbor.neighbors)
                self.assertAlmostEqual(hypot(cell.x - neighbor.x, cell.y - neighbor.y), 30)


class MappingTests(unittest.TestCase):
    def test_perspective_round_trip(self):
        image = [(0.12, 0.08), (0.89, 0.15), (0.78, 0.73), (0.18, 0.91)]
        table = Geometry().reference_points()
        to_table, to_image = Homography(image, table), Homography(table, image)
        for source, expected in zip(image, table):
            for value, target in zip(to_table.map(*source), expected):
                self.assertAlmostEqual(value, target)
        self.assertAlmostEqual(to_image.map(*to_table.map(0.4, 0.55))[0], 0.4)
        self.assertAlmostEqual(to_image.map(*to_table.map(0.4, 0.55))[1], 0.55)

    def test_invalid_quad(self):
        with self.assertRaises(ValueError):
            Homography([(0, 0), (1, 1), (1, 0), (0, 1)], Geometry().reference_points())

    def test_two_hands_loss_and_reappearance(self):
        tracker = PalmTracker()
        transform = Homography([(0, 0), (1, 0), (1, 1), (0, 1)], Geometry().reference_points())
        first_hand = [(0.20, 0.36)] * 21
        second_hand = [(0.60, 0.46)] * 21
        for hand, offset_x, offset_y in ((first_hand, 0, 0), (second_hand, 0.4, 0.1)):
            for index, (x, y) in {1: (0.16, 0.32), 5: (0.16, 0.23), 9: (0.19, 0.22),
                                  13: (0.23, 0.23), 17: (0.26, 0.25)}.items():
                hand[index] = (x + offset_x, y + offset_y)
        hands = (first_hand, second_hand)
        first = tracker.update(hands, 1, transform, 0.45)
        self.assertEqual(len(first), 2)
        first_hand[8] = (0.17, 0.03)
        self.assertEqual(first, tracker.update(hands[::-1], 1.1, transform, 0.45))
        self.assertFalse(tracker.update((), 1.15, transform, 0.45))
        self.assertEqual(len(tracker.update(hands, 2, transform, 0.45)), 2)
        self.assertTrue(all(key >= 2 for key in tracker.tracks))


class LightingTests(unittest.TestCase):
    def test_afterglow_is_frame_rate_independent(self):
        for hz in (15, 30, 60):
            grid = Grid(Geometry())
            cell = grid.cells[100]
            effects = Effects(afterglow=2)
            lights = Lighting(grid, effects)
            lights.step(0, {"finger": (cell.x, cell.y)})
            self.assertEqual(cell.brightness, 1)
            for tick in range(1, hz + 1):
                lights.step(tick / hz, {})
            self.assertAlmostEqual(cell.brightness, exp(-0.5))
            self.assertTrue(cell.active)

    def test_palm_fills_the_whole_region_and_keeps_afterglow(self):
        grid = Grid(Geometry())
        lights = Lighting(grid, Effects(afterglow=2, diffusion=0, radius=20))
        palm = ((255, 250), (405, 250), (405, 400), (255, 400))
        inside = [c for c in grid.cells if 255 < c.x < 405 and 250 < c.y < 400]
        outside = next(c for c in grid.cells if 315 < c.x < 345 and 175 < c.y < 200)
        self.assertGreater(len(inside), 16)
        lights.step(0, {}, palms={0: palm})
        self.assertTrue(all(c.energy == 1 for c in inside))
        self.assertEqual(outside.energy, 0)
        self.assertEqual(len(lights.ripples), 1)
        lights.step(1, {})
        self.assertTrue(all(abs(c.energy - exp(-0.5)) < 1e-9 for c in inside))

    def test_diffusion_reaches_neighbor(self):
        grid = Grid(Geometry())
        cell = grid.cells[110]
        lights = Lighting(grid, Effects(radius=20, diffusion=1))
        lights.step(0, {"finger": (cell.x, cell.y)})
        self.assertTrue(all(grid.cells[id_ - 1].brightness > 0 for id_ in cell.neighbors))


class SettingsTests(unittest.TestCase):
    def test_configuration_round_trip(self):
        g = Geometry()
        camera = CameraSettings(index=2, rotation=90)
        calibrate = Calibration([[0, 0], [1, 0], [1, 1], [0, 1]],
                                [list(point) for point in g.reference_points()],
                                list(camera.signature((720, 1280))))
        original = Settings(g, Effects(palette="Nebula", brightness=0.5), camera, calibrate)
        with TemporaryDirectory() as folder:
            path = Path(folder) / "config" / "sample.json"
            original.save(path)
            self.assertEqual(Settings.load(path), original)
            original.effects.brightness = 0.25
            original.save(path)
            self.assertEqual(Settings.load(path), original)
            self.assertEqual(list(path.parent.iterdir()), [path])


if __name__ == "__main__":
    unittest.main()
