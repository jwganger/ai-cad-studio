import cadquery as cq,trimesh,numpy as np,json,time
from OCP.BRepAdaptor import BRepAdaptor_Surface
from OCP.BRepTools import BRepTools_ReShape
from OCP.BRepBuilderAPI import BRepBuilderAPI_Sewing,BRepBuilderAPI_MakeSolid
from pathlib import Path
s=cq.importers.importStep('work/fusion-exports/DCB115 Hanger.step').val();context=BRepTools_ReShape();record=[]
for f in s.Faces():
 if f.geomType()=='CYLINDER':
  c=BRepAdaptor_Surface(f.wrapped).Cylinder();p=c.Location()
  if abs(p.X()-61.768358)<.01 and abs(p.Y()+119.947447)<.01 and abs(c.Radius()-4.25)<.01:context.Remove(f.wrapped);record.append({'remove_side_face':f.Area()})
 if f.geomType()=='PLANE' and f.Area()>8000:
  wires=f.Wires();target=[w for w in wires if abs(w.Center().x-64.47392188)<.01 and abs(w.Center().y+119.94784768)<.01]
  if not target:continue
  assert len(target)==1
  inner=[w for w in wires if not w.isSame(f.outerWire()) and not w.isSame(target[0])]
  new=cq.Face.makeFromWires(f.outerWire(),inner)
  print('face orientation', f.wrapped.Orientation(),new.wrapped.Orientation(), f.normalAt().toTuple(),new.normalAt().toTuple(),flush=True)
  context.Replace(f.wrapped,new.wrapped);record.append({'replace_cap_z':f.Center().z,'remaining_inner_wires':len(inner),'old_area':f.Area(),'new_area':new.Area()})
assert len(record)==5,record
n=cq.Shape.cast(context.Apply(s.wrapped));print('reshaped',n.isValid(),len(n.Solids()),len(n.Faces()),json.dumps(record),flush=True)
sew=BRepBuilderAPI_Sewing(1e-6);sew.Add(n.wrapped);sew.Perform();sewn=cq.Shape.cast(sew.SewedShape())
print('sewn',len(sewn.Shells()),sew.NbFreeEdges(),sew.NbMultipleEdges(),flush=True)
maker=BRepBuilderAPI_MakeSolid()
for shell in sewn.Shells():maker.Add(shell.wrapped)
n=cq.Shape.cast(maker.Solid());out=Path('work/crescent-sewn-analytic');out.mkdir(exist_ok=True)
cq.exporters.export(n,str(out/'UNAPPROVED.step'));n.exportStl(str(out/'INTERNAL_ONLY.stl'),tolerance=.02,angularTolerance=.1,relative=False)
m=trimesh.load_mesh(out/'INTERNAL_ONLY.stl');counts=np.bincount(m.edges_unique_inverse)
r={'status':'unapproved crescent closure; all other source wires retained','operations':record,'valid':n.isValid(),'solids':len(n.Solids()),'faces':len(n.Faces()),'volume_mm3':n.Volume(1e-10),'watertight':bool(m.is_watertight),'winding_consistent':bool(m.is_winding_consistent),'bad_edges':int((counts!=2).sum())};Path('outputs/phase0/crescent-sewn-analytic-results.json').write_text(json.dumps(r,indent=2));print(json.dumps(r),flush=True)
