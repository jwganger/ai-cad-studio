import json,re
from pathlib import Path
from release_store import IntegrityError,Conflict,canonical,uid,now,start

def exported(s,d):
    pid=d['project'];vid=d['version'];purpose=d.get('purpose','test');stage=d.get('stage');ident=d.get('request_id','')
    if d.get('confirmed') is not True or not re.fullmatch('[a-f0-9]{32}',ident):raise IntegrityError('Explicit section and filename approval is required')
    old=s.db.execute('SELECT * FROM p5_commands WHERE id=?',(ident,)).fetchone()
    if old:
        if old['request']!=canonical(d):raise Conflict('Export identity reused')
        return json.loads(old['result'])
    state=s.project_state(pid)
    if state['head']!=vid or not state['adopted']:raise Conflict('Export the current approved version')
    model=state['version']['model']
    if stage:
        r=s.db.execute('SELECT model FROM p2_stages WHERE id=? AND project_id=? AND base_version=?',(stage,pid,vid)).fetchone()
        if not r:raise IntegrityError('Approve the current minimum interface first')
        model=json.loads(r[0])
    elif state['stage']!='full_design':raise IntegrityError('Test the minimum interface and explicitly advance before exporting the full design')
    if purpose=='production':
        if stage or not state['release_ready'] or not s.interface_passed(pid,vid) or not s.db.execute('SELECT 1 FROM p2_promotions WHERE project_id=? AND version_id=?',(pid,vid)).fetchone():raise IntegrityError('Production requires all physical tests and final owner approval for this exact version')
    elif purpose!='test':raise IntegrityError('Unknown export purpose')
    s.validate_model(pid,model);op=model['operations'][0]
    if op.get('handler')!='release-v1':raise IntegrityError('Use the original workflow for this model')
    report=json.loads(s.asset(op['report_asset']));parts=report['parts'];names=d.get('filenames',[])
    if not parts or not all(p['fits_printer'] and p['mesh']['passed'] for p in parts):raise IntegrityError('Generate validated printable sections before export')
    if len(names)!=len(parts) or len(set(n.casefold() for n in names))!=len(names):raise IntegrityError('Choose a distinct filename for every section and alignment part')
    for name in names:
        if not isinstance(name,str) or not name.lower().endswith('.stl') or Path(name).name!=name or re.search(r'[<>:"/\\|?*\x00-\x1f]',name) or len(name)>160:raise IntegrityError('Choose plain STL filenames')
    result={'files':[]}
    with s.transaction():
        for p,name in zip(parts,names):
            h=op['assets'][p['stl']];s.asset(h)
            prior=s.db.execute('SELECT asset_hash FROM p2_exports WHERE project_id=? AND lower(filename)=lower(?)',(pid,name)).fetchall()
            if any(x[0]!=h for x in prior):raise Conflict('That filename belongs to different geometry; choose a new name')
            key=uid();s.db.execute('INSERT INTO p2_exports VALUES(?,?,?,?,?,?,?,?)',(key,pid,vid,stage,h,name,purpose,now()));result['files'].append({'filename':name,'download':'/download/'+key,'sha256':h,'quantity':p['quantity']})
        s.event(pid,'sections_exported',vid,{'note':'Owner approved exact printable sections and filenames','files':result['files'],'purpose':purpose});s.db.execute('INSERT INTO p5_commands VALUES(?,?,?)',(ident,canonical(d),canonical(result)))
    return result

