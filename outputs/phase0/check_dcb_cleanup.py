import cadquery as cq,trimesh,numpy as np,json,time
from pathlib import Path
path=Path('work/dcb-outward-trial/UNAPPROVED_DCB115_outward_2mm.step')
s=cq.importers.importStep(str(path)).val()
out=Path('work/dcb-cleanup');out.mkdir(exist_ok=True)
rows=[]
for method in ('clean','self_union'):
 start=time.perf_counter()
 n=s.clean() if method=='clean' else s.fuse(s.copy()).clean()
 file=out/(method+'.stl');n.exportStl(str(file),tolerance=.02,angularTolerance=.1,relative=False)
 m=trimesh.load_mesh(file);counts=np.bincount(m.edges_unique_inverse)
 row={'method':method,'valid':n.isValid(),'solids':len(n.Solids()),'faces':len(n.Faces()),'watertight':bool(m.is_watertight),'bad_edges':int((counts!=2).sum()),'volume_mm3':n.Volume(1e-10),'elapsed':time.perf_counter()-start}
 print(json.dumps(row),flush=True);rows.append(row)
 if n.isValid() and m.is_watertight:cq.exporters.export(n,str(out/(method+'.step')))
 Path('outputs/phase0/dcb-cleanup-results.json').write_text(json.dumps(rows,indent=2))
