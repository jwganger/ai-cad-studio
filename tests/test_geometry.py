import math
import tempfile
import unittest
from pathlib import Path

import cadquery as cq
import trimesh
from fit_review import envelope
from print_review import Process, inspect_file, intersection_review, mesh_review, review
from studio_checks import check


def plate(wall):
    # Two holes on fixed machine coordinates. Only the back wall moves.
    base = cq.Workplane().box(60, 40, 4, centered=False)
    web = cq.Workplane().box(60, wall, 14, centered=False).translate((0, 40 - wall, 4))
    return base.union(web).cut(
        cq.Workplane().pushPoints([(10, 10), (50, 10)]).circle(2.5).extrude(5)
    )


class Geometry(unittest.TestCase):
    def test_local_edit(self):
        before = plate(3)
        after = plate(5)
        self.assertAlmostEqual(after.val().Volume() - before.val().Volume(), 60 * 2 * 14, places=5)
        with tempfile.TemporaryDirectory() as tmp:
            step = str(Path(tmp) / "angle.step")
            stl = str(Path(tmp) / "angle.stl")
            cq.exporters.export(after, step)
            reopened = cq.importers.importStep(step)
            for model in (before, after, reopened):
                self.assertTrue(model.val().isValid())
                holes = sorted(
                    (
                        round(e.Center().x, 5),
                        round(e.Center().y, 5),
                        round(e.radius() * 2, 5),
                    )
                    for e in model.edges("%CIRCLE").vals()
                )
                self.assertEqual(holes, [(10, 10, 5)] * 2 + [(50, 10, 5)] * 2)
            self.assertAlmostEqual(reopened.val().Volume(), after.val().Volume(), places=5)
            self.assertFalse(reopened.val().isInside((20, 34.9, 10)))
            self.assertTrue(reopened.val().isInside((20, 35.1, 10)))
            cq.exporters.export(reopened, stl, tolerance=0.005, angularTolerance=0.05)
            mesh = trimesh.load_mesh(stl)
            self.assertEqual(mesh_review(mesh, (60, 40, 18), 0.01), [])
            self.assertLess(abs(mesh.volume - after.val().Volume()) / after.val().Volume(), 0.0001)
            for x in (10, 50):
                points = [v for v in mesh.vertices if abs(v[0] - x) < 3 and abs(v[1] - 10) < 3]
                self.assertGreater(len(points), 20)
                self.assertLess(
                    max(abs(math.hypot(p[0] - x, p[1] - 10) - 2.5) for p in points),
                    0.001,
                )

    def test_crossings(self):
        cube = trimesh.creation.box()
        self.assertEqual(
            intersection_review(cube + cube.copy().apply_translation((0.4, 0.5, 0.6))), "crossing"
        )
        self.assertEqual(intersection_review(cube, 0), "incomplete")
        with self.assertRaises(ValueError):
            intersection_review(trimesh.Trimesh())
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "check.stl"
            with self.assertRaises(ValueError):
                inspect_file(path, (1, 1, 1), 0)
            cube.export(path)
            result = inspect_file(path, (1, 1, 1), 0)
            self.assertFalse(result["issues"])
            self.assertEqual(result["intersection_review"], "no nonadjacent crossing detected")

    def test_bad_mesh(self):
        cube = trimesh.creation.box()
        for bad in (cube.copy(),):
            bad.invert()
            self.assertIn("check normals", mesh_review(bad, (1, 1, 1), 0))
        duplicate = cube.copy()
        duplicate.faces = list(cube.faces) + [cube.faces[0], [1, 1, 1]]
        self.assertGreaterEqual(len(mesh_review(duplicate, (25.4, 1, 1), 0)), 4)
        other = cube.copy().apply_translation((2, 0, 0))
        self.assertTrue(mesh_review(cube + other, (3, 1, 1), 0))
        with self.assertRaises(ValueError):
            mesh_review(trimesh.Trimesh(), (1, 1, 1), 0)
        with self.assertRaises(ValueError):
            mesh_review(cube, (1, 1, 1), -1)

    def test_sweep(self):
        fixed = (0, 0, 3, 1, 1, 4)
        moving = (0, 0, 0, 1, 1, 1)
        self.assertEqual(envelope(fixed, moving, "+Z", 10), (2, 4))
        self.assertIsNone(envelope(fixed, moving, "-Z", 10))
        self.assertIsNone(envelope((2, 0, 3, 3, 1, 4), moving, "+Z", 10))
        for axis, box in [("+Q", fixed), ("+Z", (0,) * 6)]:
            with self.assertRaises(ValueError):
                envelope(box, moving, axis, 10)
        a = cq.Workplane().box(1, 1, 1).val()
        for axis, z in [("+Z", -3), ("-Z", 7)]:
            result = check(a.wrapped, a.translate((0, 0, z)).wrapped, axis, 10, 1)
            self.assertEqual(result["first_hit"], 1)
            self.assertAlmostEqual(result["samples"][1]["overlap"], 1, places=5)
            self.assertEqual(result["samples"][0]["overlap"], 0)
            self.assertEqual(result["samples"][-1]["overlap"], 0)
        self.assertAlmostEqual(check(a.wrapped, a.translate((0, 0, 1)).wrapped)["area"], 1)

    def test_process(self):
        p = Process("PETG", (100, 100, 100), 0.4, 1, 10, 45, 1, 0.2, 0.1)
        mesh = trimesh.creation.box()
        ok = review(
            mesh,
            p,
            dict(
                wall=2,
                feature=1,
                hardware_gap=0.3,
                bridge=0,
                cross_layer_load=0,
                sharp_transition=0,
                assembly_interference=0,
            ),
            {"PETG"},
        )
        self.assertFalse(ok["unknown"] or ok["review"] or ok["production_approved"])
        issues = review(
            trimesh.creation.box(extents=(120, 1, 1)),
            p,
            dict(wall=0.6, feature=0.2, hardware_gap=0.1, bridge=20),
            {"TPU"},
        )
        self.assertEqual(len(issues["review"]), 6)
        self.assertEqual(len(issues["unknown"]), 3)
        self.assertGreater(
            review(trimesh.creation.icosphere(), p, {}, set())["downward_fraction"], 0
        )
        with self.assertRaises(ValueError):
            review(mesh, p, dict(wall=-1), set())
        with self.assertRaises(ValueError):
            Process("", (1, 1, 1), 1, 1, 0, 0, 0, 0, 0)
