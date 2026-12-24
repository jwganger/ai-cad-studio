"""Linked accessory projects and deterministic fit previews."""
import io,json,math
from tool_store import *

def position(a):
    out={}
    for k in ['translation','rotation']:
        v=a.get(k,[0,0,0])
        if len(v)!=3 or any(type(x) not in (float,int) or not math.isfinite(x) or abs(x)>10000 for x in v):raise IntegrityError('Invalid position')
        out[k]=v
    return out

def create_accessory(s,a):
    request=a.get('request_id')
    if request:
        old=s.db.execute("SELECT payload FROM events WHERE kind='accessory_created_request' AND json_extract(payload,'$.request')=?",(request,)).fetchone()
        if old:return read(s,json.loads(old[0])['project'])
    parent=read(s,a['tool']);entry=parent.get('library_entry')
    if not entry:raise IntegrityError('Save the tool to the library first')
    rev=next(r for r in parent['revisions'] if r['id']==entry['revision'])
    mode=a.get('mode','adapt')
    if mode not in ['adapt','scratch']:raise IntegrityError('Unknown accessory creation mode')
    d=create(s,{'name':a.get('name') or entry['name']+(' tray' if mode=='scratch' else ' hanger')})
    d['accessory_mode']=mode
    d['kind']='accessory';d['orientation']=parent['orientation']
    d['target_tool']={'project':parent['id'],'revision':rev['id'],'name':entry['name'],'assets':dict(rev['assets']),'bounds':rev['bounds'],'scale_confirmed':entry['scale_confirmed'],'position':position({})}
    d['identity']['confirmed']=True
    save(s,d,d['serial'])
    if request:s.event(d['id'],'accessory_created_request',None,{'request':request,'project':d['id']})
    return d

def stl_step(raw,out):
    import trimesh,cadquery as cq
    m=trimesh.load_mesh(io.BytesIO(raw),file_type='stl',process=True)
    if not len(m.faces) or len(m.faces)>12000:raise IntegrityError('Editable STL import supports up to 12,000 triangles. Use STEP for a larger hanger.')
    if not m.is_watertight or not m.is_winding_consistent or not m.is_volume:raise IntegrityError('STL must be a closed, consistently oriented solid. Repair the file or use STEP.')
    solids=[]
    for part in m.split():
        faces=[cq.Face.makeFromWires(cq.Wire.makePolygon([cq.Vector(*v) for v in triangle],close=True)) for triangle in part.triangles]
        solid=cq.Solid.makeSolid(cq.Shell.makeShell(faces)).fix()
        if not solid.isValid() or abs(solid.Volume()-part.volume)>max(.001,part.volume*1e-5):raise IntegrityError('STL could not be converted without changing its volume')
        solids.append(solid)
    path=out/'converted.step';cq.exporters.export(cq.Compound.makeCompound(solids),str(path));return path.read_bytes()

def placed(shape,p):
    for axis,angle in zip([(1,0,0),(0,1,0),(0,0,1)],p['rotation']):
        if angle:shape=shape.rotate((0,0,0),axis,angle)
    return shape.translate(tuple(p['translation']))

def unplaced(shape,p):
    shape=shape.translate(tuple(-v for v in p['translation']))
    for axis,angle in reversed(list(zip([(1,0,0),(0,1,0),(0,0,1)],p['rotation']))):
        if angle:shape=shape.rotate((0,0,0),axis,-angle)
    return shape

def run(root,d,a,out):
    import cadquery as cq
    from tool_geometry import vol,validate_tool,mesh_view
    rev=current(d);target=d.get('target_tool')
    if a['action']=='tool_accessory_check' and d.get('proposal',{}):rev=d['proposal']['revision']
    if not rev or not target:raise IntegrityError('Import and keep a hanger first')
    s=ReleaseStore(root)
    try:
        (out/'hanger.step').write_bytes(s.asset(rev['assets']['model.step']))
        (out/'battery.step').write_bytes(s.asset(target['assets']['model.step']))
    finally:s.close()
    hanger=cq.importers.importStep(str(out/'hanger.step')).val();battery=placed(cq.importers.importStep(str(out/'battery.step')).val(),d.get('proposal',{}).get('starting_position',target['position']) if d.get('proposal') else target['position'])
    battery=unplaced(battery,d.get('holder_position',position({})))
    intersection=hanger.intersect(battery);overlap=vol(intersection);check={'revision':rev['id'],'target_revision':target['revision'],'position':target['position'],'overlap':overlap,'physical_verified':False,'note':'Static solid overlap only; insertion path, latch action and physical fit are not verified.'}
    if a['action']=='tool_accessory_check':
        if overlap>1e-6:check['view']=mesh_view(intersection,'collision')
        return None,check
    gap=a.get('clearance',0)
    if type(gap) not in (int,float) or not math.isfinite(gap) or not 0<=gap<=10:raise IntegrityError('Clearance must be between 0 and 10 model units')
    cutter=battery
    if gap:
        from OCP.BRepOffsetAPI import BRepOffsetAPI_MakeOffsetShape
        parts=[]
        for solid in battery.Solids():
            op=BRepOffsetAPI_MakeOffsetShape();op.PerformByJoin(solid.wrapped,gap,1e-5)
            if not op.IsDone():raise IntegrityError('Clearance offset failed. Try a smaller clearance; current hanger is unchanged.')
            expanded=cq.Shape.cast(op.Shape())
            if not expanded.isValid() or not expanded.Solids():raise IntegrityError('Clearance offset did not produce a valid solid')
            parts.append(expanded)
        cutter=cq.Compound.makeCompound(parts)
    result=hanger.cut(cutter).clean()
    if vol(hanger)-vol(result)<1e-6:raise IntegrityError('No material to remove at this position. Position the battery inside the hanger first.')
    report=validate_tool(result,out);view=mesh_view(result,report['step_hash']);view['bounds']=report['bounds']
    (out/'view.json').write_text(canonical(view),encoding='utf-8');(out/'report.json').write_text(canonical(report),encoding='utf-8')
    s=ReleaseStore(root)
    try:assets={n:s.put((out/n).read_bytes()) for n in ['model.step','model.stl','view.json','report.json']}
    finally:s.close()
    r={'id':uid(),'created':now(),'assets':assets,'features':[],'base_asset':assets['model.step'],'bounds':report['bounds'],'unknowns':['Review wall thickness, mounting holes and latch clearance. Physical fit untested.'],'note':'Battery clearance cut: '+str(gap)+' model units','scaled':False}
    return {'base':rev['id'],'kind':'accessory_cut','revision':r},check


def validate_mate(m):
    if m is None:return None
    if not isinstance(m,dict):raise IntegrityError('Invalid mate')
    out={}
    for part in ['battery','holder']:
        c=m.get(part,{})
        checked=position({'translation':c.get('point',[]),'rotation':c.get('normal',[])})
        n=checked['rotation'];length=math.sqrt(sum(x*x for x in n))
        if abs(length-1)>.01:raise IntegrityError('Invalid mating surface normal')
        out[part]={'point':checked['translation'],'normal':n,'face':str(c.get('face',''))[:100]}
        if type(c.get('triangle')) is int and 0<=c['triangle']<1000000:out[part]['triangle']=c['triangle']
    if m.get('axis') not in ['x','y','z']:raise IntegrityError('Invalid insertion axis')
    out['axis']=m['axis']
    for key in ['gap','slide','side','turn']:
        v=m.get(key,0)
        if type(v) not in (float,int) or not math.isfinite(v) or abs(v)>10000:raise IntegrityError('Invalid mate offset')
        out[key]=v
    return out
