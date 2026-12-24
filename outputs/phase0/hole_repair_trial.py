import cadquery as cq,json,time,trimesh,numpy as np
from OCP.BRepAdaptor import BRepAdaptor_Surface
from OCP.BRepAlgoAPI import BRepAlgoAPI_Defeaturing
from pathlib import Path
s=cq.importers.importStep('work/fusion-exports/DCB115 Hanger.step').val();targets=[]
for f in s.Faces():
 if f.geomType()=='CYLINDER':
  c=BRepAdaptor_Surface(f.wrapped).Cylinder();p=c.Location()
  if abs(p.X()-61.768358)<.01 and abs(p.Y()+119.947447)<.01 and abs(c.Radius()-4.25)<.01:targets.append(f)
print('target faces',len(targets),flush=True);assert len(targets)==3
op=BRepAlgoAPI_Defeaturing();op.SetShape(s.wrapped)
for f in targets:op.AddFaceToRemove(f.wrapped)
start=time.perf_counter();op.Build();n=cq.Shape.cast(op.Shape());print('defeature',time.perf_counter()-start,n.isValid(),len(n.Faces()),flush=True)
out=Path('work/hole-repair');out.mkdir(exist_ok=True)
cq.exporters.export(n,str(out/'HOLE_REMOVED_UNAPPROVED.step'))
cutter=cq.Solid.makeCylinder(4.25,11,cq.Vector(61.7683581285623,-119.948643057673,-2))
r=n.cut(cutter).toNURBS();r.exportStl(str(out/'INTERNAL_ONLY.stl'),tolerance=.02,angularTolerance=.1,relative=False)
m=trimesh.load_mesh(out/'INTERNAL_ONLY.stl');counts=np.bincount(m.edges_unique_inverse)
row={'status':'unapproved repair trial; one measured source arc chosen, not an approved standard','valid':r.isValid(),'solids':len(r.Solids()),'faces':len(r.Faces()),'watertight':bool(m.is_watertight),'bad_edges':int((counts!=2).sum()),'elapsed':time.perf_counter()-start}
cq.exporters.export(r,str(out/'REPAIR_UNAPPROVED.step'));Path('outputs/phase0/hole-repair-results.json').write_text(json.dumps(row,indent=2));print(json.dumps(row),flush=True)
