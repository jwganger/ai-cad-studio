"""Isolated CAD analysis and acceptance gates for automatic accessory adaptation."""
import json,sys,math
from pathlib import Path
import numpy as np
# Initialize VTK core before OCP; avoid the unused umbrella module's DLL load.
import vtkmodules.vtkCommonCore
from tool_geometry import cq,vol,component,mesh_view,validate_tool
from tool_accessory import placed

def bounds(s):
 b=s.BoundingBox();return [b.xmin,b.ymin,b.zmin,b.xmax,b.ymax,b.zmax]

def region(b):
 if len(b)!=6 or any(not math.isfinite(x) for x in b) or any(b[i+3]<=b[i] for i in range(3)):raise ValueError('Invalid region')
 return cq.Solid.makeBox(*[b[i+3]-b[i] for i in range(3)],cq.Vector(*b[:3]))

def analyze(shape):
 """Recover planar regions and circular openings from analytic or faceted solids."""
 s=shape.clean();bb=bounds(s);rows=[];holes=[]
 for f in sorted(s.Faces(),key=lambda f:f.Area(),reverse=True):
  if len(rows)<90:
   rows.append({'id':'f'+str(len(rows)),'type':f.geomType(),'area':round(f.Area(),3),'bounds':[round(x,4) for x in bounds(f)],'center':[round(x,4) for x in f.Center().toTuple()],'normal':[round(x,5) for x in f.normalAt().toTuple()]})
  if f.geomType()!='PLANE' or f.Area()<20:continue
  n=np.array(f.normalAt().toTuple());axis=int(np.argmax(abs(n)))
  if abs(n[axis])<.999:continue
  uv=[i for i in range(3) if i!=axis]
  outer=f.outerWire()
  for wire in f.Wires():
   if wire.isSame(outer):continue
   pts=np.array([v.Center().toTuple() for v in wire.Vertices()])
   if len(pts)<6:
    if len(wire.Edges())==1 and wire.Edges()[0].geomType()=='CIRCLE':
     e=wire.Edges()[0];pts=np.array([p.toTuple() for p in e.positions([i/24 for i in range(24)])])
    else:continue
   xy=pts[:,uv];xy0=xy.mean(0);q=xy-xy0
   fit=np.linalg.lstsq(np.column_stack((2*q,np.ones(len(q)))),(q*q).sum(1),rcond=None)[0]
   c=fit[:2]+xy0;r=math.sqrt(max(0,fit[2]+sum(fit[:2]**2)))
   error=float(np.max(abs(np.linalg.norm(xy-c,axis=1)-r)))
   if not .7<=r<=15 or error>max(.04,r*.02):continue
   # Circular lettering/recesses are not mounting bores. Verify a through void.
   bore_start=pts.mean(0);bore_start[uv]=c;bore_start[axis]=bb[axis]-.1
   axis_vector=[0.,0.,0.];axis_vector[axis]=1.
   probe=cq.Solid.makeCylinder(r*.6,bb[axis+3]-bb[axis]+.2,cq.Vector(*bore_start),cq.Vector(*axis_vector))
   if vol(s.intersect(probe))>vol(probe)*.001:continue
   if any(h['axis']==axis and np.linalg.norm(np.array(h['center'])[uv]-c)<.2 for h in holes):continue
   center=pts.mean(0);center[uv]=c
   # Preserve void, head seat, and surrounding support through the full depth.
   margin=max(2.,r*.75);b=list(bb)
   for j,k in enumerate(uv):b[k]=max(bb[k],float(c[j]-r-margin));b[k+3]=min(bb[k+3],float(c[j]+r+margin))
   holes.append({'id':'mount-'+str(len(holes)+1),'axis':axis,'center':center.tolist(),'radius':r,'bounds':b,'support_margin':margin})
 return {'bounds':bb,'volume':vol(s),'faces':rows,'mounts':holes,'solid_count':len(s.Solids())}

def inside_bounds(p,b,tol=1e-4):return all(b[i]-tol<=p[i]<=b[i+3]+tol for i in range(3))

