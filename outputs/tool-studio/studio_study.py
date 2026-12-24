"""Local operator studies. Read-only Studio snapshot, isolated output files."""
import hashlib,json,os,sys,tempfile,uuid
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'work/studio-geometry-deps'))
DATA=Path(os.getenv('DESIGN_DATA',ROOT/'work/phase1-live'))
digest=lambda b:hashlib.sha256(b).hexdigest()


def evidence(store,project,request):
    import tool_store
    projects={x['id']:x['name'] for x in tool_store.all_tools(store)}
    notes=[]
    for pid,raw in store.db.execute("SELECT project_id,payload FROM events WHERE kind='printed_fit_observation' ORDER BY rowid"):
        if pid not in projects:continue
        row=json.loads(raw)
        if pid==project or (request.get('search') and request['search'].casefold() in (projects[pid]+raw).casefold()):
            notes.append(dict(row,project=pid,project_name=projects[pid]))
    return dict(physical_tests=notes,**trace(store.root,project,tool_store.read(store,project)['revisions'],notes,request.get('jobs',[])))


def trace(root,project,revisions,notes,external):
    jobs=[]
    legacy=[]
    saved={r['id']:r['assets'].get('model.stl') for r in revisions}
    for file in (root/'studio-slices').glob('*/meta.json'):
        meta=json.loads(file.read_bytes())
        rev=meta.get('revision')
        if rev not in saved or meta.get('project') not in (project,None):continue
        path=file.with_name('plate.gcode.3mf')
        if not path.is_file():continue
        sha=digest(path.read_bytes())
        if not meta.get('project'):
            legacy.append(dict(revision=rev,sha256=sha,reason='Missing project and source asset provenance'))
            continue
        if not saved[rev] or meta.get('source_asset')!=saved[rev] or sha!=meta.get('sha256'):continue
        ident=str(uuid.uuid5(uuid.NAMESPACE_URL,rev+sha))
        receipt=file.with_name('print-command.json')
        events=external+([json.loads(receipt.read_bytes())] if receipt.exists() else [])
        matches=[j for j in events if j.get('sha256')==sha and j.get('id')==ident and j.get('revision',rev)==rev]
        jobs.append(dict(revision=rev,sha256=sha,print_command_id=ident,matches=matches,
                         observations=[r['request_id'] for r in notes if r['project']==project and r['revision']==rev and sha in r.get('print_job','')]))
    return dict(verified_slice_files=jobs,unverified_legacy=legacy,warning='Derived job IDs and handoffs do not establish completion or physical fit.')


def revision(store,pid,rid):
    import tool_store
    d=tool_store.read(store,pid)
    pending=(d.get('proposal') or {}).get('revision')
    rev=next((r for r in d['revisions']+([pending] if pending else []) if r['id']==rid),None)
    if not rev:raise ValueError('Unknown revision for '+pid)
    return rev,rev is pending,d['serial']


def catalog(query):
    """Find current saved bodies without loading STEP or including pending previews."""
    import tool_api,tool_store
    from contextlib import closing
    rows=[]
    with closing(tool_api.Reader(DATA)) as store:
        for item in tool_store.all_tools(store):
            if not item['revision']:continue
            design=tool_store.read(store,item['id'])
            r=next(x for x in design['revisions'] if x['id']==item['revision'])
            files=r.get('body_assets') or {'assembly':r['assets']}
            view=r['assets'].get('view.json')
            bodies={}
            if view and r.get('body_assets'):
                bodies={b['id']:b for b in json.loads(store.asset(view)).get('bodies',[])}
            for key,f in files.items():
                b=bodies.get(key,{})
                name=b.get('name',key)
                if 'model.step' not in f or not all(word in (item['name']+' '+name).casefold() for word in query.casefold().split()):continue
                rows.append(dict(name=name,project_name=item['name'],bounds=b.get('bounds',r.get('bounds') if key=='assembly' else None),
                            reference=dict(project=item['id'],revision=r['id'],body=key),sha256=f['model.step']))
    return rows


