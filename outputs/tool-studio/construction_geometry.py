"""Validated right-handed construction frames. No solid geometry is modified."""
import math
import numpy as np

def vec(value):
 a=np.asarray(value,dtype=float)
 if a.shape!=(3,) or not np.isfinite(a).all() or np.max(np.abs(a))>1e7:raise ValueError('Enter three finite coordinates')
 return a

def unit(value):
 a=vec(value);length=np.linalg.norm(a)
 if length<1e-8:raise ValueError('Choose distinct points or a nonzero direction')
 return a/length

def frame(origin,normal,x=None):
 o=vec(origin);n=unit(normal)
 if x is None:x=[1,0,0] if abs(n[0])<.9 else [0,1,0]
 x=vec(x);x=unit(x-n*np.dot(x,n));y=np.cross(n,x)
 return {'origin':o.tolist(),'x':x.tolist(),'y':y.tolist(),'normal':n.tolist()}

WORLD={'XY':frame([0,0,0],[0,0,1],[1,0,0]),'XZ':frame([0,0,0],[0,-1,0],[1,0,0]),'YZ':frame([0,0,0],[1,0,0],[0,1,0])}

def scalar(value):
 n=float(value)
 if not math.isfinite(n) or abs(n)>1e6:raise ValueError('Enter a finite dimension or angle')
 return n

def rotate(value,axis,degrees):
 axis=unit(axis);v=vec(value);theta=math.radians(scalar(degrees))
 return v*math.cos(theta)+np.cross(axis,v)*math.sin(theta)+axis*np.dot(axis,v)*(1-math.cos(theta))

def ucs_perpendicular(direction,normal):
 """Fusion UCS's oriented projection, verified with oblique native references."""
 v=unit(direction);n=unit(normal);dot=float(np.dot(v,n))
 if abs(dot)<1e-10:return v
 if abs(abs(dot)-1)<1e-10:raise ValueError('UCS axis directions are parallel')
 return unit(n*dot-v)

def ucs_plane_frame(origin,normal):
 """Native UCS planar snap orientation; distinct from an extrusion face frame."""
 n=unit(normal)
 x=np.array([0.,0.,1.]) if abs(abs(n[0])-1)<1e-10 else ucs_perpendicular([1,0,0],n)
 return frame(origin,n,x)

def ucs_frame(params):
 if 'snap' not in params:
  o=vec(params['origin']);x=unit(vec(params['x_point'])-o)
  return frame(o,unit(np.cross(x,vec(params['xy_point'])-o)),x)
 snap=params['snap']
 if not isinstance(snap,dict):raise ValueError('Select a UCS snap point')
 base=frame(snap['origin'],snap['normal'],snap.get('x'))
 n=unit(base['normal']);x=unit(base['x']);za=params.get('z_axis');xa=params.get('x_axis')
 if za is not None and xa is not None:
  n=unit(za);x=ucs_perpendicular(xa,n)
 elif xa is not None:
  x=unit(xa)
  n=unit(base['x']) if abs(np.dot(n,x))>1-1e-10 else ucs_perpendicular(n,x)
 elif za is not None:
  direction=unit(za)
  if abs(np.dot(direction,x))>1-1e-10:
   n=direction;x=vec(ucs_plane_frame(base['origin'],n)['x'])
  else:n=ucs_perpendicular(direction,x)
 base=frame(base['origin'],n,x)
 basis=np.column_stack([base['x'],base['y'],base['normal']]);offsets=vec(params.get('offsets',[0,0,0]));angles=vec(params.get('angles',[0,0,0]))
 rotation=np.eye(3)
 for i,angle in enumerate(angles):
  axis=np.eye(3)[i];step=np.column_stack([rotate(np.eye(3)[j],axis,angle) for j in range(3)])
  rotation=rotation@step
 final=basis@rotation
 return frame(vec(base['origin'])+basis@offsets,final[:,2],final[:,0])

def display_bounds(value):
 """Finite display rectangle in plane-local XY; independent of its geometric frame."""
 bounds=np.asarray(value,dtype=float)
 if bounds.shape!=(2,2) or not np.isfinite(bounds).all() or np.max(np.abs(bounds))>1e7 or np.any(bounds[1]-bounds[0]<=1e-8):
  raise ValueError('Plane display bounds must have finite, increasing corners')
 return bounds.tolist()

def default_display_bounds(value):
 """Fusion Default: ten percent of each selected span on either side."""
 bounds=np.asarray(display_bounds(value),dtype=float)
 margin=(bounds[1]-bounds[0])*.1
 return display_bounds([bounds[0]-margin,bounds[1]+margin])

