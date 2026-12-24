"""Rigid motion against every stationary STEP obstacle. Millimetres, degrees."""
import math
from OCP.BRepExtrema import BRepExtrema_DistShapeShape
from OCP.BRepAlgoAPI import BRepAlgoAPI_Common


def measure(a,b):
    dist=BRepExtrema_DistShapeShape()
    dist.SetMultiThread(True)
    dist.LoadS1(a.wrapped)
    dist.LoadS2(b.wrapped)
    dist.Perform()
    if not dist.IsDone() or not dist.NbSolution():
        raise ValueError("Distance calculation failed")
    gap=dist.Value()
    overlap=0.
    if gap<1e-6:
        op=BRepAlgoAPI_Common(a.wrapped,b.wrapped)
        if not op.IsDone() or op.Shape().IsNull():
            raise ValueError("Intersection failed")
        import cadquery as cq
        overlap=sum(abs(s.Volume()) for s in cq.Shape.cast(op.Shape()).Solids())
    return dict(gap=gap,overlap=overlap,closest=[list(p.Coord()) for p in
                (dist.PointOnShape1(1),dist.PointOnShape2(1))])


def open_direction(stationary,start,delta):
    """A ray entering a solid must cross an inward-facing boundary.

    If every boundary in the swept slab is planar and tangent or receding,
    a nonintersecting start cannot gain positive intersection volume.
    Curved surfaces in the slab defer to the ordinary adaptive check.
    """
    from OCP.BRepBndLib import BRepBndLib
    from OCP.Bnd import Bnd_Box
    def bounds(shape):
        b=Bnd_Box()
        BRepBndLib.AddOptimal_s(shape.wrapped,b,False,False)
        return b.Get()
    length=math.hypot(*delta)
    if length<1e-8:return None
    direction=[v/length for v in delta]
    b=bounds(start)
    lo=[b[k]+min(delta[k],0) for k in range(3)]
    hi=[b[k+3]+max(delta[k],0) for k in range(3)]
    examined=0
    for face in stationary.Faces():
        a=bounds(face)
        if any(a[k+3]<=lo[k] or a[k]>=hi[k] for k in range(3)):continue
        if face.geomType()!='PLANE':return None
        dot=sum(x*y for x,y in zip(face.normalAt().toTuple(),direction))
        if dot < -1e-13:return None
        examined+=1
    return dict(method='no entering STEP faces in swept slab',faces=examined,direction=direction)


def motion(parts,q):
    moving=q['moving']
    if isinstance(moving,str):moving=[moving]
    if not moving or len(set(moving))!=len(moving):raise ValueError("Choose a rigid moving group")
    fixed=q.get('fixed',[k for k in parts if k not in moving])
    if not fixed or set(moving)&set(fixed):raise ValueError("Choose distinct fixed and moving bodies")
    pivot=q.get('pivot',[0,0,0])
    axis=q.get('axis',[0,0,1])
    end=[a+b for a,b in zip(pivot,axis,strict=True)]
    if len(end)!=3 or math.dist(pivot,end)<1e-8:raise ValueError("Invalid rotation axis")
    path=q.get('path',[[0,0,0,0]])
    limits=q.get('joint_limits',[-360,360])
    if not 1<=len(path)<=100 or any(len(p)!=4 or not limits[0]<=p[3]<=limits[1] for p in path):
        raise ValueError("Expected [dx,dy,dz,degrees] within joint limits")
    target=float(q.get('gap',0))
    depth=q.get('depth',3)
    if not 0<=depth<=10 or target<0:raise ValueError("Invalid depth or gap")
    reports=[]
    for key in moving:
        body=parts[key]
        box=body.BoundingBox()
        radius=math.dist(pivot,box.center.toTuple())+box.DiagonalLength/2
        for other in fixed:
            samples={}
            unknown=[]
            proofs=[]
            def at(t,p):
                if t not in samples:
                    obj=body.rotate(pivot,end,p[3]) if p[3] else body
                    row=measure(parts[other],obj.translate(p[:3]))
                    row.update(t=t,pose=p)
                    samples[t]=row
                return samples[t]
            def test(i,a,j,b,n):
                left,right=at(i,a),at(j,b)
                if any(s['overlap']>1e-5 or s['gap']+1e-7<target for s in (left,right)):return
                # Surface distance can decrease by at most the farthest point travel.
                length=math.dist(a[:3],b[:3])+radius*abs(math.radians(a[3]-b[3]))
                if length==0 or left['gap']+right['gap']>length+2*target+1e-6:return
                if target==0 and a[3]==b[3] and i==int(i) and j==i+1:
                    obj=body.rotate(pivot,end,a[3]) if a[3] else body
                    for p,r,s in ((a,b,left),(b,a,right)):
                        if s['overlap']>0:continue
                        proof=open_direction(parts[other],obj.translate(p[:3]),[y-x for x,y in zip(p[:3],r[:3])])
                        if proof is not None:
                            proofs.append(dict(proof,interval=[i,j],start=s['t']))
                            return
                if not n or len(samples)>=256:
                    unknown.append([i,j])
                    return
                m=(i+j)/2
                p=[(x+y)/2 for x,y in zip(a,b)]
                test(i,a,m,p,n-1)
                test(m,p,j,b,n-1)
            at(0,path[0])
            for i,(a,b) in enumerate(zip(path,path[1:])):test(i,a,i+1,b,depth)
            rows=sorted(samples.values(),key=lambda r:r['t'])
            hits=[r for r in rows if r['overlap']>1e-5 or r['gap']+1e-7<target]
            reports.append(dict(moving=key,fixed=other,status='blocked' if hits else 'unresolved' if unknown else 'clear',
                                first_observed_failure=hits[0] if hits else None,unresolved=unknown,continuous_checks=proofs,samples=rows))
    return dict(pairs=reports,minimum_gap=target,units='mm, mm3, degrees',parameter='waypoint index',
                status=max((r['status'] for r in reports),key=['clear','unresolved','blocked'].index))


