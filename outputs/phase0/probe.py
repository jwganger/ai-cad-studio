"""Phase 0 kernel experiment. ALL dimensions are SYNTHETIC, not product data.

Run: python probe.py --out <scratch-directory>
No catalog files, production exports, cloud writes, AI, or application approvals.
"""
import argparse
import hashlib
import json
import math
import time
import unittest
from pathlib import Path

import cadquery as cq
import numpy as np
import trimesh

EPS = 1e-6  # numerical experiment threshold, NOT agreed manufacturing tolerance
OUT = None
METRICS = {}


def block(x, y, z, at=(0, 0, 0)):
    return cq.Workplane('XY').box(x, y, z, centered=False).translate(at).val()


def fixture(base_depth=40):
    # Synthetic two-hole base with thin upright. No resemblance/fit claim.
    base = block(60, base_depth, 4)
    for x in (10, 50):
        base = base.cut(cq.Solid.makeCylinder(2, 4, cq.Vector(x, 15, 0)))
    return base.fuse(block(40, 2, 26, (10, 28, 4))).clean()


def target(shape, y):
    # Semantic feature definition; never persist a positional face index.
    faces = [f for f in shape.Faces() if f.geomType() == 'PLANE'
             and abs(f.Center().y - y) < EPS
             and abs(f.Center().z - 17) < EPS
             and abs(f.Center().x - 30) < EPS
             and abs(f.Area() - 1040) < EPS
             and f.normalAt().y > 0.999]
    if len(faces) != 1:
        raise ValueError('Ambiguous or missing region; clarification required')
    return faces[0]


def thicken(shape, y, amount):
    if not math.isfinite(amount) or amount <= 0:
        raise ValueError('Invalid outward distance')
    face = target(shape, y)
    extra = cq.Solid.extrudeLinear(face.outerWire(), face.innerWires(),
                                  cq.Vector(0, amount, 0))
    return shape.fuse(extra).clean()


def difference(a, b):
    return a.cut(b).Volume() + b.cut(a).Volume()


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


