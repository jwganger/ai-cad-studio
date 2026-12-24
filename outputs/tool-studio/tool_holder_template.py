"""Versioned sliding-holder recipe. Dimensions describe function, not arbitrary cuts."""
import math,copy
import numpy as np
from tool_adapt_geometry import cq,bounds,region,check_candidate,analyze
from tool_accessory import placed,position

VERSION='sliding-holder-v1'
PARAMETERS={'inner_width':(2,300),'rail_length':(5,300),'wall_thickness':(.8,15),
 'rail_height':(2,60),'lip_depth':(.5,25),'lip_thickness':(.8,15),
 'stop_thickness':(.8,15),'back_thickness':(.8,25),'center_x':(-1000,1000),
 'start_y':(-1000,1000),'base_z':(-1000,1000)}

def validate(spec):
 p=spec['parameters']
 if set(p)!=set(PARAMETERS):raise ValueError('Holder recipe has missing or unknown dimensions')
 for name,(lo,hi) in PARAMETERS.items():
  value=p[name]
  if type(value) not in (float,int) or not math.isfinite(value) or not lo<=value<=hi:raise ValueError('Invalid holder dimension: '+name)
 if p['lip_depth']*2>=p['inner_width']:raise ValueError('Retaining lips close the insertion opening')
 if p['lip_thickness']>=p['rail_height']:raise ValueError('Lip thickness must be below rail height')
 position(spec['frame']);position(spec['battery_position'])
 if not 1<=len(spec['edit_regions'])<=4:raise ValueError('Identify up to four local interface regions')
 for b in spec['edit_regions']:
  region(b)
  if b[2]<p['base_z']-1e-5:raise ValueError('Interface edit would remove the mounting back')
 return p

def local_parts(spec):
 p=validate(spec);w=p['inner_width'];t=p['wall_thickness'];h=p['rail_height'];l=p['rail_length'];lip=p['lip_depth'];lt=p['lip_thickness'];x=p['center_x']-w/2;y=p['start_y'];z=p['base_z'];st=p['stop_thickness']
 def box(size,origin):return cq.Solid.makeBox(*size,cq.Vector(*origin))
 return [box([t,l,h+.02],[x-t,y,z-.02]),box([t,l,h+.02],[x+w,y,z-.02]),
         box([t+lip,l,lt],[x-t,y,z+h-lt]),box([t+lip,l,lt],[x+w-lip,y,z+h-lt]),
         box([w+2*t,st,h+.02],[x-t,y+l,z-.02])]

def direction(frame,vector):
 # Translation must never enter a direction vector.
 rx,ry,rz=[math.radians(v) for v in frame['rotation']]
 cx,sx=math.cos(rx),math.sin(rx);cy,sy=math.cos(ry),math.sin(ry);cz,sz=math.cos(rz),math.sin(rz)
 matrix=np.array([[cz,-sz,0],[sz,cz,0],[0,0,1]])@np.array([[cy,0,sy],[0,1,0],[-sy,0,cy]])@np.array([[1,0,0],[0,cx,-sx],[0,sx,cx]])
 return (matrix@np.array(vector)).tolist()

def world_point(frame,point):return (np.array(direction(frame,point))+np.array(frame['translation'])).tolist()

def build(holder,spec,strategy):
 p=validate(spec);r=holder;regions=spec['edit_regions']
 if strategy=='rebuild_interface':regions=[[min(b[i] for b in regions) for i in range(3)]+[max(b[i+3] for b in regions) for i in range(3)]]
 elif strategy!='local_adjustment':raise ValueError('Unknown holder strategy')
 for b in regions:r=r.cut(placed(region(b),spec['frame']))
 for part in local_parts(spec):r=r.fuse(placed(part,spec['frame']))
 return r.clean(),regions

def verify(holder,battery,spec,strategy,clearance,protected,locks):
 p=validate(spec);candidate,regions=build(holder,spec,strategy);f=spec['frame'];x=p['center_x']-p['inner_width']/2;t=p['wall_thickness'];y=p['start_y']+p['rail_length']/2;z=p['base_z'];h=p['rail_height'];lt=p['lip_thickness'];lip=p['lip_depth']
 checks=[{'name':'original mounting back','center':world_point(f,[p['center_x'],y,z-p['back_thickness']/2]),'minimum_thickness':min(p['back_thickness'],1.6)},
 {'name':'left retaining rail','center':world_point(f,[x-t/2,y,z+h-lt/2]),'minimum_thickness':min(t,lt)},
 {'name':'right retaining rail','center':world_point(f,[x+p['inner_width']+t/2,y,z+h-lt/2]),'minimum_thickness':min(t,lt)}]
 # Bound changed material to the declared interface plus the generated rails.
 allowed=[bounds(placed(region(b),f)) for b in regions]+[bounds(placed(part,f)) for part in local_parts(spec)]
 plan={'editable_regions':allowed,'protected_regions':protected,'material_checks':checks,
       'insertion_exit_direction':direction(f,[0,-1,0]),'retention_direction':direction(f,[0,0,1])}
 c={'operations':[],'battery_position':spec['battery_position']}
 result,report=check_candidate(holder,battery,analyze(holder),plan,c,clearance,locks,
                              prepared=candidate,max_changed=.6 if strategy=='rebuild_interface' else .2)
 report['strategy']=strategy;report['limits']={'maximum_changed_fraction':.6 if strategy=='rebuild_interface' else .2,'maximum_envelope_expansion':.5}
 # Stop must actually intercept continued travel at the seated end.
 seated=placed(battery,spec['battery_position']);inward=np.array(direction(f,[0,1,0]))
 overlaps=[float(result.intersect(seated.translate(tuple(inward*d))).Volume()) for d in [clearance+1,clearance+2,clearance+3]]
 report['metrics']['stop_probe_overlap']=overlaps
 if max(overlaps)<.1:report['issues'].append('Seating stop does not engage the battery within three model units')
 report['passed']=not report['issues'];return result,report

def coupon(holder,spec):
 p=validate(spec);width=p['inner_width']+2*p['wall_thickness'];length=min(15,p['rail_length']/3);y=p['start_y']+p['rail_length']/3
 clip=cq.Solid.makeBox(width+.4,length,p['back_thickness']+p['rail_height']+.4,cq.Vector(p['center_x']-width/2-.2,y,p['base_z']-p['back_thickness']-.2))
 part=holder.intersect(placed(clip,spec['frame'])).clean()
 if not part.isValid() or len(part.Solids())!=1:raise ValueError('Fit-test section is disconnected; use a full supported section instead')
 return part
