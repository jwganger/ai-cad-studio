"""Read-only Phase 0 region-isolation experiment; no approved geometry output."""
import hashlib,json
from pathlib import Path
import cadquery as cq

src=Path('outputs/phase0/source-evidence/components/DCB115_Hanger_2_DCB115_Hanger_body_1.step')
before=hashlib.sha256(src.read_bytes()).hexdigest()
s=cq.importers.importStep(str(src)).val()
# 29 and 33.5 mm are measured source seams, not invented part dimensions.
# Clipping boxes merely probe these source regions; they are not feature edits.
rows=[]
for name,y in [('upper_curve_near_end',-30),('upper_curve_far_end',-160)]:
    box=cq.Workplane('XY').box(50,40,35,centered=False).translate((50,y,28)).val()
    r={'region':name,'scope':'diagnostic candidate region around owner-described curve base'}
    try:
        part=s.intersect(box)
        r.update(valid=part.isValid(),solids=len(part.Solids()),volume=part.Volume())
        copy=part.copy()
        diff=part.cut(copy)
        r['identity_difference']={'valid':diff.isValid(),'volume':diff.Volume(),'solids':len(diff.Solids())}
        r['passed']=r['valid'] and r['solids']==1 and diff.isValid() and abs(diff.Volume())<1e-6
    except Exception as exc:
        r.update(error=str(exc),passed=False)
    rows.append(r)
result={'owner_description':'the base of the two highest curves',
        'source_sha256':before,'source_unchanged':hashlib.sha256(src.read_bytes()).hexdigest()==before,
        'regions':rows,'edit_performed':False,
        'note':'No local region is accepted from an invalid parent solely because a Boolean returned geometry. Source fidelity and interface preservation remain required.'}
Path('outputs/phase0/dcb-target-region-check.json').write_text(json.dumps(result,indent=2))
print(json.dumps(result,indent=2))
