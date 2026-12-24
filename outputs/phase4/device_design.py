"""Measured device envelopes and editable complete holders, separate from mounting cores."""
import math,json,hashlib

def validate(d):
    if not isinstance(d,dict):raise ValueError('Measured device input is required')
    for key,lo,hi in [('width_mm',10,200),('depth_mm',10,150),('height_mm',10,200),('clearance_mm',0,3),('wall_mm',1,12)]:
        n=d.get(key)
        if type(n) not in (float,int) or not math.isfinite(n) or not lo<=n<=hi:raise ValueError('Supply a physical '+key.replace('_',' '))
    if d.get('shape') not in ['rectangular','round']:raise ValueError('Choose rectangular or round device shape')
    if d['shape']=='round' and d['width_mm']!=d['depth_mm']:raise ValueError('A round device uses the same measured diameter for width and depth')
    if not isinstance(d.get('evidence'),str) or not d['evidence'].strip():raise ValueError('Record the source of the physical dimensions')
    if d.get('access_confirmed') is not True:raise ValueError('Review buttons, vents, connectors and the upward removal path')
    boxes=d.get('keep_clear',[])
    if not isinstance(boxes,list) or len(boxes)>20:raise ValueError('Invalid keep-clear volumes')
    for b in boxes:
        if not isinstance(b,dict) or not b.get('label'):raise ValueError('Name each keep-clear region')
        for k in ['min','max']:
            if not isinstance(b.get(k),list) or len(b[k])!=3 or any(type(v) not in (int,float) or not math.isfinite(v) or abs(v)>1000 for v in b[k]):raise ValueError('Keep-clear bounds need three finite millimetre coordinates')
        if any(b['max'][i]<=b['min'][i] for i in range(3)):raise ValueError('Keep-clear volume is empty')
    return d

def identity(d):
    return hashlib.sha256(json.dumps(d,sort_keys=True,separators=(',',':'),allow_nan=False).encode()).hexdigest()

def mount(d):
    import cadquery as cq
    validate(d);m=d.get('mount')
    if not isinstance(m,dict):raise ValueError('New design needs measured mounting holes or a preserved mounting base')
    for k,lo,hi in [('hole_diameter_mm',1,15),('hole_spacing_mm',5,150)]:
        n=m.get(k)
        if type(n) not in (int,float) or not math.isfinite(n) or not lo<=n<=hi:raise ValueError('Measure '+k.replace('_',' '))
    w=d['width_mm']+2*d['clearance_mm']+2*d['wall_mm'];h=d['height_mm'];t=d['wall_mm']
    if m['hole_spacing_mm']+m['hole_diameter_mm']+2*t>h:raise ValueError('Mounting holes do not fit the measured backplate height with edge clearance')
    plate=cq.Solid.makeBox(w,t,h,cq.Vector(-w/2,-t,0))
    for z in [(h-m['hole_spacing_mm'])/2,(h+m['hole_spacing_mm'])/2]:
        plate=plate.cut(cq.Solid.makeCylinder(m['hole_diameter_mm']/2,t+2,cq.Vector(0,-t-1,z),cq.Vector(0,1,0)))
    return plate.clean()

