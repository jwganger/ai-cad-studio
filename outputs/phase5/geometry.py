"""Trusted container/layout/splitting worker. All lengths are millimetres."""
import sys,json,math,hashlib,itertools
from pathlib import Path
import cadquery as cq
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'outputs/phase2'))
from geometry_worker import bounds,mesh_view,validate_mesh
LIMIT=[238,256,250]
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def num(v,lo,hi):
    if type(v) not in (int,float) or not math.isfinite(v) or not lo<=v<=hi:raise ValueError(f'Measurement must be between {lo} and {hi} mm')
    return v
def load(path,h):
    if sha(path)!=h:raise ValueError('Source geometry changed')
    s=cq.importers.importStep(str(path)).val()
    if not s.isValid() or len(s.Solids())!=1:raise ValueError('Source must contain one valid editable solid')
    return s
def vol(s):return abs(s.Volume()) if s.Solids() else 0
def block(lo,hi):return cq.Solid.makeBox(*[hi[i]-lo[i] for i in range(3)],cq.Vector(*lo))
def face_xy(s):
    b=bounds(s);faces=[f for f in s.Faces() if f.geomType()=='PLANE' and abs(f.normalAt().z)>.99999 and abs(f.Center().z-b[2])<.01]
    if not faces:raise ValueError('A verified horizontal base profile is required')
    return max(faces,key=lambda f:f.Area())
def prism(wire,z,h):
    wire=wire.translate((0,0,z-wire.Center().z));return cq.Solid.extrudeLinear(wire,[],cq.Vector(0,0,h))
def inset(wire,gap):
    if not gap:return wire
    wires=wire.offset2D(-gap)
    if len(wires)!=1:raise ValueError('Clearance disconnects the boundary; choose a valid minimum feature')
    return wires[0]
def check(s,out,name,fit=True):
    if not s.isValid() or len(s.Solids())!=1 or vol(s)<=0:raise ValueError('Result is not one connected valid solid')
    b=bounds(s);size=[b[i+3]-b[i] for i in range(3)];fits=all(size[i]<=LIMIT[i]+.001 for i in range(3))
    if fit and not fits:raise ValueError('Section exceeds the printer envelope; split before export')
    step=out/(name+'.step');stl=out/(name+'.stl');cq.exporters.export(s,str(step));r=cq.importers.importStep(str(step)).val();a=s.cut(r);c=r.cut(s)
    if not r.isValid() or not a.isValid() or not c.isValid() or vol(a)+vol(c)>.001:raise ValueError('Editable STEP roundtrip changed geometry')
    r.exportStl(str(stl),tolerance=.015,angularTolerance=.08,relative=False);m=validate_mesh(r,stl,b)
    if not m['passed']:raise ValueError('STL failed manifold or dimensional checks')
    return {'step':step.name,'stl':stl.name,'step_hash':sha(step),'stl_hash':sha(stl),'bounds':b,'fits_printer':fits,'mesh':m,'roundtrip_difference_mm3':vol(a)+vol(c),'quantity':1}
def master(d):
    mode=d['shape']
    if mode=='box':s=block([0,0,0],[num(d['width_mm'],1,2000),num(d['depth_mm'],1,2000),num(d['height_mm'],1,2000)])
    elif mode=='round':s=cq.Solid.makeCylinder(num(d['diameter_mm'],1,1000)/2,num(d['height_mm'],1,1000))
    else:
        raw=load(d['source_path'],d['source_hash']);b=bounds(raw)
        if mode=='footprint':s=prism(face_xy(raw).outerWire(),0,num(d['height_mm'],1,1000))
        elif mode=='solid':s=raw
        else:raise ValueError('Unknown envelope input')
        face=d.get('resting_face','base')
        if face not in ['base','front','side']:raise ValueError('Choose the tool resting face')
        if mode=='solid' and face!='base':s=s.rotate((0,0,0),(1,0,0) if face=='front' else (0,1,0),90)
        b=bounds(s);s=s.translate((-b[0],-b[1],-b[2]))
    return s
def tool_profile(s,clearance):
    # The convex vertical insertion envelope deliberately excludes undercuts.
    # It is conservative, explicit in the preview, and retains the original asset.
    vertices,_=s.tessellate(.02,.1)
    import numpy as np
    from scipy.spatial import ConvexHull
    pts=np.unique(np.round(np.array([[v.x,v.y] for v in vertices]),7),axis=0)
    hull=ConvexHull(pts);wire=cq.Wire.makePolygon([cq.Vector(*pts[i],0) for i in hull.vertices],close=True)
    if clearance:
        wires=wire.offset2D(clearance)
        if len(wires)!=1:raise ValueError('Tool clearance envelope failed')
        wire=wires[0]
    return wire