def build(records):
 if not isinstance(records,list) or len(records)>100:raise ValueError('Use at most 100 construction references')
 lookup=dict(WORLD);out=[];ids=set()
 def resolve(value):
  if isinstance(value,dict):
   resolved=frame(value['origin'],value['normal'],value.get('x'))
   if 'display_bounds' in value:resolved['display_bounds']=display_bounds(value['display_bounds'])
   return resolved
  if value not in lookup:raise ValueError('A referenced plane is missing. Remove its dependents first.')
  return lookup[value]
 for r in records:
  ident=r.get('id');kind=r.get('type');p=r.get('params',{})
  if not isinstance(ident,str) or not 1<=len(ident)<=80 or ident in ids or ident in WORLD or ':' in ident:raise ValueError('Invalid or repeated reference ID')
  ids.add(ident)
  if kind=='ucs':
   f=ucs_frame(p)
  elif kind=='offset':
   b=resolve(p['base']);n=unit(b['normal']);o=vec(b['origin'])
   extent=p.get('extent','distance')
   if extent=='object':distance=np.dot(vec(p['object_point'])-o,n)+scalar(p.get('offset',0))
   elif extent=='distance':distance=scalar(p['distance'])
   else:raise ValueError('Unknown offset extent')
   f=frame(o+n*distance,n,b['x'])
  elif kind=='angle':
   a=vec(p['point_a']);axis=unit(vec(p['point_b'])-a)
   b=resolve(p['base']) if p.get('base') else frame(a,np.cross(axis,[0,0,1] if abs(axis[2])<.9 else [0,1,0]),axis)
   n=vec(b['normal']);o=vec(b['origin'])
   if abs(np.dot(n,axis))>1e-6 or abs(np.dot(n,a-o))>1e-4:raise ValueError('The rotation axis must lie in the base plane')
   angle=scalar(p['angle'])
   f=frame(a+rotate(o-a,axis,angle),rotate(n,axis,angle),rotate(vec(b['x']),axis,angle))
  elif kind=='tangent':
   o=vec(p['point']);n=unit(p['normal']);angle=scalar(p.get('angle',0))
   if p.get('axis'):
    axis=p['axis'];a=vec(axis['origin']);direction=unit(axis['direction'])
    if p.get('reference'):
     reference=resolve(p['reference']);rn=unit(reference['normal']);radial=n-direction*np.dot(n,direction)
     target=rn-direction*np.dot(rn,direction)
     radial=unit(radial);target=unit(target)
     angle+=math.degrees(math.atan2(np.dot(direction,np.cross(radial,target)),np.dot(radial,target)))
    o=a+rotate(o-a,direction,angle);n=rotate(n,direction,angle)
   elif abs(angle)>1e-8 or p.get('reference'):raise ValueError('Angle and reference require a cylindrical or conical face')
   n*=(-1 if p.get('flip') else 1);o+=n*scalar(p.get('offset',0))
   f=frame(o,n)
  elif kind=='midplane':
   a=resolve(p['first']);b=resolve(p['second']);n=unit(a['normal']);other=unit(b['normal']);oa=vec(a['origin']);ob=vec(b['origin'])
   dot=np.dot(n,other)
   if abs(dot)>1-1e-10:
    d=np.dot(ob-oa,n)
    if abs(d)<1e-7:raise ValueError('The two planes coincide; select separated planes')
    f=frame(oa+n*d/2,n,a['x'])
   else:
    # Orient the normals consistently, then bisect the smaller dihedral angle.
    if dot<0:other=-other
    matrix=np.stack([n,other]);middle=(oa+ob)/2
    distances=np.array([np.dot(n,oa),np.dot(other,ob)])
    intersection=middle+matrix.T@np.linalg.solve(matrix@matrix.T,distances-matrix@middle)
    f=frame(intersection,n+other,np.cross(n,other))
  else:raise ValueError('Unknown construction tool')
  name=str(r.get('name') or kind).strip()[:100]
  record={'id':ident,'type':kind,'name':name,'params':p,'visible':r.get('visible',True) is not False,'frame':f}
  if 'resize' in r:
   if kind=='ucs' or r['resize'] not in ('default','extended'):raise ValueError('Unknown construction plane Resize mode')
   record['resize']=r['resize']
  if 'display_bounds' in r:
   if kind=='ucs':raise ValueError('Plane display bounds are not UCS geometry')
   record['display_bounds']=display_bounds(r['display_bounds'])
  if kind=='offset' and (r.get('resize')=='default' or 'resize' not in r and 'display_bounds' not in r):
   # Default follows the current selection, including edits of a saved plane.
   # Do not retain a previous face's rectangle when the new base has no bounds.
   record.pop('display_bounds',None)
   if 'display_bounds' in b:
    record['resize']='default'
    record['display_bounds']=default_display_bounds(b['display_bounds'])
  if kind=='ucs':record['base_frame']=ucs_frame({**p,'angles':[0,0,0],'offsets':[0,0,0]})
  if r.get('expressions'):record['expressions']=r['expressions']
  if isinstance(r.get('component_id'),str):record['component_id']=r['component_id']
  out.append(record)
  lookup[ident]={**f,**({'display_bounds':record['display_bounds']} if 'display_bounds' in record else {})}
  if kind=='ucs':
   lookup[ident+':XY']=f
   lookup[ident+':XZ']=frame(f['origin'],-vec(f['y']),f['x'])
   lookup[ident+':YZ']=frame(f['origin'],f['x'],f['y'])
 return out
