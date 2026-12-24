"""Extract the existing outer footprint; do not claim interior slots are repaired."""
import cadquery as cq,trimesh,numpy as np,json,hashlib
from pathlib import Path
from normalization_checks import compare
source=Path('outputs/phase0/source-evidence/packout-8435-v2/Milwaukee_48-22-8435_5_bin_Base_2_1_48-22-8435_Base_Back_body_1.step')
h=hashlib.sha256(source.read_bytes()).hexdigest();s=cq.importers.importStep(str(source)).val()
faces=[f for f in s.Faces() if f.geomType()=='PLANE' and abs(f.Center().z)<1e-6 and f.Area()>10000]
assert len(faces)==1
f=faces[0];outer=f.outerWire();base=cq.Solid.extrudeLinear(outer,[],cq.Vector(0,0,3))
out=Path('work/additional-checks');stl=out/'8435_OUTER_BOUNDARY_INTERNAL_ONLY.stl'
base.exportStl(str(stl),tolerance=.02,angularTolerance=.1,relative=False);m=trimesh.load_mesh(stl)
p=out/'8435_OUTER_BOUNDARY.step';cq.exporters.export(base,str(p));restored=cq.importers.importStep(str(p)).val()
# Positive and negative containment controls use the extracted volume, not assumed container height.
inside=base.intersect(cq.Solid.makeBox(5,5,1,cq.Vector(-110,-40,1)))
outside=inside.translate((300,0,0))
r={'source_sha256':h,'purpose':'outer footprint only, excludes internal source slots; not a verified container cavity',
   'base_face_wire_count':len(f.Wires()),'valid':base.isValid(),'solids':len(base.Solids()),'watertight':bool(m.is_watertight),
   'bad_edges':int((np.bincount(m.edges_unique_inverse)!=2).sum()),'roundtrip':compare(base.toNURBS(),restored.toNURBS()),
   'inside_control_volume_mm3':inside.Volume(),'inside_excess_mm3':inside.cut(base).Volume(),
   'outside_excess_mm3':outside.cut(base).Volume(),'source_unchanged':hashlib.sha256(source.read_bytes()).hexdigest()==h}
r['passed']=r['valid'] and r['solids']==1 and r['watertight'] and r['roundtrip']['valid'] and r['roundtrip']['volume_mm3']<1e-5 and r['inside_control_volume_mm3']>1 and abs(r['inside_excess_mm3'])<1e-5 and r['outside_excess_mm3']>1 and r['source_unchanged']
Path('outputs/phase0/packout-boundary-results.json').write_text(json.dumps(r,indent=2));print(json.dumps(r))
raise SystemExit(0 if r['passed'] else 1)
