"""Phase 0 real cleat lock proof. Trial additions are not proposed product dimensions."""
import cadquery as cq,json,hashlib,sys
from pathlib import Path
from OCP.BRepAdaptor import BRepAdaptor_Surface
sys.path.insert(0,str(Path('outputs/phase0').resolve()))
from normalization_checks import normalize,compare
p=Path('work/fusion-exports/Milwaukee Packout Cleat.step');digest=hashlib.sha256(p.read_bytes()).hexdigest()
s=cq.importers.importStep(str(p)).val();base=s;b=base.BoundingBox()
features=[]
for f in s.Faces():
 if f.geomType()=='CYLINDER':
  c=BRepAdaptor_Surface(f.wrapped).Cylinder()
  features.append({'radius_mm':c.Radius(),'axis_origin_mm':[c.Location().X(),c.Location().Y(),c.Location().Z()]})
envelope=cq.Solid.makeBox(b.xlen,b.ylen,b.zlen,cq.Vector(b.xmin,b.ymin,b.zmin))
rows=[]
for thick in [1,2]:
 pad=cq.Solid.makeBox(8,9,thick+1,cq.Vector(10,3,b.zmax-1))
 candidate=base.fuse(pad)
 print("candidate",thick,flush=True)
 protected=candidate.intersect(envelope)
 print("protected extracted",flush=True)
 check=compare(normalize(base)[0],normalize(protected)[0])
 rows.append({'trial_pad_height_mm':thick,'valid':candidate.isValid(),'solids':len(candidate.Solids()),'protected_envelope_difference':check})
cutter=cq.Solid.makeCylinder(3,20,cq.Vector(features[0]['axis_origin_mm'][0],7.5,-5))
damaged=base.cut(cutter);negative=compare(normalize(base)[0],normalize(damaged)[0])
report={'status':'bounded lock feasibility, not approved hardware or product','source_sha256':digest,'source_unchanged':hashlib.sha256(p.read_bytes()).hexdigest()==digest,'measured_cylinders':features,'hole_axis_spacing_mm':29.5000005140901,'positive_trials':rows,'deliberate_hole_damage':negative,'damage_rejected':negative['valid'] and negative['volume_mm3']>1e-5}
report['passed']=report['source_unchanged'] and report['damage_rejected'] and all(r['valid'] and r['solids']==1 and r['protected_envelope_difference']['valid'] and r['protected_envelope_difference']['volume_mm3']<1e-5 for r in rows)
Path('outputs/phase0/cleat-lock-results.json').write_text(json.dumps(report,indent=2));print(json.dumps(report),flush=True)
raise SystemExit(0 if report['passed'] else 1)
