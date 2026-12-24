"""Revision-pinned design patterns and measurements for native CAD edits."""
import copy
import math

from design_relations import anchor, gap, locate
from tool_store import create, current, read, save, uid, IntegrityError


def configure(store, design, rev, view, request, resolve):
    command = request['command']
    name = str(request.get('name','')).strip()
    if not 0 < len(name) <= 100:
        raise IntegrityError('Give this pattern or measurement a name')
    if command == 'save_pattern':
        patterns = design.setdefault('design_patterns',{})
        if name in patterns:
            raise IntegrityError('That pattern name already exists')
        keys = ('components','active_component','named_geometry','design_checks','orientation','scale','protections','accepted_corrections')
        patterns[name] = dict(revision=rev['id'], settings={k:copy.deepcopy(design[k]) for k in keys if k in design},
                              fit_note=str(request.get('fit_note','Physical fit unverified'))[:500])
    elif command == 'from_pattern':
        pattern = design.get('design_patterns',{}).get(request.get('pattern'))
        if not pattern:
            raise IntegrityError('Unknown saved pattern')
        source = next(r for r in design['revisions'] if r['id']==pattern['revision'])
        project = create(store,{'name':name})
        revision = copy.deepcopy(source)
        revision['id'] = uid()
        project.update(copy.deepcopy(pattern['settings']))
        project.update(current=revision['id'], revisions=[revision], pattern_source=dict(project=design['id'],revision=source['id'],name=request['pattern'],fit_note=pattern['fit_note']))
        save(store,project,project['serial'])
        return {'project':project['id'],'revision':revision['id']}
    else:
        kind = request.get('check')
        checks = design.setdefault('design_checks',{})
        if kind == 'wall':
            refs = [anchor(resolve(design['named_geometry'][request[k]],view,rev)) for k in ('first','second')]
            gap(*refs)
            target = request.get('target_mm')
            if type(target) not in (int,float) or not math.isfinite(target) or target<=0:
                raise IntegrityError('Enter a positive target wall thickness')
            check = dict(kind=kind, faces=refs, target_mm=target)
        elif kind in ('case_envelope','tool_clearance'):
            target = request['body']
            if target not in rev.get('body_assets',{}):raise IntegrityError('Unknown insert body')
            other = read(store,request['reference_project'])
            other_rev = next(r for r in other['revisions'] if r['id']==request['reference_revision'])
            asset = other_rev['body_assets'][request['reference_body']]['model.step']
            clearance = request.get('min_mm',0)
            if type(clearance) not in (float,int) or not math.isfinite(clearance) or clearance<0:
                raise IntegrityError('Enter a nonnegative clearance')
            check = dict(kind=kind,body=target,asset=asset,min_mm=clearance,reference_project=other['id'],reference_revision=other_rev['id'])
        else:
            raise IntegrityError('Choose wall, case_envelope, or tool_clearance')
        checks[name] = check
    save(store,design,design['serial'])
    return {'name':name,'serial':design['serial']}


def measure_checks(checks,view,bodies,reference):
    from manual_geometry import BRepAlgoAPI_Cut,BRepAlgoAPI_Common,volume
    from OCP.BRepExtrema import BRepExtrema_DistShapeShape
    results = {}
    for name,c in checks.items():
        try:
            if c['kind']=='wall':
                mm = abs(gap(*(locate(ref,view['faces']) for ref in c['faces'])))
                results[name] = dict(passed=abs(mm-c['target_mm'])<=.01,measured_mm=mm,target_mm=c['target_mm'])
                continue
            body = bodies[c['body']]
            fixture = reference(c['asset'])
            inside = c['kind']=='case_envelope'
            operation = (BRepAlgoAPI_Cut if inside else BRepAlgoAPI_Common)(body,fixture)
            if not operation.IsDone():raise ValueError('CAD comparison failed')
            violation = abs(volume(operation.Shape()))
            row = dict(passed=violation<=1e-5,violation_mm3=violation)
            if not inside:
                distance = BRepExtrema_DistShapeShape(body,fixture)
                if not distance.IsDone():raise ValueError('Clearance calculation failed')
                row.update(clearance_mm=distance.Value(),required_mm=c['min_mm'])
                row['passed'] &= row['clearance_mm']+.00001>=c['min_mm']
            results[name] = row
        except Exception as exc:
            results[name] = dict(passed=False,error=str(exc))
    return results


