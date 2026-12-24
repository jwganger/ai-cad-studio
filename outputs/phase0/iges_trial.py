from OCP.IGESControl import IGESControl_Reader
from OCP.BRepBuilderAPI import BRepBuilderAPI_Sewing
import cadquery as cq,trimesh,numpy as np,json,time
from pathlib import Path
start=time.perf_counter();r=IGESControl_Reader();status=r.ReadFile('work/source-alternatives-20260916-045120/DCB115_source.igs');r.TransferRoots();s=cq.Shape.cast(r.OneShape())
row={'read_status':str(status),'import_faces':len(s.Faces()),'import_shells':len(s.Shells()),'import_solids':len(s.Solids()),'import_valid':s.isValid()};print(json.dumps(row),flush=True)
if not s.Solids():
 sew=BRepBuilderAPI_Sewing(1e-6)
 for f in s.Faces():sew.Add(f.wrapped)
 sew.Perform();sewn=cq.Shape.cast(sew.SewedShape());row['sewn_shells']=len(sewn.Shells());row['free_edges']=sew.NbFreeEdges()
 if len(sewn.Shells())==1:s=cq.Solid.makeSolid(sewn.Shells()[0])
n=s.toNURBS();out=Path('work/iges-trial');out.mkdir(exist_ok=True)
row.update(valid=n.isValid(),solids=len(n.Solids()),faces=len(n.Faces()),volume_mm3=n.Volume(1e-10))
n.exportStl(str(out/'INTERNAL_ONLY.stl'),tolerance=.02,angularTolerance=.1,relative=False);m=trimesh.load_mesh(out/'INTERNAL_ONLY.stl');counts=np.bincount(m.edges_unique_inverse)
row.update(watertight=bool(m.is_watertight),bad_edges=int((counts!=2).sum()),elapsed=time.perf_counter()-start)
cq.exporters.export(n,str(out/'UNAPPROVED.step'));Path('outputs/phase0/iges-trial-results.json').write_text(json.dumps(row,indent=2));print(json.dumps(row),flush=True)