class KernelProbe(unittest.TestCase):
    def test_01_editable_regeneration_and_locks(self):
        base = fixture()
        changed = thicken(base, 30, 2)
        self.assertTrue(base.isValid() and changed.isValid())
        self.assertEqual(len(changed.Solids()), 1)
        self.assertAlmostEqual(changed.Volume() - base.Volume(), 2080, places=5)
        # Full-volume comparisons, not a render or reused parameter assertion.
        protected = block(60, 40, 4)
        self.assertLess(difference(base.intersect(protected), changed.intersect(protected)), EPS)
        self.assertLess(base.cut(changed).Volume(), EPS)
        allowed = block(40, 2, 26, (10, 30, 4))
        self.assertLess(difference(changed.cut(base), allowed), EPS)
        cylinders = [f for f in changed.Faces() if f.geomType() == 'CYLINDER']
        self.assertEqual(len(cylinders), 2)
        centers = sorted([f.Center().x for f in cylinders])
        self.assertAlmostEqual(centers[1] - centers[0], 40, places=5)
        for f in cylinders:
            self.assertAlmostEqual(f.Area(), 2 * math.pi * 2 * 4, places=5)
        self.assertAlmostEqual(target(changed, 32).Center().y, 32)
        # Rebuild/re-edit with a changed parameter; retain analytic solid source.
        rebuilt = thicken(fixture(), 30, 3)
        self.assertAlmostEqual(target(rebuilt, 33).Center().y, 33)
        METRICS['synthetic_protected_region_difference_mm3'] = difference(
            base.intersect(protected), changed.intersect(protected))
        METRICS['synthetic_added_volume_mm3'] = changed.Volume() - base.Volume()

    def test_02_step_import_edit_and_original_bytes(self):
        src = OUT / 'SYNTHETIC_original.step'
        base = fixture()
        cq.exporters.export(base, str(src))
        before = digest(src)
        imported = cq.importers.importStep(str(src)).val()
        self.assertTrue(imported.isValid())
        self.assertLess(difference(base, imported), EPS)
        edited = thicken(imported, 30, 2)
        dest = OUT / 'SYNTHETIC_edited.step'
        cq.exporters.export(edited, str(dest))
        restored = cq.importers.importStep(str(dest)).val()
        self.assertTrue(restored.isValid())
        self.assertLess(difference(edited, restored), EPS)
        self.assertEqual(before, digest(src))
        self.assertAlmostEqual(target(restored, 32).Center().y, 32)
        # A second direct solid edit from persisted STEP.
        self.assertAlmostEqual(target(thicken(restored, 32, 1), 33).Center().y, 33)
        METRICS['synthetic_step_roundtrip_difference_mm3'] = difference(base, imported)

    def test_03_render_triangle_mapping(self):
        for shape, y in ((fixture(), 30), (thicken(fixture(), 30, 2), 32)):
            face = target(shape, y)
            vertices, triangles = face.tessellate(0.05, 0.1)
            self.assertGreater(len(triangles), 0)
            # Per-face tessellation carries semantic ID for every derived triangle.
            for tri in triangles:
                centroid = sum((vertices[i].y for i in tri)) / 3
                self.assertAlmostEqual(centroid, y, places=6)
        # Deliberately ambiguous geometry must fail closed.
        duplicated = cq.Compound.makeCompound([fixture(), fixture()])
        with self.assertRaises(ValueError):
            target(duplicated, 30)
        with self.assertRaises(ValueError):
            target(fixture(), 32)

    def test_04_stl_numeric_fidelity(self):
        shape = thicken(fixture(), 30, 2)
        path = OUT / 'SYNTHETIC_NOT_FOR_PRINT.stl'
        shape.exportStl(str(path), tolerance=0.02, angularTolerance=0.1, relative=False)
        mesh = trimesh.load_mesh(path)
        self.assertTrue(mesh.is_watertight)
        self.assertTrue(mesh.is_winding_consistent)
        self.assertTrue(mesh.is_volume)
        np.testing.assert_allclose(mesh.bounds, [[0, 0, 0], [60, 40, 30]], atol=1e-5)
        error = abs(mesh.volume - shape.Volume()) / shape.Volume()
        self.assertLess(error, 0.001)  # fixture-only threshold
        METRICS['synthetic_stl_relative_volume_error'] = error
        METRICS['synthetic_stl_bounds_mm'] = mesh.bounds.tolist()
        METRICS['synthetic_stl_triangles'] = len(mesh.faces)

    def test_05_lock_violation_is_detectable(self):
        base = fixture()
        damaged = base.cut(block(5, 5, 4, (20, 10, 0)))
        protected = block(60, 40, 4)
        self.assertGreater(difference(base.intersect(protected), damaged.intersect(protected)), 99)
        for amount in (0, -2, float('nan'), float('inf')):
            with self.assertRaises(ValueError):
                thicken(base, 30, amount)

    def test_06_merged_region_fails_closed(self):
        # Regression for the original failed trial: coplanar merging changes
        # the face extent. Never silently thicken the newly merged base face.
        with self.assertRaises(ValueError):
            thicken(fixture(base_depth=30), 30, 2)


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--out', required=True)
    args = parser.parse_args()
    OUT = Path(args.out).resolve()
    OUT.mkdir(parents=True, exist_ok=True)
    started = time.perf_counter()
    result = unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromTestCase(KernelProbe))
    report = {'evidence': 'SYNTHETIC ONLY; no real product acceptance',
              'cadquery_version': cq.__version__, 'tests_run': result.testsRun,
              'failures': len(result.failures), 'errors': len(result.errors),
              'elapsed_seconds': time.perf_counter() - started, 'metrics': METRICS}
    (OUT / 'test-results.json').write_text(json.dumps(report, indent=2), encoding='utf-8')
    raise SystemExit(0 if result.wasSuccessful() else 1)