def check_candidate(h,b,analysis,plan,candidate,clearance,locks=None,prepared=None,max_changed=.20):
 """No generated code. Constraints are checked independently of AI review."""
 hb=bounds(h);volume=vol(h);reasons=[];metrics={};r=prepared if prepared is not None else h
 if prepared is None and not 1<=len(candidate['operations'])<=12:raise ValueError('A candidate needs 1–12 local edits')
 editable=[region(x) for x in plan['editable_regions']]
 if not editable:raise ValueError('No local interface edit region identified')
 for op in candidate['operations']:
  f=op['feature'];part=component(f)
  if op['kind']=='add':r=r.fuse(part)
  elif op['kind']=='cut':r=r.cut(part)
  else:raise ValueError('Unsupported operation')
 r=r.clean()
 if not r.isValid() or len(r.Solids())!=1:raise ValueError('Holder must remain one valid connected solid')
 if locks:
  from geometry_worker import face_key
  keys={face_key(f) for f in r.Faces()}
  if any(k[5:] not in keys for k in locks if k.startswith('face:')):reasons.append('Changed a locked CAD face')
 removed=h.cut(r);added=r.cut(h);rv,av=vol(removed),vol(added)
 metrics.update(removed_volume=rv,added_volume=av,changed_fraction=(rv+av)/volume)
 if rv+av<1e-6:reasons.append('No effective adaptation')
 if (rv+av)/volume>max_changed:reasons.append('More than '+str(round(max_changed*100))+'% of the holder material changed')
 rb=bounds(r)
 if any(rb[i]<hb[i]-.5 or rb[i+3]>hb[i+3]+.5 for i in range(3)):reasons.append('Outer envelope expanded more than 0.5 model units')
 for delta in [removed,added]:
  if vol(delta)<1e-7:continue
  remainder=delta
  for edit in editable:
   if vol(remainder)<=.001:break
   remainder=remainder.cut(edit)
  if vol(remainder)>.001:reasons.append('Changes extend outside identified interface regions');break
 protected=[m['bounds'] for m in analysis['mounts']]+plan['protected_regions']
 if not protected:reasons.append('No mounting support protections identified')
 for idx,box in enumerate(protected):
  reg=region(box)
  if sum(vol(delta.intersect(reg)) for delta in [removed,added] if delta.Solids())>.001:reasons.append('Changed protected mounting/support region '+str(idx+1))
 # Requirements must be backed by the resulting material, not a text assertion.
 checks=plan['material_checks']
 if len(checks)<3:reasons.append('Missing support and retaining-lip material checks')
 for p in checks:
  radius=p['minimum_thickness']/2
  if not .4<=radius<=10 or not inside_bounds(p['center'],hb):raise ValueError('Invalid material thickness probe')
  probe=cq.Solid.makeSphere(radius,cq.Vector(*p['center']),angleDegrees1=-90,angleDegrees2=90)
  if vol(probe.cut(r))>vol(probe)*.001:reasons.append('Insufficient material at '+p['name'])
 bp=candidate['battery_position']
 from tool_accessory import position
 position(bp);battery=placed(b,bp)
 overlap=vol(r.intersect(battery));metrics['seated_overlap']=overlap
 if overlap>.001:reasons.append('Battery intersects the holder when seated')
 distance=r.distance(battery);metrics['minimum_clearance']=distance
 if distance<clearance-1e-5:reasons.append('Insufficient seated clearance')
 direction=np.array(plan['insertion_exit_direction'],dtype=float);length=np.linalg.norm(direction)
 if not .99<=length<=1.01:raise ValueError('Insertion direction must be a unit vector')
 diag=np.linalg.norm(np.array(bounds(battery)[3:])-np.array(bounds(battery)[:3]));travel=diag+np.linalg.norm(np.array(hb[3:])-np.array(hb[:3]))
 # Dense near engagement, then sample to complete separation. Not continuous collision proof.
 offsets=sorted(set([0.,clearance,1.,2.,4.,8.]+np.linspace(0,travel,25).tolist()))
 overlaps=[]
 for offset in offsets:overlaps.append([float(offset),vol(r.intersect(battery.translate(tuple(direction*offset))))])
 metrics['insertion_samples']=overlaps
 if any(v>.001 for _,v in overlaps):reasons.append('Battery collides along the insertion/removal path')
 pull=np.array(plan['retention_direction'],dtype=float)
 if not .99<=np.linalg.norm(pull)<=1.01 or abs(float(pull@direction))>.2:raise ValueError('Retention direction must be perpendicular to insertion')
 pull_checks=[vol(r.intersect(battery.translate(tuple(pull*x)))) for x in [max(clearance*2,.5),1.,2.,3.]]
 metrics['retention_probe_overlap']=pull_checks
 if max(pull_checks)<.1:reasons.append('No geometric retention across the rails in the nominated pull direction')
 metrics['score']=(rv+av)/volume
 return r,{'passed':not reasons,'issues':list(dict.fromkeys(reasons)),'metrics':metrics,'physical_fit_verified':False}

def main(recipe,out):
 out.mkdir(parents=True,exist_ok=True);h=cq.importers.importStep(recipe['holder_step']).val();b=cq.importers.importStep(recipe['battery_step']).val()
 if recipe['mode']=='analyze':
  result={'holder':analyze(h),'battery':analyze(b)}
  (out/'analysis.json').write_text(json.dumps(result));return
 plan=recipe['plan'];plan['protected_regions']=plan['protected_regions']+recipe.get('accepted_regions',[])
 for key in recipe.get('locks',[]):
  if key.startswith('face:'):continue
  feature=next((f for f in recipe.get('features',[]) if f['id']==key),None)
  if feature is None:raise ValueError('Cannot resolve locked feature '+key)
  plan['protected_regions'].append(bounds(component(feature)))
 r,checks=check_candidate(h,b,recipe['analysis']['holder'],plan,recipe['candidate'],recipe['clearance'],recipe.get('locks'))
 (out/'checks.json').write_text(json.dumps(checks))
 if not checks['passed']:return
 report=validate_tool(r,out);view=mesh_view(r,report['step_hash']);view['bounds']=report['bounds']
 (out/'view.json').write_text(json.dumps(view));(out/'report.json').write_text(json.dumps(report))
 # Put both parts in the same coordinates for independent visual review.
 bv=mesh_view(placed(b,recipe['candidate']['battery_position']),'battery')
 (out/'assembly.json').write_text(json.dumps({'faces':view['faces']+bv['faces']}))

if __name__=='__main__':main(json.loads(Path(sys.argv[1]).read_text(encoding='utf-8-sig')),Path(sys.argv[2]))
