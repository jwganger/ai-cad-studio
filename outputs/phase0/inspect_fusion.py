"""Check archived native-source evidence against reimported body exports."""
from pathlib import Path
import hashlib
import json
import sys
import cadquery as cq

BASE = Path(__file__).resolve().parent
EVIDENCE = BASE / 'source-evidence' / 'components'
native = json.loads((EVIDENCE / 'native-inspection.json').read_text())
rows = []
for document in native:
    for component in document['components']:
        for exported in component.get('body_exports', []):
            body = component['bodies'][exported['body_index']]
            path = EVIDENCE / exported['file']
            before = hashlib.sha256(path.read_bytes()).hexdigest()
            row = {'document': document['document'], 'version': document['saved_version'],
                   'component': component['name'], 'body': body['name'], 'file': path.name,
                   'sha256': before, 'native_volume_mm3': body['volume_mm3']}
            try:
                shape = cq.importers.importStep(str(path)).val()
                bb = shape.BoundingBox()
                bounds = [[bb.xmin, bb.ymin, bb.zmin], [bb.xmax, bb.ymax, bb.zmax]]
                row.update(valid=shape.isValid(), solids=len(shape.Solids()), faces=len(shape.Faces()),
                           volume_mm3=shape.Volume(), bounds_mm=bounds,
                           relative_native_volume_delta=abs(shape.Volume()-body['volume_mm3'])/body['volume_mm3'],
                           maximum_native_bound_delta_mm=max(abs(bounds[i][j]-body['bounds_mm'][i][j]) for i in range(2) for j in range(3)))
                # Necessary, deliberately strict identity sanity check, not a physical tolerance.
                if shape.isValid():
                    reloaded = cq.importers.importStep(str(path)).val()
                    diff = shape.cut(reloaded)
                    row['identity_cut'] = {'valid': diff.isValid(), 'solids': len(diff.Solids()), 'volume': diff.Volume()}
                    row['identity_passed'] = diff.isValid() and abs(diff.Volume()) < 1e-6
                else:
                    row['identity_passed'] = False
                row['import_gate_passed'] = row['valid'] and row['solids'] == 1 and row['identity_passed']
            except Exception as exc:
                row.update(error=str(exc), import_gate_passed=False)
            row['source_copy_unchanged'] = hashlib.sha256(path.read_bytes()).hexdigest() == before
            rows.append(row)
            print(json.dumps(row), flush=True)
report = {'source_documents_unmodified': all(not d['modified_before'] and not d['modified_after'] for d in native),
          'bodies': rows, 'all_import_gates_passed': bool(rows) and all(r['import_gate_passed'] and r['source_copy_unchanged'] for r in rows),
          'note': 'Native numeric dimensions are source evidence, not owner-approved standards or physical fit.'}
(BASE / 'fusion-inspection.json').write_text(json.dumps(report, indent=2), encoding='utf-8')
sys.exit(0 if report['all_import_gates_passed'] else 1)
