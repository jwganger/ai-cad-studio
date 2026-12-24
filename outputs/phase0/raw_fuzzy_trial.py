import cadquery as cq,trimesh,numpy as np,json,time
from pathlib import Path
s=cq.importers.importStep('work/fusion-exports/DCB115 Hanger.step').val();start=time.perf_counter()
print('raw loaded',flush=True)
n=s.fuse(s.copy(),tol=.001).clean();print('union',time.perf_counter()-start,n.isValid(),len(n.Faces()),flush=True)
n=n.toNURBS();out=Path('work/raw-fuzzy');out.mkdir(exist_ok=True)
n.exportStl(str(out/'INTERNAL_ONLY.stl'),tolerance=.02,angularTolerance=.1,relative=False);m=trimesh.load_mesh(out/'INTERNAL_ONLY.stl');counts=np.bincount(m.edges_unique_inverse)
r={'valid':n.isValid(),'solids':len(n.Solids()),'faces':len(n.Faces()),'watertight':bool(m.is_watertight),'bad_edges':int((counts!=2).sum()),'volume_mm3':n.Volume(1e-10),'elapsed':time.perf_counter()-start}
cq.exporters.export(n,str(out/'UNAPPROVED.step'));Path('outputs/phase0/raw-fuzzy-results.json').write_text(json.dumps(r,indent=2));print(json.dumps(r),flush=True)
