"""Rigid Move/Copy modes, checked against native Fusion move features."""
import math
from OCP.gp import gp_Pnt,gp_Dir,gp_Ax1,gp_Trsf
from OCP.BRepBuilderAPI import BRepBuilderAPI_Transform

def rigid_transform(values):
 """Read a row-major 4x4 rigid transform in model millimetres."""
 if not isinstance(values,(list,tuple)) or len(values)!=4 or any(not isinstance(row,(list,tuple)) or len(row)!=4 for row in values):
  raise ValueError('Free Move needs a 4 by 4 transform')
 if any(isinstance(v,bool) or not isinstance(v,(int,float)) or not math.isfinite(v) for row in values for v in row):
  raise ValueError('Free Move transform must contain finite numbers')
 matrix=[[float(v) for v in row] for row in values]
 if any(abs(matrix[3][i]-(1 if i==3 else 0))>1e-9 for i in range(4)):
  raise ValueError('Free Move transform must be affine')
 rotation=[row[:3] for row in matrix[:3]]
 if any(abs(sum(rotation[i][k]*rotation[j][k] for k in range(3))-(1 if i==j else 0))>1e-7 for i in range(3) for j in range(3)):
  raise ValueError('Free Move cannot scale or shear the body')
 determinant=sum(rotation[0][i]*(rotation[1][(i+1)%3]*rotation[2][(i+2)%3]-rotation[1][(i+2)%3]*rotation[2][(i+1)%3]) for i in range(3))
 if abs(determinant-1)>1e-7:raise ValueError('Free Move cannot reflect the body')
 transform=gp_Trsf();transform.SetValues(*[v for row in matrix[:3] for v in row]);return transform

def move_body(body,op):
 from manual_geometry import bounds,vector,number,transformed
 mode=op.get('move_type','free')
 if mode=='free':
  if 'transform' in op:return BRepBuilderAPI_Transform(body,rigid_transform(op['transform']),True).Shape()
  bb=bounds(body)
  pivot=vector(op.get('pivot',[(bb[i]+bb[i+3])/2 for i in range(3)]))
  shift=vector(op.get('translation',[0,0,0]))
  return transformed(transformed(body,[-v for v in pivot]),[pivot[i]+shift[i] for i in range(3)],op.get('rotation'))
 if mode=='translate':
  if op.get('move_direction')=='entity':
   direction=vector(op.get('axis_direction'))
   length=math.sqrt(sum(v*v for v in direction))
   if length<1e-12:raise ValueError('Select a nonzero translation direction')
   distance=number(op.get('distance'))
   shift=[v/length*distance for v in direction]
  else:shift=vector(op.get('translation'))
  return transformed(body,shift)
 if mode=='rotate':
  origin=vector(op.get('axis_origin'));direction=vector(op.get('axis_direction'))
  if sum(v*v for v in direction)<1e-24:raise ValueError('Select a nonzero rotation axis')
  angle=number(op.get('angle'),-36000,36000)
  transform=gp_Trsf();transform.SetRotation(gp_Ax1(gp_Pnt(*origin),gp_Dir(*direction)),math.radians(angle))
  return BRepBuilderAPI_Transform(body,transform,True).Shape()
 if mode in ('point_to_point','point_to_position'):
  origin=vector(op.get('from_point'));destination=vector(op.get('to_point'))
  return transformed(body,[b-a for a,b in zip(origin,destination)])
 raise ValueError('Choose a supported Move type')
