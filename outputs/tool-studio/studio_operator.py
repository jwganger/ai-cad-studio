"""Local viewer presence and revision-checked CAD commands for Studio operators."""
import math
import re
import threading
import time

from tool_store import Conflict, IntegrityError, current, read, save, uid

_tabs = {}
_view_requests = {}
_lock = threading.Lock()


def live(update=None):
    now = time.monotonic()
    with _lock:
        for key in list(_tabs):
            if now - _tabs[key][0] > 60:
                del _tabs[key]
                _view_requests.pop(key,None)
        if update is not None:
            key = update.get('tab', '')
            if not re.fullmatch('[a-f0-9]{32}', key):
                raise IntegrityError('Invalid viewer tab')
            _tabs[key] = (now, {k: update.get(k) for k in
                          ('tab', 'project', 'revision', 'shown', 'visible', 'selection', 'view_result')})
            request=_view_requests.get(key)
            if request and (update.get('view_result') or {}).get('id')==request['id']:
                _view_requests.pop(key,None);request=None
            return {'ok': True,'request':request}
        return [data for _, data in _tabs.values()]


def geometry(s, rev):
    import json
    return json.loads(s.asset(rev['assets']['view.json']))


def items(view, kind, rev):
    if kind == 'feature':
        return rev.get('manual', {}).get('operations', [])
    if kind not in ('body', 'face', 'edge'):
        raise IntegrityError('Choose a body, face, edge, or history feature')
    return view.get({'body': 'bodies', 'face': 'faces', 'edge': 'edges'}[kind], [])


def resolve(ref, view, rev):
    ident = ref['id']
    expected = None
    # Track a named planar face through accepted offsets using its measured descriptor.
    for op in rev.get('manual', {}).get('operations', []):
        if ref['kind'] == 'face' and not op.get('suppressed') and op.get('target') == ref.get('body') and (op.get('face') == ident or (expected and expected == op.get('operator_source_descriptor'))):
            ident = op.get('operator_result_face', ident)
            expected = op.get('operator_result_descriptor')
    matches = [x for x in items(view, ref['kind'], rev) if x['id'] == ident
               and (not ref.get('body') or x.get('body') == ref['body'])]
    if not matches and expected:
        def near(desc):
            return (desc['kind'] == expected['kind'] and abs(desc['area']-expected['area']) < .0001
                    and all(abs(x-y) < .0001 for key in ('center','bounds')
                            for x,y in zip(desc[key],expected[key])))
        matches = [f for f in view['faces'] if f.get('body') == ref.get('body') and near(f['descriptor'])]
    if not matches and ref.get('anchor'):
        from design_relations import locate
        return locate(ref['anchor'], view['faces'])
    if len(matches) != 1:
        raise IntegrityError('Named geometry changed or is ambiguous. Select its replacement.')
    return matches[0]


