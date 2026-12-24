import cadquery as cq,trimesh,numpy as np,json,time
from OCP.BRepTools import BRepTools
from pathlib import Path
s=cq.importers.importStep('work/repaired-dcb-outward-trial/UNAPPROVED_DCB115_outward_2mm.step').val();out=Path('work/repaired-mesh-check');out.mkdir(exist_ok=True);rows=[]
for label,n in [('fresh',s),('clean',s.clean())]:
 BRepTools.Clean_s(n.wrapped);p=out/(label+'_INTERNAL_ONLY.stl');n.exportStl(str(p),tolerance=.02,angularTolerance=.1,relative=False)
 m=trimesh.load_mesh(p);counts=np.bincount(m.edges_unique_inverse);r={'method':label,'valid':n.isValid(),'solids':len(n.Solids()),'faces':len(n.Faces()),'watertight':bool(m.is_watertight),'bad_edges':int((counts!=2).sum())};rows.append(r);print(json.dumps(r),flush=True)
 cq.exporters.export(n,str(out/(label+'_UNAPPROVED.step')));Path('outputs/phase0/repaired-mesh-check-results.json').write_text(json.dumps(rows,indent=2))