def insert(d):
    container=load(d['container_path'],d['container_hash']);b=bounds(container);height=num(d['height_mm'],1,b[5]-b[2]);floor=num(d['floor_mm'],.5,height);wall=num(d['wall_mm'],.5,30);gap=num(d['clearance_mm'],0,5)
    if floor<wall:raise ValueError('Floor is below the specified minimum feature; increase floor thickness')
    wire=inset(face_xy(container).outerWire(),gap);body=prism(wire,b[2],floor if d.get('stage')=='footprint' else height)
    if vol(body.cut(container))>.001:raise ValueError('Insert exceeds the verified container envelope')
    safe=prism(inset(wire,wall),b[2],b[5]-b[2]+height+10);cavities=[];placed=[];positions=[]
    if d.get('stage')=='footprint':return body,{'container_unchanged':True,'outside_container_mm3':vol(body.cut(container)),'minimum_interface':True},[]
    cursor=wall+gap;row=wall+gap;rowdepth=0
    for item in d.get('tools',[]):
        tool=load(item['path'],item['hash']);tb=bounds(tool);tool=tool.translate((-tb[0],-tb[1],-tb[2]));rotation=item.get('rotation',0)
        if rotation not in [0,90,180,270]:raise ValueError('Tool rotation must be a quarter turn')
        tool=tool.rotate((0,0,0),(0,0,1),rotation);tb=bounds(tool);tool=tool.translate((-tb[0],-tb[1],-tb[2]));tb=bounds(tool);g=num(item['clearance_mm'],0,5);access=num(item.get('access_mm',0),0,60)
        w=tb[3]-tb[0];depth=tb[4]-tb[1];th=tb[5]-tb[2]
        if item.get('x') is None or item.get('y') is None:
            if cursor+w+g+wall>b[3]-b[0]:cursor=wall+gap;row+=rowdepth+wall+2*g;rowdepth=0
            x=cursor+g;y=row+g;cursor+=w+2*g+wall;rowdepth=max(rowdepth,depth)
        else:x=num(item['x'],0,2000);y=num(item['y'],0,2000)
        tool=tool.translate((b[0]+x,b[1]+y,b[2]+floor));wiretool=tool_profile(tool,g);cut=prism(wiretool,b[2]+floor,b[5]-b[2]+1)
        if access:
            c=tool.Center();scoop=cq.Solid.makeCylinder(access/2,b[5]-b[2]+1,cq.Vector(bounds(tool)[3],c.y,b[2]+floor));cut=cut.fuse(scoop).clean()
        elif floor+th<=height:raise ValueError('Tool is recessed: add finger access or lower the insert height')
        if vol(tool.cut(container))>.001:raise ValueError('Tool exceeds the verified container/lid clearance')
        if vol(cut.cut(safe))>.001:raise ValueError('A cavity or finger opening violates the boundary/minimum edge wall; move it inward')
        expanded=face_xy(cut).outerWire().offset2D(wall/2)
        if len(expanded)!=1:raise ValueError('Finger access minimum-wall envelope failed')
        separation=prism(expanded[0],b[2]+floor,b[5]-b[2]+1)
        for previous in placed:
            if vol(separation.intersect(previous))>.001:raise ValueError('Tools are too close for the required wall; move a tool')
        for previous in cavities:
            if vol(cut.intersect(previous))>.001:raise ValueError('Finger access overlaps another cavity')
        placed.append(separation);cavities.append(cut);positions.append({'master':item['master'],'x':x,'y':y,'rotation':rotation,'clearance_mm':g,'access_mm':access})
        body=body.cut(cut).clean()
    if not cavities:raise ValueError('Choose at least one verified tool or accessory')
    if not body.isValid() or len(body.Solids())!=1:raise ValueError('Cavities disconnect the insert; revise the layout')
    return body,{'container_unchanged':True,'outside_container_mm3':vol(body.cut(container)),'minimum_interface':False,'positions':positions,'tool_access':'Conservative convex vertical cavities, upward removal','minimum_feature_mm':wall,'cavity_collision_mm3':[vol(body.intersect(c)) for c in cavities]},cavities