def assemble(core,d,backing_mm=0,rib_mm=0):
    import cadquery as cq
    from geometry import backing_face,bounds,mesh_view
    validate(d);face,axis=backing_face(core);normal=face.normalAt();box=bounds(core)
    # Prefer the +Y face on newly measured plates; imported cores use their proven
    # planar backing face. A rigid frame never scales the preserved interface.
    if d.get('mount'):
        candidates=[f for f in core.Faces() if f.geomType()=='PLANE' and f.normalAt().y>.999 and abs(f.Center().y)<.001]
        if candidates:face=max(candidates,key=lambda f:f.Area());axis=1;normal=face.normalAt()
    up=cq.Vector(0,0,1) if axis!=2 else cq.Vector(0,1,0)
    right=normal.cross(up).normalized();up=right.cross(normal).normalized()
    center=face.Center();origin=cq.Vector(*[(box[i]+box[i+3])/2 for i in range(3)])
    origin=origin+normal*((center-origin).dot(normal))
    frame=cq.Plane(origin=origin,xDir=right,normal=up)
    # Local X is width, Y points away from the protected interface, Z is up.
    w=d['width_mm'];depth=d['depth_mm'];h=d['height_mm'];g=d['clearance_mm'];t=d['wall_mm']
    iw=w+2*g;inside=depth+2*g;bottom=-h/2+t;taper=d.get('support_fraction',.65)
    if type(taper) not in (int,float) or not .35<=taper<=.85:raise ValueError('Unsupported side-support proportion')
    if d.get('fit_coupon'):taper=.2
    # Place the device beyond the complete protected envelope and backing features.
    y0=2*t+backing_mm+rib_mm
    def block(x,y,z,dx,dy,dz):return cq.Solid.makeBox(dx,dy,dz,cq.Vector(x,y,z))
    floor=block(-iw/2-t,y0,bottom-t,iw+2*t,inside+t,t)
    rear=block(-iw/2-t,0,bottom-t,iw+2*t,y0,h+t)
    left=block(-iw/2-t,y0,bottom,t,inside,h*taper)
    rightwall=block(iw/2,y0,bottom,t,inside,h*taper)
    lip=block(-iw/2-t,y0+inside,bottom,iw+2*t,t,h*.20)
    local=rear.fuse(floor,left,rightwall,lip).clean()
    if d['shape']=='round':
        outer=cq.Solid.makeCylinder(w/2+g+t,h*taper,cq.Vector(0,y0+inside/2,bottom),cq.Vector(0,0,1))
        cavity=cq.Solid.makeCylinder(w/2+g,h+2*t,cq.Vector(0,y0+inside/2,bottom),cq.Vector(0,0,1))
        ring=outer.cut(cavity)
        front_open=block(-iw/2-2*t,y0+inside/2,bottom+h*.20,iw+4*t,inside+2*t,h)
        local=rear.fuse(floor,ring.cut(front_open)).clean()
        envelope=cq.Solid.makeCylinder(w/2,h,cq.Vector(0,y0+inside/2,bottom),cq.Vector(0,0,1))
        release=cq.Solid.makeCylinder(w/2,h*2,cq.Vector(0,y0+inside/2,bottom),cq.Vector(0,0,1))
    else:
        envelope=block(-w/2,y0+g,bottom,w,depth,h)
        release=block(-w/2,y0+g,bottom,w,depth,h*2)
    # Preserve an unobstructed exact-face extrusion, including every original hole.
    # This connects the new rear wall without filling original through-hole paths.
    global_shape=local.transformShape(frame.rG)
    envelope=envelope.transformShape(frame.rG);release=release.transformShape(frame.rG)
    protected=cq.Solid.makeBox(*[box[i+3]-box[i] for i in range(3)],cq.Vector(*box[:3]))
    global_shape=global_shape.cut(protected)
    # Clip the connection layer to the original backing face. New device-side walls
    # remain outside this layer, so they can grow without changing locked geometry.
    connection=face.thicken(y0-t)
    connection_zone=block(-1000,0,-1000,2000,y0-t,2000).transformShape(frame.rG)
    global_shape=global_shape.cut(connection_zone).fuse(connection).clean()
    # Keep through-hole corridors clear throughout added material, using face inner wires.
    for wire in face.innerWires():
        corridor=cq.Face.makeFromWires(wire).thicken(y0+inside+t+1)
        global_shape=global_shape.cut(corridor)
    keep=[]
    for b in d.get('keep_clear',[]):
        # Coordinates are device-relative: X across, Y from rear, Z from bottom.
        lo=b['min'];hi=b['max'];v=block(lo[0],y0+g+lo[1],bottom+lo[2],*[hi[i]-lo[i] for i in range(3)]).transformShape(frame.rG)
        global_shape=global_shape.cut(v);keep.append((b['label'],v))
    result=core.fuse(global_shape).clean()
    volume=lambda a,b:abs(a.intersect(b).Volume())
    checks={'device_collision_mm3':volume(result,envelope),'removal_collision_mm3':volume(result,release),'keep_clear_mm3':{label:volume(result,v) for label,v in keep},'mounting_core_hash_rule':'exact original core, no scaling','device_identity':identity(d),'local_frame':{'origin':origin.toTuple(),'normal':normal.toTuple(),'up':up.toTuple()},'upward_removal':True}
    if checks['device_collision_mm3']>1e-4 or checks['removal_collision_mm3']>1e-4 or any(v>1e-4 for v in checks['keep_clear_mm3'].values()):raise ValueError('The preserved interface or holder obstructs the device, access region or removal path')
    if not result.isValid() or len(result.Solids())!=1:raise ValueError('Device holder does not join the mounting interface safely; choose a compatible base')
    checks['device_view']=mesh_view(envelope,identity(d))
    checks['keep_clear_views']=[mesh_view(v,identity(d)+label) for label,v in keep]
    return result,checks
