import cadquery as cq,trimesh,numpy as np,json,hashlib,sys,time
from pathlib import Path
sys.path.insert(0,str(Path('outputs/phase0').resolve()))
from normalization_checks import normalize,compare
path=Path(sys.argv[1]);label=sys.argv[2];out=Path('work/additional-checks');out.mkdir(exist_ok=True)
t=time.perf_counter();h=hashlib.sha256(path.read_bytes()).hexdigest();s=cq.importers.importStep(str(path)).val();n,_=normalize(s)
r={'source':str(path),'sha256':h,'raw_valid':s.isValid(),'normalized_valid':n.isValid(),'solids':len(n.Solids()),'faces':len(n.Faces()),'volume_mm3':n.Volume(1e-10)}
p=out/(label+'.step');cq.exporters.export(n,str(p));reload=cq.importers.importStep(str(p)).val();r['roundtrip']=compare(n,reload)
stl=out/(label+'_INTERNAL_ONLY.stl');n.exportStl(str(stl),tolerance=.02,angularTolerance=.1,relative=False);m=trimesh.load_mesh(stl);counts=np.bincount(m.edges_unique_inverse)
b=n.BoundingBox();r.update(watertight=bool(m.is_watertight),winding_consistent=bool(m.is_winding_consistent),bad_edges=int((counts!=2).sum()),bounds_mm=[[b.xmin,b.ymin,b.zmin],[b.xmax,b.ymax,b.zmax]],mesh_bounds_mm=m.bounds.tolist(),source_unchanged=hashlib.sha256(path.read_bytes()).hexdigest()==h,elapsed_seconds=time.perf_counter()-t)
r['passed']=r['normalized_valid'] and r['solids']==1 and r['roundtrip']['valid'] and r['roundtrip']['volume_mm3']<1e-5 and r['watertight'] and r['winding_consistent'] and r['source_unchanged']
Path('outputs/phase0/'+label+'-source-check.json').write_text(json.dumps(r,indent=2));print(json.dumps(r),flush=True)
raise SystemExit(0 if r['passed'] else 1)
