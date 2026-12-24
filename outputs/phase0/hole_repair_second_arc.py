import cadquery as cq,trimesh,numpy as np,json,time
from pathlib import Path
s=cq.importers.importStep('work/hole-repair/HOLE_REMOVED_UNAPPROVED.step').val()
print('filled source',s.isValid(),len(s.Solids()),flush=True)
cutter=cq.Solid.makeCylinder(4.25,11,cq.Vector(61.7683574548232,-119.946249987987,-2))
r=s.cut(cutter).toNURBS();print('cut',r.isValid(),len(r.Solids()),[x.Volume() for x in r.Solids()],flush=True)
p=Path('work/hole-repair/SECOND_ARC_UNAPPROVED.step');cq.exporters.export(r,str(p))
r.exportStl('work/hole-repair/SECOND_ARC_INTERNAL_ONLY.stl',tolerance=.02,angularTolerance=.1,relative=False);m=trimesh.load_mesh('work/hole-repair/SECOND_ARC_INTERNAL_ONLY.stl');counts=np.bincount(m.edges_unique_inverse)
row={'status':'unapproved source repair using second source arc as hole datum','valid':r.isValid(),'solids':len(r.Solids()),'faces':len(r.Faces()),'volume_mm3':r.Volume(1e-10),'watertight':bool(m.is_watertight),'winding_consistent':bool(m.is_winding_consistent),'bad_edges':int((counts!=2).sum())};Path('outputs/phase0/hole-repair-second-arc-results.json').write_text(json.dumps(row,indent=2));print(json.dumps(row),flush=True)
