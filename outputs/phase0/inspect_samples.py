"""Read-only source inspection; writes only isolated task copies and reports."""
import hashlib
import json
import shutil
import time
from collections import Counter
from pathlib import Path
import cadquery as cq
import trimesh

ROOT = Path("C:/Users/<user>/OneDrive/Documents/STL's")
WORK = Path('work/real-samples').resolve()
WORK.mkdir(parents=True, exist_ok=True)
REPORT = Path('outputs/phase0')
SAMPLES = [
    'Dewalt Charger Hangers/DCB115 Hanger Base Printer 3.stl',
    'Dewalt Charger Hangers/DCB115 Hanger Clasp Printer 3.stl',
    'Bosch Battery Holder 1.stl',
    'Milwaukee Packout/Milwaukee Packout Cleat.stl',
    'Milwaukee Packout/Milwaukee Packout Base.stl',
    'Milwaukee Packout/Milwaukee Packout Installation Inserts/Milwaukee 48-22-8435 5 bin Base 2 v2.stl',
    'Dewalt Foldable Hose Hanger Bracket.step',
]

def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()

results = []
for name in SAMPLES:
    started = time.perf_counter()
    src = ROOT / name
    entry = {'path': name, 'identity_status': 'filename candidate; owner verification pending'}
    try:
        before = sha(src)
        dest = WORK / name
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(src, dest)
        assert sha(dest) == before
        entry['sha256'] = before
        if src.suffix == '.stl':
            mesh = trimesh.load_mesh(dest)
            entry.update(classification='mesh reference; reconstruction needed for semantic editable CAD',
                         units='not declared in STL; physical scale unverified',
                         bounds_file_units=mesh.bounds.tolist(), extents_file_units=mesh.extents.tolist(),
                         triangles=len(mesh.faces), watertight=bool(mesh.is_watertight),
                         winding_consistent=bool(mesh.is_winding_consistent),
                         components=len(mesh.split(only_watertight=False)))
        else:
            shape = cq.importers.importStep(str(dest)).val()
            bb = shape.BoundingBox()
            entry.update(classification='imported B-rep solid; original feature history unavailable',
                         valid=shape.isValid(), solids=len(shape.Solids()), faces=len(shape.Faces()),
                         volume=shape.Volume(), extents=[bb.xlen, bb.ylen, bb.zlen],
                         surface_types=dict(Counter(f.geomType() for f in shape.Faces())))
            # Exercise a planar direct edit, chosen deterministically for a kernel trial.
            # It is NOT a user-requested product revision and never enters the catalog.
            planar = sorted([f for f in shape.Faces() if f.geomType() == 'PLANE'], key=lambda f: f.Area(), reverse=True)
            face = planar[0]
            normal = face.normalAt()
            extra = cq.Solid.extrudeLinear(face.outerWire(), face.innerWires(), normal.multiply(2))
            edited = shape.fuse(extra).clean()
            entry['experimental_planar_edit'] = {'distance': 2, 'valid': edited.isValid(),
                'solids': len(edited.Solids()), 'added_volume': edited.Volume() - shape.Volume(),
                'removed_volume': shape.cut(edited).Volume(), 'selected_area': face.Area(),
                'normal': normal.toTuple(), 'scope': 'unapproved scratch feasibility edit only'}
            edited_path = dest.with_name('EXPERIMENT_NOT_APPROVED.step')
            cq.exporters.export(edited, str(edited_path))
            restored = cq.importers.importStep(str(edited_path)).val()
            entry['roundtrip_symmetric_difference'] = edited.cut(restored).Volume() + restored.cut(edited).Volume()
            entry['roundtrip_volume_delta'] = abs(edited.Volume() - restored.Volume())
            entry['roundtrip_check_passed'] = entry['roundtrip_symmetric_difference'] < 1e-6
            entry['validation_note'] = 'A failed Boolean comparison is a gate failure even if total volumes agree; investigate before architecture approval.'
        entry['source_unchanged'] = sha(src) == before
        assert entry['source_unchanged']
    except Exception as exc:
        entry['error'] = str(exc)
    entry['elapsed_seconds'] = time.perf_counter() - started
    results.append(entry)
    print(json.dumps(entry), flush=True)
(REPORT / 'sample-inspection.json').write_text(json.dumps(results, indent=2), encoding='utf-8')