def changes(before,after):
    old={b['id']:b for b in before.get('bodies',[])}
    new={b['id']:b for b in after['bodies']}
    rows=[]
    focus=None
    for ident in sorted(set(old)|set(new)):
        a,b=old.get(ident,{}),new.get(ident,{})
        old_faces={f['id']:f for f in before.get('faces',[]) if f.get('body')==ident and f.get('descriptor',{}).get('bounds')}
        new_faces={f['id']:f for f in after['faces'] if f.get('body')==ident and f.get('descriptor',{}).get('bounds')}
        different=old_faces.keys() ^ new_faces.keys()
        if not different and a and b and a['bounds']==b['bounds'] and a['volume']==b['volume']:continue
        rows.append(dict(body=ident,before_bounds=a.get('bounds'),after_bounds=b.get('bounds'),
                         volume_change_mm3=b.get('volume',0)-a.get('volume',0),changed_faces=len(different)))
        for key in different:
            bounds=(new_faces.get(key) or old_faces[key])['descriptor']['bounds']
            focus=list(bounds) if focus is None else [min(x,y) if i<3 else max(x,y) for i,(x,y) in enumerate(zip(focus,bounds))]
    return dict(bodies=rows,focus_bounds=focus,physical_fit_verified=False)

def refresh_report(store, design, before, revision):
    """Keep native measurements only when they belong to this revision pair."""
    import json
    base = (before or {}).get('id')
    report = revision.get('edit_report') or {}
    if report.get('revision_id') == revision['id'] and report.get('base_id') == base:
        return
    try:
        report = None
        if before and not design.get('design_checks'):
            try:
                views = [json.loads(store.asset(r['assets']['view.json'])) for r in (before, revision)]
                if all(v.get('bodies') and all('volume' in b and 'bounds' in b for b in v['bodies']) for v in views):
                    delta = changes(*views)
                    changed = {row['body'] for row in delta['bodies']}
                    assets = [r.get('body_assets', {}) for r in (before, revision)]
                    updated = {k for k in set(assets[0]) | set(assets[1]) if assets[0].get(k) != assets[1].get(k)}
                    if changed and updated == changed:
                        report = dict(delta, checks={})
            except (KeyError, TypeError, ValueError):
                pass
        if report is None:
            report = report_solid_revision(store, design, before, revision)
    except Exception as exc:
        report = dict(bodies=[], checks={}, measurement_status=str(exc)[:500] or type(exc).__name__, physical_fit_verified=False)
    revision['edit_report'] = dict(report, revision_id=revision['id'], base_id=base)


def report_solid_revision(store, design, before, revision):
    """Legacy CAD builders can publish a single STEP without selectable body IDs."""
    import tempfile
    from pathlib import Path
    from manual_geometry import bounds,read_step,volume
    with tempfile.TemporaryDirectory(prefix='studio-review-') as tmp:
        def shape(asset):
            path=Path(tmp)/'reference.step'
            path.write_bytes(store.asset(asset))
            return read_step(path)
        assets=revision.get('assets',{})
        if not assets.get('model.step'):
            return dict(bodies=[],checks={},physical_fit_verified=False,measurement_status='No editable solid to measure')
        after=shape(assets['model.step'])
        original=(before or {}).get('assets',{}).get('model.step')
        old=shape(original) if original else None
        box=bounds(after)
        row=dict(body='model',before_bounds=bounds(old) if old is not None else None,after_bounds=box,
                 volume_change_mm3=volume(after)-(volume(old) if old is not None else 0))
        checks=design.get('design_checks',{})
        view={'faces':[]}
        if checks and assets.get('view.json'):
            import json
            view=json.loads(store.asset(assets['view.json']))
        solids={key:shape(files['model.step']) for key,files in revision.get('body_assets',{}).items()
                if any(check.get('body')==key for check in checks.values())}
        return dict(bodies=[row],focus_bounds=box,checks=measure_checks(checks,view,solids,shape),physical_fit_verified=False)
