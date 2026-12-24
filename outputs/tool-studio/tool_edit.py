"""Bounded edits to existing STEP solids. No generated code is executed."""
import math,json,sys
from pathlib import Path
from tool_geometry import cq,component,validate_tool,mesh_view,vol

def apply(shape,operations):
 if not 1<=len(operations)<=12:raise ValueError('Choose 1 to 12 bounded edits')
 for op in operations:
  kind=op['kind']
  if kind in ['add','cut']:
   part=component(op['feature']);shape=shape.fuse(part) if kind=='add' else shape.cut(part)
  elif kind=='transform_region':
   b=op['bounds'];values=b+op['translation']+op['scale']+op['rotation']
   if len(b)!=6 or any(not math.isfinite(v) or abs(v)>3000 for v in values) or any(b[i+3]<=b[i] for i in range(3)) or any(not .1<=v<=10 for v in op['scale']):raise ValueError('Invalid edit region or transform')
   box=cq.Solid.makeBox(*[b[i+3]-b[i] for i in range(3)],cq.Vector(*b[:3]));part=shape.intersect(box)
   if vol(part)<1e-8:raise ValueError('Selected region contains no solid')
   center=[(b[i]+b[i+3])/2 for i in range(3)];part=part.translate(tuple(-v for v in center));sx,sy,sz=op['scale'];part=part.transformGeometry(cq.Matrix([[sx,0,0,0],[0,sy,0,0],[0,0,sz,0],[0,0,0,1]]))
   for axis,angle in zip([(1,0,0),(0,1,0),(0,0,1)],op['rotation']):
    if angle:part=part.rotate((0,0,0),axis,angle)
   part=part.translate(tuple(center[i]+op['translation'][i] for i in range(3)));shape=shape.cut(box).fuse(part)
  elif kind=='round':
   from edge_topology import edges
   available=edges(shape.wrapped);keys=op['edges']
   if not keys or any(k not in available for k in keys):raise ValueError('Roundover edge no longer exists')
   radius=op['radius']
   if not math.isfinite(radius) or not 0<radius<=100:raise ValueError('Invalid radius')
   shape=shape.fillet(radius,[cq.Edge(available[k][0]) for k in keys])
  else:raise ValueError('Unsupported edit')
  shape=shape.clean()
  if not shape.isValid() or not shape.Solids():raise ValueError('Edit did not produce valid solid geometry')
 return shape

def build(recipe,out):
 out=Path(out);out.mkdir(parents=True,exist_ok=True);original=cq.importers.importStep(recipe['base_step']).val();shape=apply(original,recipe['operations'])
 from geometry_worker import face_key
 if not set(recipe.get('protected_faces',[]))<={face_key(f) for f in shape.Faces()}:raise ValueError('Edit changes a protected face')
 # All changed material must remain inside the target confirmed by the user.
 b=recipe['target_bounds'];box=cq.Solid.makeBox(*[b[i+3]-b[i] for i in range(3)],cq.Vector(*b[:3]))
 delta=[shape.cut(original),original.cut(shape)]
 if sum(vol(x.cut(box)) for x in delta if vol(x)>1e-8)>.001:raise ValueError('Edit extends beyond the confirmed target')
 record=validate_tool(shape,out);view=mesh_view(shape,record['step_hash']);view['bounds']=record['bounds']
 (out/'view.json').write_text(json.dumps(view),encoding='utf-8');(out/'report.json').write_text(json.dumps(record),encoding='utf-8');return record
if __name__=='__main__':build(json.loads(Path(sys.argv[1]).read_text(encoding='utf-8-sig')),sys.argv[2])