def escape(parts,q):
    """Independent rigid displacement of an assembly while all neighbors stay seated."""
    vector=q['offset']
    if len(vector)!=3 or not 0<math.hypot(*vector)<=2000:raise ValueError('Use a nonzero XYZ displacement')
    boxes={k:v.BoundingBox() for k,v in parts.items()}
    rows=[]
    for name,members in q['groups'].items():
        if not members or len(members)!=len(set(members)):raise ValueError('Invalid group')
        checks=[]
        for key in members:
            box=boxes[key]
            nearby=[]
            for other,b in boxes.items():
                if other in members:continue
                if any(getattr(box,axis+'max')+max(0,d)<getattr(b,axis+'min')-1e-6 or
                       getattr(box,axis+'min')+min(0,d)>getattr(b,axis+'max')+1e-6
                       for axis,d in zip('xyz',vector)):continue
                nearby.append(other)
            if nearby:
                checks.extend(motion(parts,dict(moving=key,fixed=nearby,depth=q.get('depth',1),
                              path=[[0,0,0,0],[*vector,0]]))['pairs'])
        bad=[r for r in checks if r['status']=='blocked']
        initial=[r for r in bad if r['samples'][0]['overlap']>1e-5]
        status='seated interference' if initial else 'obstructed' if bad else 'unresolved' if any(
            r['status']=='unresolved' for r in checks) else 'open path'
        rows.append(dict(name=name,members=members,status=status,pairs=checks))
    comparison=compare_contacts(rows,q.get('baseline',[]),q.get('volume_tolerance',0))
    return dict(groups=rows,contacts=comparison,scope='Each group independently, others fixed. An open path permits displacement. Obstruction does not prove retention. No friction, preload, impacts or unmodeled lid.')


def compare_contacts(groups,baseline,tolerance):
    """Compare seated STEP overlap volume once per unordered pair."""
    if tolerance<0:raise ValueError('Use a nonnegative comparison tolerance')
    expected={}
    for item in baseline:
        key=tuple(sorted(item['pair']))
        if len(key)!=2 or key[0]==key[1] or key in expected or item['mm3']<0:raise ValueError('Invalid baseline pair')
        expected[key]=item['mm3']
    checked=set()
    actual={}
    for group in groups:
        for row in group['pairs']:
            key=tuple(sorted((row['fixed'],row['moving'])))
            checked.add(key)
            v=row['samples'][0]['overlap']
            if v>1e-5:actual[key]=max(actual.get(key,0),v)
    rows=[]
    for k in sorted(set(actual)|set(expected)):
        value=actual.get(k,0.)
        state=('new' if k not in expected else 'not evaluated' if k not in checked else
               'absent' if not value else 'changed' if abs(value-expected[k])>tolerance else 'matched')
        rows.append(dict(pair=k,observed_mm3=value if k in checked else None,previous_mm3=expected.get(k),status=state))
    return rows

