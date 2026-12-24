import cadquery as cq, trimesh, numpy as np, json
from OCP.BRepTools import BRepTools
from pathlib import Path
source=Path('outputs/phase0/source-evidence/packout-8435-v2/Milwaukee_48-22-8435_5_bin_Base_2_1_48-22-8435_Base_Back_body_1.step')
rows=[]
for label in ['raw','normalized','clean_normalized']:
 s=cq.importers.importStep(str(source)).val()
 if label=='clean_normalized':s=s.clean()
 if label!='raw':s=s.toNURBS()
 BRepTools.Clean_s(s.wrapped)
 p=Path('work/additional-checks')/(label+'_8435_INTERNAL_ONLY.stl')
 s.exportStl(str(p),tolerance=.02,angularTolerance=.1,relative=False)
 m=trimesh.load_mesh(p);counts=np.bincount(m.edges_unique_inverse)
 r={'method':label,'solid_valid':s.isValid(),'solids':len(s.Solids()),'watertight':bool(m.is_watertight),'bad_edges':int((counts!=2).sum()),'bad_edge_coordinates':m.vertices[m.edges_unique[counts!=2]].tolist()}
 rows.append(r);print(json.dumps(r),flush=True)
Path('outputs/phase0/packout-mesh-check-results.json').write_text(json.dumps(rows,indent=2))
