import cadquery as cq,trimesh,numpy as np,json,time
from OCP.BRepTools import BRepTools
from OCP.BRepMesh import BRepMesh_IncrementalMesh
from OCP.IMeshTools import IMeshTools_Parameters
from OCP.StlAPI import StlAPI_Writer
from OCP.ShapeFix import ShapeFix_Shape
from pathlib import Path
out=Path('work/mesher-check');out.mkdir(exist_ok=True)
rows=[]
for method in ('strict_mesh','wire_heal'):
 started=time.perf_counter()
 path='work/dcb-outward-trial/UNAPPROVED_DCB115_outward_2mm.step' if method=='strict_mesh' else 'work/fusion-exports/DCB115 Hanger.step'
 s=cq.importers.importStep(path).val()
 if method=='wire_heal':
  fix=ShapeFix_Shape(s.wrapped);fix.SetPrecision(1e-7);fix.SetMaxTolerance(1e-5)
  for wire in (fix.FixWireTool(),fix.FixFaceTool().FixWireTool()):
   wire.ModifyTopologyMode=True;wire.ModifyGeometryMode=True;wire.ModifyRemoveLoopMode=True
   for flag in ['FixSelfIntersectionMode','FixSelfIntersectingEdgeMode','FixIntersectingEdgesMode','FixNonAdjacentIntersectingEdgesMode']:
    setattr(wire,flag,1)
  fix.FixFaceTool().FixIntersectingWiresMode=1;fix.FixFaceTool().FixLoopWiresMode=1
  fix.Perform();s=cq.Shape.cast(fix.Shape()).toNURBS()
 BRepTools.Clean_s(s.wrapped,True)
 p=IMeshTools_Parameters();p.Deflection=.01;p.Angle=.08;p.MinSize=1e-7;p.Relative=False;p.InParallel=False;p.EnableControlSurfaceDeflectionAllSurfaces=True
 mesher=BRepMesh_IncrementalMesh(s.wrapped,p)
 file=out/(method+'.stl');w=StlAPI_Writer();w.ASCIIMode=False;success=w.Write(s.wrapped,str(file))
 m=trimesh.load_mesh(file);counts=np.bincount(m.edges_unique_inverse)
 row={'method':method,'mesher_status':mesher.GetStatusFlags(),'export_success':success,'valid':s.isValid(),'faces':len(s.Faces()),'watertight':bool(m.is_watertight),'bad_edges':int((counts!=2).sum()),'elapsed_seconds':time.perf_counter()-started}
 rows.append(row);print(json.dumps(row),flush=True)
 if s.isValid() and m.is_watertight:cq.exporters.export(s,str(out/(method+'.step')))
 Path('outputs/phase0/mesher-results.json').write_text(json.dumps(rows,indent=2))