def split(s,d,protected):
    b=bounds(s);diam=num(d['diameter_mm'],1,20);clear=num(d['clearance_mm'],0,1);depth=num(d['engagement_mm'],2,40);web=num(d['web_mm'],.5,20)
    joint_type=d.get('joint_type','pins')
    if joint_type not in ['pins','lap']:raise ValueError('Choose pin or stepped-lap alignment')
    radius=diam/2+clear;axes=[]
    for axis in range(3):
        limit=LIMIT[axis]-(depth if joint_type=='lap' else 0)
        count=math.ceil((b[axis+3]-b[axis])/limit);cuts=[b[axis]]
        for k in range(1,count):
            target=b[axis]+(b[axis+3]-b[axis])*k/count;choice=None
            for offset in [0,5,-5,10,-10,20,-20,30,-30]:
                at=target+offset;lo=b[:3].copy();hi=b[3:].copy();lo[axis]=at-.01;hi[axis]=at+.01
                if at-cuts[-1]<=limit and b[axis+3]-at<=(count-k)*limit and not any(vol(p.intersect(block(lo,hi)))>.0001 for p in protected):choice=at;break
            if choice is None:raise ValueError('No printable split avoids the protected interface; choose another orientation or separate adapter')
            cuts.append(choice)
        cuts.append(b[axis+3]);axes.append(cuts)
    cells=[]
    for idx in itertools.product(*[range(len(a)-1) for a in axes]):
        lo=[axes[i][idx[i]] for i in range(3)];hi=[axes[i][idx[i]+1] for i in range(3)];part=s.intersect(block(lo,hi))
        if vol(part)>.001:
            if len(part.Solids())!=1:raise ValueError('A split creates disconnected islands; change the split strategy')
            cells.append({'index':idx,'shape':part,'lo':lo,'hi':hi})
    if len(cells)<2:raise ValueError('This part already fits the printer; no split is needed')
    joints=[];pins=[];removed=[]
    for i,a in enumerate(cells):
        for j,c in enumerate(cells[i+1:],i+1):
            differences=[k for k in range(3) if a['index'][k]!=c['index'][k]]
            if len(differences)!=1:continue
            axis=differences[0]
            if c['index'][axis]-a['index'][axis]!=1:continue
            seam=a['hi'][axis];other=[k for k in range(3) if k!=axis];centers=[]
            if joint_type=='lap':
                if axis==2:raise ValueError('Height splits require pin alignment')
                lo=[max(a['lo'][k],c['lo'][k]) for k in range(3)];hi=[min(a['hi'][k],c['hi'][k]) for k in range(3)];lo[axis]=seam;hi[axis]=seam+depth
                mid=(lo[2]+hi[2])/2
                if mid-lo[2]<web or hi[2]-mid-clear<web:raise ValueError('Lap joint is below the specified minimum wall')
                hi[2]=mid;patch=s.intersect(block(lo,hi));cut_hi=hi.copy();cut_hi[2]+=clear;cut=s.intersect(block(lo,cut_hi))
                if vol(patch)<.01 or any(vol(cut.intersect(p))>.001 for p in protected):raise ValueError('Lap joint is empty or intersects a protected feature')
                a['shape']=a['shape'].fuse(patch).clean();c['shape']=c['shape'].cut(cut).clean();removed.append(cut)
                joints.append({'sections':[i+1,j+1],'axis':axis,'at_mm':seam,'type':'stepped lap','engagement_mm':depth,'clearance_mm':clear,'minimum_web_mm':web});continue
            for f,g in itertools.product([.25,.75,.5,.15,.85],[.5,.25,.75]):
                center=[0.,0.,0.];center[axis]=seam
                for k,q in zip(other,[f,g]):center[k]=max(a['lo'][k],c['lo'][k])+q*(min(a['hi'][k],c['hi'][k])-max(a['lo'][k],c['lo'][k]))
                vector=[0,0,0];vector[axis]=1;start=center.copy();start[axis]-=depth
                socket=cq.Solid.makeCylinder(radius,depth*2,cq.Vector(*start),cq.Vector(*vector));guard=cq.Solid.makeCylinder(radius+web,depth*2,cq.Vector(*start),cq.Vector(*vector))
                if vol(guard.cut(s))>.001 or any(vol(socket.intersect(p))>.001 for p in protected):continue
                if any(math.dist(center,old)<(diam+2*clear+2*web) for old in centers):continue
                centers.append(center);removed.append(socket);a['shape']=a['shape'].cut(socket).clean();c['shape']=c['shape'].cut(socket).clean()
                pin=cq.Solid.makeCylinder(diam/2,depth*2-clear*2,cq.Vector(*[start[k]+(clear if k==axis else 0) for k in range(3)]),cq.Vector(*vector));pins.append(pin)
                joints.append({'sections':[i+1,j+1],'axis':axis,'center':center,'type':'separate alignment pin','diameter_mm':diam,'clearance_mm':clear,'engagement_mm':depth,'minimum_web_mm':web})
                if len(centers)==2:break
            if len(centers)<2:raise ValueError('A seam lacks room for two supported alignment pins; use smaller verified joint dimensions or a thicker connection area')
    if not joints:raise ValueError('Split sections do not share a joinable interface')
    pieces=[c['shape'] for c in cells]+pins
    # Sequential subtraction avoids OCC treating a compound of touching pieces
    # as a single boolean argument and dropping a coincident section.
    missing=s
    for piece in pieces:missing=missing.cut(piece)
    for socket in removed:missing=missing.cut(socket)
    excess=sum(vol(piece.cut(s)) for piece in pieces)
    if any(vol(a.intersect(c))>.001 for i,a in enumerate(pieces) for c in pieces[i+1:]):raise ValueError('Assembly sections overlap; choose another joint strategy')
    if not missing.isValid() or vol(missing)>.001 or excess>.001:raise ValueError('Split changed geometry outside approved joint sockets')
    # Native piece poses are kept for reconstruction; each STL is translated for printing.
    parts=[]
    for n,part in enumerate([c['shape'] for c in cells]+pins,1):
        pb=bounds(part);parts.append((part,{'role':'section' if n<=len(cells) else 'alignment pin','assembly_translation':pb[:3]}))
    return parts,{'joints':joints,'section_count':len(cells),'pin_count':len(pins),'outside_joint_change_mm3':vol(missing),'assembly_excess_mm3':excess,'strength_note':'Pins align the sections; assembled strength and fastening/bonding require physical validation. Seams avoid locked interfaces and retain the specified material around each socket.'}
