import cadquery as cq,trimesh,numpy as np,json,time
from OCP.BRepAdaptor import BRepAdaptor_Surface
from pathlib import Path
s=cq.importers.importStep('work/fusion-exports/DCB115 Hanger.step').val();faces=[];cylinders=[];info=[]
for f in s.Faces():
 if f.geomType()=='CYLINDER':
  c=BRepAdaptor_Surface(f.wrapped).Cylinder();p=c.Location()
  if abs(p.X()-61.768358)<.01 and abs(p.Y()+119.947447)<.01 and abs(c.Radius()-4.25)<.01:
   faces.append(f);b=f.BoundingBox();info.append({'r':c.Radius(),'x':p.X(),'y':p.Y(),'zmin':b.zmin,'zmax':b.zmax})
assert len(info)==3
z0=round(min(c['zmin'] for c in info),6);z1=round(max(c['zmax'] for c in info),6)
for c in info:cylinders.append(cq.Solid.makeCylinder(c['r'],z1-z0,cq.Vector(c['x'],c['y'],z0)))
print('source cylinders',json.dumps(info),flush=True);start=time.perf_counter()
filled=s.fuse(*cylinders);print('filled',filled.isValid(),len(filled.Solids()),filled.Volume(1e-10),flush=True)
# Choose the existing source arc with maximum center Y, explicitly as an unapproved repair datum.
idx=max(range(3),key=lambda i:info[i]['y']);r=filled.cut(cylinders[idx]).toNURBS()
out=Path('work/local-hole-repair');out.mkdir(exist_ok=True);cq.exporters.export(r,str(out/'UNAPPROVED.step'))
r.exportStl(str(out/'INTERNAL_ONLY.stl'),tolerance=.02,angularTolerance=.1,relative=False);m=trimesh.load_mesh(out/'INTERNAL_ONLY.stl');counts=np.bincount(m.edges_unique_inverse)
row={'status':'unapproved local source-cylinder union and recut','source_cylinders':info,'chosen_datum':info[idx],'valid':r.isValid(),'solids':len(r.Solids()),'faces':len(r.Faces()),'volume_mm3':r.Volume(1e-10),'watertight':bool(m.is_watertight),'winding_consistent':bool(m.is_winding_consistent),'bad_edges':int((counts!=2).sum()),'elapsed':time.perf_counter()-start};Path('outputs/phase0/local-hole-repair-results.json').write_text(json.dumps(row,indent=2));print(json.dumps(row),flush=True)
