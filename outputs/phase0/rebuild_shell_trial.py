import cadquery as cq,trimesh,numpy as np,json,io,time
from OCP.BOPAlgo import BOPAlgo_MakerVolume
from pathlib import Path
started=time.perf_counter()
s=cq.importers.importStep('work/dcb-outward-trial/UNAPPROVED_DCB115_outward_2mm.step').val()
op=BOPAlgo_MakerVolume()
for f in s.Faces():op.AddArgument(f.wrapped)
op.SetIntersect(True);op.SetAvoidInternalShapes(True);op.SetNonDestructive(True);op.SetRunParallel(True);op.Perform()
buffer=io.BytesIO();op.DumpErrors(buffer);op.DumpWarnings(buffer)
row={'operation':'Experimental volume reconstruction from source faces','kernel_report':buffer.getvalue().decode(errors='replace'),'has_errors':op.HasErrors()}
if not op.HasErrors():
 n=cq.Shape.cast(op.Shape());row.update(valid=n.isValid(),solids=len(n.Solids()),faces=len(n.Faces()),volume_mm3=n.Volume(1e-10))
 n.exportStl('work/dcb-outward-trial/rebuilt_INTERNAL_ONLY.stl',tolerance=.02,angularTolerance=.1,relative=False)
 m=trimesh.load_mesh('work/dcb-outward-trial/rebuilt_INTERNAL_ONLY.stl');counts=np.bincount(m.edges_unique_inverse)
 row.update(watertight=bool(m.is_watertight),bad_edges=int((counts!=2).sum()))
 if row['valid'] and row['solids']==1 and row['watertight']:cq.exporters.export(n,'work/dcb-outward-trial/rebuilt_UNAPPROVED.step')
row['elapsed_seconds']=time.perf_counter()-started
Path('outputs/phase0/volume-reconstruction-results.json').write_text(json.dumps(row,indent=2));print(json.dumps(row))