def run(pid,q,out):
    import tool_api,tool_store,studio_checks
    from contextlib import closing
    from manual_geometry import read_step
    import cadquery as cq
    with closing(tool_api.Reader(DATA)) as store:
        rev,preview,serial=revision(store,pid,q['revision'])
        design=tool_store.read(store,pid)
        d_current=design['current']
        pending=bool(design.get('proposal'))
        result=dict(project=pid,revision=rev['id'],preview=preview,serial=serial,
                    references=studio_checks.references(store,dict(action='list',project=pid)),
                    **evidence(store,pid,q))
        view_asset=rev['assets'].get('view.json')
        names={b['id']:b['name'] for b in json.loads(store.asset(view_asset)).get('bodies',[]) if 'name' in b} if view_asset else {}
        sources={key:dict(project=pid,revision=rev['id'],body=key,name=names.get(key,key))
                 for key in (rev.get('body_assets') or {'assembly':rev['assets']})}
        for key,src in q.get('references',{}).items():
            if key in sources:raise ValueError('Duplicate reference name')
            sources[key]=src
        assets={}
        for key,src in sources.items():
            if 'step_file' in src:
                path=Path(src['step_file'])
                if path.suffix.lower() not in ('.step','.stp') or not src.get('source'):raise ValueError('Provide STEP and provenance')
                data=path.read_bytes()
                if digest(data)!=src['sha256']:raise ValueError('External STEP digest mismatch')
                assets[key]=data
                continue
            r,pr,_=revision(store,src['project'],src['revision'])
            files=r.get('body_assets') or {'assembly':r['assets']}
            sha=files[src['body']]['model.step']
            data=store.asset(sha)
            if digest(data)!=sha:raise ValueError('STEP digest mismatch')
            assets[key]=data
            src.update(sha256=sha,preview=pr)
        if 'compare_revision' in q:
            other,_,_=revision(store,pid,q['compare_revision'])
            expected=other.get('body_assets',{})
            aliases=q.get('aliases',{})
            mapping={aliases.get(k,k):v for k,v in sources.items()}
            if len(mapping)!=len(sources) or set(expected)!=set(mapping) or any(
                v.get('rotation') or v.get('offset') or v['sha256']!=expected[k]['model.step'] for k,v in mapping.items()):
                raise ValueError('Assembly references differ from pinned Studio body assets')
            result['matched_assembly']=dict(revision=other['id'],body_count=len(mapping))
    parts={}
    with tempfile.TemporaryDirectory() as folder:
        path=Path(folder)/'part.step'
        for key,data in assets.items():
            path.write_bytes(data)
            obj=cq.Shape.cast(read_step(path))
            if not obj.isValid() or not obj.Solids():raise ValueError('Invalid solid '+key)
            src=sources[key]
            if src.get('rotation'):obj=obj.rotate(*src['rotation'])
            if src.get('offset'):obj=obj.translate(src['offset'])
            b=obj.BoundingBox()
            src.update(bounds=[b.xmin,b.ymin,b.zmin,b.xmax,b.ymax,b.zmax],volume=obj.Volume(),solids=len(obj.Solids()))
            parts[key]=obj
    for key,spec in q.get('proxies',{}).items():
        if key in sources or not spec.get('source'):raise ValueError('Supply unique proxy and provenance')
        kind=spec['shape']
        dims=spec['mm']
        if not all(0<v<=5000 for v in dims):raise ValueError('Invalid proxy dimensions')
        if kind=='box' and len(dims)==3:obj=cq.Solid.makeBox(*dims)
        elif kind=='cylinder' and len(dims)==2:obj=cq.Solid.makeCylinder(dims[0]/2,dims[1])
        else:raise ValueError('Use box [x,y,z] or cylinder [diameter,height]')
        if spec.get('rotation'):obj=obj.rotate(*spec['rotation'])
        parts[key]=obj.translate(spec.get('offset',[0,0,0]))
        sources[key]=dict(spec,proxy=True)
    result['bodies']=sources
    result['checks']=[]
    values={}
    def resolve(x):
        if isinstance(x,str) and x.startswith('$'):return values[x[1:]]
        if isinstance(x,dict):return {k:resolve(v) for k,v in x.items()}
        if isinstance(x,list):return [resolve(v) for v in x]
        return x
    for i,raw in enumerate(q.get('checks',[])):
        task=resolve(raw)
        kind=task['type']
        if kind=='motion':
            from study_motion import motion
            value=motion(parts,task)
        else:
            from study_design import evaluate
            value=evaluate(parts,task,out,i)
        if kind=='constraints':values.update(value['dimensions'])
        if 'as' in task:
            key=task['as']
            if key in parts:raise ValueError('Duplicate generated body')
            choice=task.get('index',0)
            candidate=value
            for field in ('choices','alternatives','candidates','coupons'):
                if field in value:candidate=value[field][choice]
            if 'step' not in candidate:raise ValueError('No valid STEP candidate at requested index')
            path=Path(candidate['step'])
            parts[key]=cq.importers.importStep(str(path)).val()
            sources[key]=dict(generated_by=i,index=choice,sha256=digest(path.read_bytes()))
        if kind=='variants':
            for row in value['choices']:
                if 'preview' in row:
                    if preview or task['body'] not in (rev.get('body_assets') or {}) or rev['id']!=d_current or pending:
                        del row['preview']
                    else:row['preview'].update(serial=serial,revision=rev['id'])
        result['checks'].append(dict(type=kind,**value))
    return result


if __name__=='__main__':
    if sys.argv[1]=='--catalog':
        print(json.dumps(catalog(sys.argv[2])))
        sys.exit()
    q=json.load(sys.stdin,parse_constant=lambda v:sys.exit('Invalid number'))
    out=ROOT/'work/studio-studies'/uuid.uuid4().hex
    out.mkdir(parents=True)
    (out/'request.json').write_text(json.dumps(q,indent=2))
    result=run(sys.argv[1],q,out)
    result['report']=str(out/'report.json')
    report=json.dumps(result,indent=2,allow_nan=False)
    (out/'report.json').write_text(report)
    print(report)

