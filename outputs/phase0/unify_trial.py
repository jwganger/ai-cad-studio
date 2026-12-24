import cadquery as cq,json,trimesh,numpy as np,time
from pathlib import Path
from OCP.ShapeUpgrade import ShapeUpgrade_UnifySameDomain
s=cq.importers.importStep('work/fusion-exports/DCB115 Hanger.step').val();start=time.perf_counter()
op=ShapeUpgrade_UnifySameDomain(s.wrapped,True,True,True);op.SetLinearTolerance(.001);op.Build();n=cq.Shape.cast(op.Shape()).toNURBS();print('unified',n.isValid(),len(n.Faces()),flush=True)
n.exportStl('work/unified_INTERNAL_ONLY.stl',tolerance=.02,angularTolerance=.1,relative=False);m=trimesh.load_mesh('work/unified_INTERNAL_ONLY.stl');counts=np.bincount(m.edges_unique_inverse)
r={'valid':n.isValid(),'faces':len(n.Faces()),'watertight':bool(m.is_watertight),'bad_edges':int((counts!=2).sum()),'elapsed':time.perf_counter()-start};Path('outputs/phase0/unify-trial-results.json').write_text(json.dumps(r,indent=2));print(json.dumps(r),flush=True)