def run(d,out):
    out=Path(out);out.mkdir(parents=True,exist_ok=True);kind=d['kind'];aux=[];section_views=[]
    if kind=='master':s=master(d['definition']);checks={'physical_verification':'Requires explicit owner evidence; geometry validation alone is insufficient'}
    elif kind=='insert':s,checks,aux=insert(d)
    elif kind=='split':s=load(d['source_path'],d['source_hash']);checks={}
    else:raise ValueError('Unknown trusted operation')
    original=check(s,out,'model',False);parts=[]
    if kind=='split' or (kind=='insert' and not original['fits_printer'] and d.get('split')):
        protected=[]
        for p in d.get('protected',[]):
            shape=load(p['path'],p['hash']);matrix=p.get('transform')
            if matrix:shape=shape.transformShape(cq.Matrix(matrix))
            protected.append(shape)
        sections,result=split(s,d['split'],protected);checks['splitting']=result
        if d.get('stage')=='footprint' and kind=='split':
            joint=result['joints'][0];axis=joint['axis'];sb=bounds(s);lo=sb[:3].copy();hi=sb[3:].copy();seam=joint.get('at_mm',joint.get('center',[0,0,0])[axis]);depth=d['split']['engagement_mm'];pad=d['split']['diameter_mm']/2+d['split']['clearance_mm']+d['split']['web_mm']
            lo[axis]=max(lo[axis],seam-depth-pad);hi[axis]=min(hi[axis],seam+depth+pad)
            if joint['type']=='separate alignment pin':
                centers=[j['center'] for j in result['joints'] if j['sections']==joint['sections']]
                for k in range(3):
                    if k!=axis:lo[k]=min(c[k] for c in centers)-pad;hi[k]=max(c[k] for c in centers)+pad
            crop=block(lo,hi);s=s.intersect(crop);sections=[(p.intersect(crop),meta) for p,meta in sections if vol(p.intersect(crop))>.001]
            original=check(s,out,'model',False);checks['minimum_interface']=True;checks['coupon_scope']='Exact first approved seam and alignment geometry; all other seams require final assembled strength testing'
        for i,(part,meta) in enumerate(sections,1):
            section_views.append(mesh_view(part,str(i)))
            b=bounds(part);shift=[-b[k] for k in range(3)];record=check(part.translate(tuple(shift)),out,'part-'+str(i));record.update(meta);parts.append(record)
    elif original['fits_printer']:parts=[{**original,'role':'insert' if kind=='insert' else 'envelope','assembly_translation':[0,0,0]}]
    view=mesh_view(s,original['step_hash']);view['cavities']=[mesh_view(v,str(i)) for i,v in enumerate(aux)];view['sections']=section_views;(out/'view.json').write_text(json.dumps(view))
    # Check identity excludes only the temporary materialization paths.
    def clean(v):
        if isinstance(v,dict):return {k:clean(x) for k,x in v.items() if k not in ['source_path','container_path','path']}
        if isinstance(v,list):return [clean(x) for x in v]
        return v
    report={'passed':True,'worker':'release-v1','kind':kind,'request':clean(d),'source':original,'parts':parts,'checks':checks,'export_ready':bool(parts),'requires_split':not original['fits_printer'],'physical_tests':'Not performed; owner approval and product tests required','units':'mm'}
    (out/'report.json').write_text(json.dumps(report));return report
if __name__=='__main__':
    out=Path(sys.argv[2])
    try:print(json.dumps(run(json.loads(Path(sys.argv[1]).read_text()),out)))
    except Exception as e:out.mkdir(parents=True,exist_ok=True);(out/'failure.json').write_text(json.dumps({'error':str(e)}));raise