def command(s, a):
    from manual_cad import queue
    d = read(s, a['project'])
    if a['command'] in ('record_fit','fit_history'):
        import json
        from tool_store import now
        with s.transaction():
            rows=[json.loads(row[0]) for row in s.db.execute(
            "SELECT payload FROM events WHERE project_id=? AND kind='printed_fit_observation' ORDER BY rowid",
            (d['id'],))]
        revision=a.get('revision')
        if a['command']=='fit_history':
            return [r for r in rows if not revision or revision==r['revision']]
        rev=next((r for r in d['revisions'] if r['id']==revision),None)
        if not rev:
            raise IntegrityError('Identify the saved revision used for the print')
        result=a.get('result')
        note=a.get('note')
        if result not in ('pass','partial','fail') or not isinstance(note,str) or not 0<len(note.strip())<=2000:
            raise IntegrityError('Supply the observed result and a description of the physical test')
        entry=dict(revision=revision,result=result,note=note.strip(),model_step=rev['assets'].get('model.step'))
        for key in ('tested_with','print_settings','print_job'):
            if key in a:
                if not isinstance(a[key],str) or len(a[key])>1000:
                    raise IntegrityError('Invalid '+key)
                entry[key]=a[key]
        token=a.get('request_id')
        if not isinstance(token,str) or not 1<=len(token)<=100:raise IntegrityError('Provide a unique observation request ID')
        old=next((r for r in rows if r['request_id']==token),None)
        if old:
            if any(old.get(k)!=entry.get(k) for k in set(entry)|{'tested_with','print_settings','print_job'}):
                raise Conflict('This request ID belongs to another observation')
            return old
        entry.update(request_id=token,recorded=now())
        s.event(d['id'],'printed_fit_observation',None,entry)
        return entry
    if a['command']=='view':
        key=a.get('tab')
        with _lock:
            seen,tab=_tabs.get(key,(0,{}))
            revision=a.get('revision')
            if time.monotonic()-seen>60 or tab.get('project')!=d['id'] or not revision or revision!=tab.get('revision'):
                raise Conflict('Open the requested revision in Chrome first')
            action=a.get('action')
            if action not in ('front','back','top','bottom','left','right','home','fit','zoom_in','zoom_out','highlight','clear'):
                raise IntegrityError('Unknown viewer action')
            request={'id':uid(),'revision':revision,'action':action}
            if action=='highlight':
                ref=a.get('reference') or d.get('named_geometry',{}).get(a.get('name'))
                if not ref or ref['kind'] not in ('face','edge'):raise IntegrityError('Choose a face or edge')
                candidates=d['revisions']+([(d['proposal']['revision'])] if d.get('proposal') else [])
                rev=next(r for r in candidates if r['id']==revision)
                item=resolve(ref,geometry(s,rev),rev)
                request['reference']=dict(kind=ref['kind'],id=item['id'],body=item['body'])
            if key in _view_requests:raise Conflict('Previous viewer action is awaiting acknowledgement')
            _view_requests[key]=request
            return {'status':'queued','id':request['id']}
    if a['command'] in ('keep','reject'):
        if not d.get('proposal') or d['proposal']['revision']['id']!=a.get('revision'):
            raise Conflict('The requested preview has changed')
        from tool_store import dispatch
        result=dispatch(s,dict(action='tool_decide',project=d['id'],serial=a.get('serial'),decision=a['command']))
        return {'current':result['current'],'serial':result['serial']}
    rev = current(d)
    if not rev or d['serial'] != a.get('serial') or rev['id'] != a.get('revision'):
        raise Conflict('Stale selection. Read the current project and revision.')
    if a['command']!='from_pattern' and (d.get('proposal') or (d.get('work') or {}).get('status') in ('queued', 'running')):
        raise Conflict('Review the pending change before starting another edit.')
    view = geometry(s, rev)
    names = d.setdefault('named_geometry', {})
    verb = a['command']
    if verb in ('save_pattern','from_pattern','set_check'):
        from design_review import configure
        return configure(s,d,rev,view,a,resolve)
    if verb == 'check_fillets':
        return check_fillets(s, d, rev, view, a)
    if verb == 'fillet_checked':
        report = d.get('operator_diagnostic', {})
        if report.get('revision') != rev['id'] or not report.get('accepted'):
            raise IntegrityError('Check the edge group on this revision first.')
        refs = report['accepted']
        op = {'type':'fillet', 'id':uid(), 'name':'Reviewed edge fillets',
              'target':report['body'], 'radius':report['radius'], 'edges':refs}
        result = queue(s, d, {'operations':rev.get('manual',{}).get('operations',[]) + [op]},
                       selection={'kind':'edge','id':refs[0],'body':op['target'],'command':'fillet','mm':op['radius']})
        return {'status':'queued','job':result['work']['id']}
    if verb == 'name':
        name = str(a.get('name', '')).strip()
        if not name or len(name) > 100:
            raise IntegrityError('Use a name of 1–100 characters')
        ref = {k: a['reference'][k] for k in ('kind', 'id', 'body') if k in a['reference']}
        resolve(ref, view, rev)
        if name in names and names[name] != ref and not a.get('rebind'):
            raise Conflict('This name already identifies another feature.')
        names[name] = ref
        save(s, d, d['serial'])
        return {'name': name, 'reference': ref, 'serial': d['serial']}
    ref = names.get(a.get('name')) or a.get('reference')
    if not ref:
        raise IntegrityError('Specify a named feature or an explicit selection')
    item = resolve(ref, view, rev)
    ops = list(rev.get('manual', {}).get('operations', []))
    amount = a.get('mm')
    if verb not in ('align','link') and (type(amount) not in (int, float) or not math.isfinite(amount) or not 0 < abs(amount) <= 2000):
        raise IntegrityError('Enter a nonzero distance in millimeters, up to 2000')
    op = {'id': uid(), 'name': a.get('name') or verb, 'target': item.get('body')}
    if verb in ('offset', 'align', 'link'):
        if ref['kind'] == 'edge':
            faces = [f for f in view['faces'] if f.get('body') == item['body']
                     and item['id'] in f.get('edge_ids', []) and f.get('surface_frame')]
            face = next((f for f in faces if f['id'] == a.get('face')), None)
            if face is None and len(faces) == 1:
                face = faces[0]
            if face is None:
                return {'status': 'choose_face', 'edge': item['id'], 'faces': [
                    {k: f.get(k) for k in ('id','normal','descriptor')} for f in faces]}
            item = face
        elif ref['kind'] != 'face':
            raise IntegrityError('Select a planar face or its bounding edge.')
        if not item.get('normal'):
            raise IntegrityError('Choose a planar boundary face.')
        desc = item['descriptor']
        normal = item['normal']
        if verb in ('align','link'):
            destination = names.get(a.get('to_name')) or a.get('to')
            if not destination or destination.get('kind') != 'face':
                raise IntegrityError('Specify a destination face.')
            other = resolve(destination, view, rev)
            if not other.get('normal') or abs(sum(x*y for x,y in zip(normal,other['normal']))) < .999999:
                raise IntegrityError('The two boundary faces must be parallel.')
            amount = sum(n*(b-c) for n,b,c in zip(normal,other['descriptor']['center'],desc['center']))
            if verb=='align' and abs(amount) < .00001:raise IntegrityError('The faces are already aligned.')
        import hashlib,json
        shift = [n*amount for n in normal]
        expected = dict(desc, center=[(v if delta == 0 else round(v+delta,5)) for v,delta in zip(desc['center'],shift)],
                        bounds=[(v if delta == 0 else round(v+delta,5)) for v,delta in zip(desc['bounds'],shift*2)])
        op['operator_source_descriptor'] = desc
        op['operator_result_descriptor'] = expected
        op['operator_result_face'] = hashlib.sha256(json.dumps(expected,sort_keys=True).encode()).hexdigest()[:24]
        if verb=='link':
            from design_relations import anchor
            op=dict(id=op['id'],type='align_planes',target=item['body'],name=a.get('label') or 'Linked planes',source=anchor(item),destination=anchor(other))
        else:
            op.update(type='face_extrude', face=item['id'], distance=amount, mode='auto')
    elif verb == 'fillet' and ref['kind'] == 'edge' and amount > 0:
        op.update(type='fillet', edges=[item['id']], radius=amount)
    elif verb == 'dimension' and ref['kind'] == 'feature':
        field = a.get('field')
        if field not in ('length','width','height','distance','radius') or type(item.get(field)) not in (int,float):
            raise IntegrityError('Select an existing numeric feature dimension.')
        ops = [dict(x, **{field: amount}) if x['id'] == item['id'] else x for x in ops]
        op = None
    else:
        raise IntegrityError('Unsupported command for this selection')
    if op:
        ops.append(op)
    result = queue(s, d, {'operations': ops}, selection={**ref, 'id':resolve(ref, view, rev)['id'], 'command':verb, 'mm':amount})
    return {'job': result['work']['id'], 'project': d['id'], 'base': rev['id'], 'status': 'queued'}


