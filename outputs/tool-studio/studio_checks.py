"""Read-only solid checks. Run OCCT in a bounded child process with a private input folder."""
import json
import math
from pathlib import Path
import subprocess
import sys
import tempfile
import threading

limit = threading.BoundedSemaphore(2)


def analyse(store, data):
    from tool_store import read
    design = read(store, data['project'])
    preview = (design.get('proposal') or {}).get('revision')
    revisions = design['revisions'] + ([preview] if preview else [])
    revision = next((r for r in revisions if r['id'] == data['revision']), None)
    if not revision:
        raise ValueError('Revision changed. Reopen Design checks.')
    files = revision.get('body_assets', {})
    pair = [data['fixed'], data['moving']]
    if pair[0] == pair[1] or any(key not in files for key in pair):
        raise ValueError('Choose two different solid bodies in this revision.')
    axis = data.get('axis', '+Z')
    travel = data.get('travel', 0)
    steps = data.get('steps', 4)
    if (axis not in ('+X','-X','+Y','-Y','+Z','-Z') or type(steps) is not int or not 1 <= steps <= 24
            or type(travel) not in (float,int) or not 0 <= travel <= 2000):
        raise ValueError('Check travel must be 0 to 2000 mm with 1 to 24 intervals.')
    if not limit.acquire(blocking=False):
        raise ValueError('Two solid checks are running. Retry after one finishes.')
    try:
        with tempfile.TemporaryDirectory(prefix='studio-check-') as tmp:
            folder = Path(tmp)
            for i,key in enumerate(pair):
                (folder/f'{i}.step').write_bytes(store.asset(files[key]['model.step']))
            runner = Path(sys.executable).with_name('python.exe') if sys.platform=='win32' else Path(sys.executable)
            job = subprocess.run([str(runner),str(Path(__file__).resolve()),tmp,axis,str(travel),str(steps)],
                                 capture_output=True,timeout=min(360,100+steps*15),creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
            if job.returncode:
                raise ValueError('Could not measure both STEP solids. Check body validity.')
            result = json.loads((folder/'result.json').read_bytes())
            return dict(result, revision=revision['id'], pair=pair)
    except subprocess.TimeoutExpired:
        raise ValueError('Solid check timed out. Try fewer travel intervals.')
    finally:
        limit.release()


def check(a,b,axis='+Z',travel=0,steps=4):
    from manual_geometry import bounds, volume, transformed, view, compound
    from OCP.BRepExtrema import BRepExtrema_DistShapeShape
    from OCP.BRepAlgoAPI import BRepAlgoAPI_Common
    from OCP.BRepCheck import BRepCheck_Analyzer
    from OCP.BRepGProp import BRepGProp
    from OCP.GProp import GProp_GProps
    from OCP.TopExp import TopExp_Explorer
    from OCP.TopAbs import TopAbs_FACE, TopAbs_SOLID
    from OCP.TopoDS import TopoDS
    from OCP.BRepAdaptor import BRepAdaptor_Surface
    from OCP.GeomAbs import GeomAbs_Plane
    for shape in (a,b):
        if not TopExp_Explorer(shape,TopAbs_SOLID).More() or not BRepCheck_Analyzer(shape).IsValid():
            raise ValueError('Expected valid solids')

    def common(first,second):
        op=BRepAlgoAPI_Common(first,second)
        if not op.IsDone() or op.Shape().IsNull():
            raise ValueError('Intersection failed')
        return op.Shape()

    def planes(shape):
        iterator=TopExp_Explorer(shape,TopAbs_FACE)
        while iterator.More():
            face=TopoDS.Face_s(iterator.Current())
            iterator.Next()
            surf=BRepAdaptor_Surface(face)
            if surf.GetType()==GeomAbs_Plane and abs(surf.Plane().Axis().Direction().Z())>0.99999999:
                yield face,bounds(face)

    def display(shape):
        return [{k:f[k] for k in ('positions','triangles')} for f in view(shape,'check')]

    rows=[]
    first_hit=None
    overlays=[]
    direction='XYZ'.index(axis[1])
    from fit_review import envelope
    interval=envelope(bounds(a),bounds(b),axis,travel)
    positions=[travel*i/steps for i in range(steps+1)] if travel else [0.]
    if interval and 0 < interval[0] and interval[1] < travel and not any(interval[0]<t<interval[1] for t in positions):
        positions.append(sum(interval)/2)
        positions.sort()
    for i,position in enumerate(positions):
        offset=[0.,0.,0.]
        offset[direction]=(1 if axis[0]=='+' else -1)*position
        moved=transformed(b,offset) if i else b
        distance=BRepExtrema_DistShapeShape()
        distance.SetMultiThread(True)
        distance.LoadS1(a)
        distance.LoadS2(moved)
        distance.Perform()
        if not distance.IsDone() or not distance.NbSolution():
            raise ValueError('Distance calculation failed')
        gap=distance.Value()
        overlap=0.
        if gap<1e-6:
            hit=common(a,moved)
            overlap=abs(volume(hit)) if TopExp_Explorer(hit,TopAbs_SOLID).More() else 0.
            if overlap>1e-5 and first_hit is None:
                first_hit=i
                overlays=display(hit)
        points=[list(p.Coord()) for p in (distance.PointOnShape1(1),distance.PointOnShape2(1))]
        rows.append(dict(travel=position,gap=gap,overlap=overlap,points=points,offset=offset))
    patches=[]
    area=0.
    if rows[0]['gap']<1e-6 and rows[0]['overlap']<=1e-5:
        # Only the bottom of the lifted body bears on the stationary part.
        z=bounds(b)[2]
        bottom=[f for f,bb in planes(b) if abs(bb[2]-z)<1e-5]
        top=[f for f,bb in planes(a) if abs(bb[2]-z)<1e-5]
        if top and bottom:
            bearing=common(compound(top),compound(bottom))
            props=GProp_GProps()
            BRepGProp.SurfaceProperties_s(bearing,props)
            area=abs(props.Mass())
            if area>1e-6:
                patches=display(bearing)
    return dict(samples=rows,envelope_interval=interval,first_hit=first_hit,intersection=overlays,bearing=patches,area=area)


def references(store, data):
    from tool_store import read, uid
    design = read(store,data['project'])
    items = {}
    for row in store.db.execute("SELECT payload FROM events WHERE project_id=? AND kind='design_reference' ORDER BY rowid",(design['id'],)):
        event=json.loads(row[0])
        if event['action']=='add':
            items[event['key']]=event
        else:
            items.pop(event['key'],None)
    action=data.get('action')
    if action=='list':
        return list(items.values())
    revisions=[r['id'] for r in design['revisions']]
    if design.get('proposal'):
        revisions.append(design['proposal']['revision']['id'])
    if data.get('revision') not in revisions:
        raise ValueError('Reference revision changed.')
    if action=='add':
        item=data['item']
        if not all(isinstance(item.get(k),str) and 0<len(item[k].strip())<=90 for k in ('name','note')):
            raise ValueError('Supply a name and source.')
        if item['quality'] not in ('Estimated','CAD bounds','Measured','Published') or item['kind'] not in ('Box','Vertical cylinder'):
            raise ValueError('Invalid reference type.')
        if not all(type(item.get(k)) in (float,int) and .01<=item[k]<=5000 for k in ('w','d','h')):
            raise ValueError('Invalid reference size.')
        if item['kind']=='Vertical cylinder' and item['w']!=item['d']:
            raise ValueError('Cylinder diameters must agree.')
        fields={k:item[k] for k in ('name','note','quality','kind','w','d','h')}
        if any(all(entry[k]==v for k,v in fields.items()) for entry in items.values()):
            return list(items.values())
        if len(items)>=60:raise ValueError('Maximum 60 reference envelopes per project.')
        event=dict(fields,action=action,key=uid(),revision=data['revision'])
        items[event['key']]=event
    elif action=='remove' and data.get('key') in items:
        event=dict(action=action,key=data['key'],revision=data['revision'])
        del items[event['key']]
    else:
        raise ValueError('Unknown reference or action.')
    store.event(design['id'],'design_reference',None,event)
    return list(items.values())


if __name__=='__main__':
    from manual_geometry import read_step
    folder=Path(sys.argv[1])
    report=check(read_step(folder/'0.step'),read_step(folder/'1.step'),sys.argv[2],float(sys.argv[3]),int(sys.argv[4]))
    (folder/'result.json').write_text(json.dumps(report,allow_nan=False))