def dispatch(s,d):
    a=d['action'];pid=d.get('project')
    if a=='p5_generate':
        j=s.queue_release(d['request'],pid,d.get('request_id'));start(s.root,j);return {'job':j}
    if a=='p5_confirm_master':s.confirm_master(d['master'],d.get('evidence',''),d.get('confirmed'));return {'ok':True}
    if a=='p5_create':
        ident=d.get('request_id','')
        if not re.fullmatch('[a-f0-9]{32}',ident):raise IntegrityError('Creation identity required')
        old=s.db.execute('SELECT * FROM p5_commands WHERE id=?',(ident,)).fetchone()
        if old:
            if old['request']!=canonical(d):raise Conflict('Creation identity reused')
            return json.loads(old['result'])
        with s.transaction():
            result={'project':s.create_insert(d['name'],d['container'],d.get('confirmed'))};s.db.execute('INSERT INTO p5_commands VALUES(?,?,?)',(ident,canonical(d),canonical(result)));return result
    if a=='p5_export':return exported(s,d)
    if a=='p5_cancel':s.db.execute("UPDATE p5_jobs SET status='cancelled' WHERE id=? AND status IN ('queued','running')",(d['job'],));return {'ok':True}
    if a.startswith('p5_maintenance'):
        from maintenance import dispatch as maintain
        return maintain(s,d)
    raise IntegrityError('Unknown release action')

def read(s,path,q):
    if path=='/api/release_job':
        r=s.db.execute('SELECT * FROM p5_jobs WHERE id=?',(q['id'][0],)).fetchone()
        if not r:raise IntegrityError('Unknown release job')
        return dict(r)
    if path=='/api/release_view':
        if q.get('master'):model=s.master(q['master'][0])['model']
        elif q.get('option'):model=s.get_proposal(q['option'][0])['model']
        elif q.get('stage'):
            row=s.db.execute('SELECT model FROM p2_stages WHERE id=?',(q['stage'][0],)).fetchone()
            if not row:raise IntegrityError('Unknown approved interface')
            model=json.loads(row[0])
        else:model=s.version(s.project(q['project'][0])['head'])['model']
        if not model['operations']:raise IntegrityError('Generate a preview first')
        op=model['operations'][0];return {'view':json.loads(s.asset(op['view_asset'])),'report':json.loads(s.asset(op['report_asset']))}
    if path=='/api/release':
        pid=q.get('id',[None])[0]
        result={'masters':[s.master(r[0]) for r in s.db.execute('SELECT id FROM p5_masters ORDER BY created DESC')],'projects':[dict(r) for r in s.db.execute('SELECT p.id,p.name,p.head,r.container_id FROM projects p JOIN p5_projects r ON r.project_id=p.id')],'sources':[dict(r) for r in s.db.execute('SELECT p.id,p.name FROM projects p JOIN p2_projects x ON x.project_id=p.id')],'library':s.bases(),'jobs':[dict(r) for r in s.db.execute('SELECT * FROM p5_jobs ORDER BY created DESC LIMIT 40')],'backups':[dict(r) for r in s.db.execute('SELECT * FROM backup_runs ORDER BY started DESC LIMIT 20')]}
        if pid:
            video=s.db.execute("SELECT id FROM p5_jobs WHERE json_extract(result,'$.project')=? AND json_extract(request,'$.kind')='video_shape' AND status='ready' ORDER BY created DESC LIMIT 1",(pid,)).fetchone();result['video_job']=video[0] if video else None
            result['events']=[dict(r) for r in s.db.execute('SELECT id,kind FROM events WHERE project_id=? ORDER BY created DESC',(pid,))];result['versions']=[dict(r) for r in s.db.execute('SELECT id,created,note FROM versions WHERE project_id=? ORDER BY created DESC',(pid,))];result['project']=s.project_state(pid);result['options']=[dict(r) for r in s.db.execute('SELECT p.*,d.decision FROM p2_proposals p JOIN p5_options o ON o.id=p.id LEFT JOIN p2_decisions d ON d.proposal_id=p.id WHERE p.project_id=? ORDER BY p.created DESC',(pid,))]
            row=s.db.execute('SELECT container_id FROM p5_projects WHERE project_id=?',(pid,)).fetchone();result['container']=row[0] if row else None
        return result
    raise IntegrityError('Unknown release endpoint')