def check_fillets(s, design, rev, view, request):
    import json
    import subprocess
    import sys
    import tempfile
    from pathlib import Path
    edges = request.get('edges')
    radius = request.get('mm')
    body = request.get('body')
    if not isinstance(edges, list) or not 1 <= len(edges) <= 8 or len(set(edges)) != len(edges):
        raise IntegrityError('Check one to eight distinct edges per group.')
    if type(radius) not in (int,float) or not .01 <= radius <= 100:
        raise IntegrityError('Choose a fillet radius between 0.01 and 100 mm.')
    for ident in edges:
        resolve({'kind':'edge','id':ident,'body':body},view,rev)
    # Use the exact history solids used by preview, including legacy imported bases.
    history = rev.get('manual')
    base = history.get('base_asset') if history is not None else rev['assets']['model.step']
    with tempfile.TemporaryDirectory(prefix='studio-round-check-') as tmp:
        root=Path(tmp)
        if base:(root/'base.step').write_bytes(s.asset(base))
        recipe={'operations':(history or {}).get('operations',[]),'body':body,'edges':edges,'radius':radius}
        (root/'input.json').write_text(json.dumps(recipe))
        try:
            worker=subprocess.run([sys.executable,__file__,tmp],capture_output=True,timeout=22,
                                  creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
        except subprocess.TimeoutExpired:
            worker=None
        report_path=root/'result.json'
        if worker and worker.returncode:
            raise IntegrityError(worker.stderr.decode(errors='replace').strip().splitlines()[-1])
        report=json.loads(report_path.read_text()) if report_path.exists() else {'accepted':[],'failed':{},'pending':edges}
    report.update(revision=rev['id'],body=body,radius=radius)
    design['operator_diagnostic']=report
    save(s,design,request['serial'])
    return report


def probe(root):
    import json
    from manual_geometry import build_bodies, number, volume
    from edge_treatment import treatment
    from OCP.BRepCheck import BRepCheck_Analyzer
    recipe=json.loads((root/'input.json').read_text())
    base=root/'base.step'
    bodies,_=build_bodies(recipe['operations'],str(base) if base.exists() else None)
    shape=bodies[recipe['body']]
    accepted,failed,pending=[],{},list(recipe['edges'])
    def try_edges(ids):
        result=treatment(shape,{'type':'fillet','edges':ids,'radius':recipe['radius']},number)
        if not BRepCheck_Analyzer(result).IsValid() or volume(result)<=0:
            raise ValueError('Invalid solid after fillet')
    def checkpoint():
        temp=root/'result.tmp'
        temp.write_text(json.dumps(dict(accepted=accepted,failed=failed,pending=pending)))
        temp.replace(root/'result.json')
    try:
        try_edges(pending)
    except Exception:
        for ident in list(pending):
            try:
                try_edges(accepted+[ident])
                accepted.append(ident)
            except Exception as exc:
                failed[ident]=str(exc)[:300] or 'Fillet failed in this group'
            pending.remove(ident)
            checkpoint()
    else:
        accepted.extend(pending)
        pending.clear()
        checkpoint()


if __name__=='__main__':
    import sys
    from pathlib import Path
    probe(Path(sys.argv[1]))



