import re,json
from families import FamilyStore,start,IntegrityError,Conflict,canonical

def dispatch(s,d):
    a=d['action'];pid=d.get('project')
    if a=='p4_create':
        ident=d.get('request_id','')
        if not re.fullmatch('[a-f0-9]{32}',ident):raise IntegrityError('A creation command identity is required')
        old=s.db.execute('SELECT * FROM p4_commands WHERE id=?',(ident,)).fetchone()
        if old:
            if old['request']!=canonical(d):raise Conflict('Creation command identity reused with different input')
            return json.loads(old['result'])
        with s.transaction():
            result={'project':s.create_family(d['name'],d.get('base'),d.get('dimensions'),d.get('family','Battery holders'),d.get('confirmed'))}
            s.db.execute('INSERT INTO p4_commands VALUES(?,?,?)',(ident,canonical(d),canonical(result)))
        return result
    if a=='p4_preview':
        v=s.version(d['version']);source=v['model']['components'][0]['asset']
        if v['model']['geometry_status']=='validated' and v['model']['operations'][0].get('handler')=='family-v1':
            from families import now
            s.db.execute('INSERT OR IGNORE INTO p4_previews VALUES(?,?,?)',(v['id'],canonical(v['model']),now()));return {'preview':v['id']}
        r=s.db.execute('SELECT source_format FROM library WHERE project_id=?',(v['project_id'],)).fetchone()
        if not r or r[0].lower().lstrip('.') not in ['step','stp']:raise IntegrityError('This source is reference-only; provide editable STEP or reconstruct from measured input')
        if s.db.execute('SELECT 1 FROM p4_previews WHERE version_id=?',(v['id'],)).fetchone():return {'preview':v['id']}
        j=s.queue(v['project_id'],{'purpose':'preview','recipe':{'mode':'template','source_hash':source,'backing_mm':0}},d.get('request_id'));start(s.root,j);return {'job':j}
    if a=='p4_variant':j=s.next_option(pid,d.get('backing_mm'),ident=d.get('request_id'));start(s.root,j);return {'job':j}
    if a=='p4_adapt_device':
        if d.get('confirmed') is not True:raise IntegrityError('Confirm the physical measurements before generation')
        j=s.adapt_device(pid,d['device'],d.get('request_id'));start(s.root,j);return {'job':j}
    if a=='p4_device_measurements':return s.device_measurements(pid)
    if a=='p4_coupon':
        s.guard(pid,s.project(pid)['head']);recipe=s.recipe(pid,0);recipe['rib_mm']=0
        if recipe.get('device'):recipe['device']['fit_coupon']=True
        from families import digest
        request={'purpose':'option','coupon':True,'recipe':recipe,'context':s.context(pid),'suggestion':digest(canonical({'coupon':recipe}).encode()),'parents':[]}
        j=s.queue(pid,request,d.get('request_id'));start(s.root,j);return {'job':j}
    if a=='p4_describe':
        text=d['text'].strip().lower();numbers=re.findall(r'(?<![\w.])(\d+(?:\.\d+)?)\s*mm\b',text)
        if len(numbers)!=1 or not any(w in text for w in ['backing','stand-off','standoff','back plate']):raise IntegrityError('Describe the backing addition in millimetres. Interface changes need a separately measured compatible base.')
        if any(w in text for w in ['hole','cleat','clasp','remove','inward','ignore']):raise IntegrityError('This request includes protected or unsupported changes')
        j=s.next_option(pid,float(numbers[0]),ident=d.get('request_id'));start(s.root,j);return {'job':j}
    if a=='p4_combine':j=s.combine(pid,d['top'],d['bottom'],d.get('request_id'));start(s.root,j);return {'job':j}
    if a=='p4_decide':return s.accept_option(d['option'],d['decision'],d.get('confirmed'),d.get('hardware_ack'),d.get('note',''))
    if a=='p4_discard':s.discard(d['option']);return {'ok':True}
    if a=='p4_intent':s.add_intent(pid,d.get('text',''),d.get('evidence'));return {'ok':True}
    if a=='p4_tolerance':s.tolerance(pid,d['value_mm'],d['note'],d.get('confirmed'));return {'ok':True}
    if a=='p4_review':return {'findings':s.analyze_library(d['library'])}
    if a=='p4_review_complete':s.review(d['library'],d['note'],d.get('confirmed'));return {'ok':True}
    if a=='p4_standard_candidate':
        v=s.version(d['version']);op=v['model']['operations'][0] if v['model']['operations'] else {}
        if op.get('handler')!='family-v1':raise IntegrityError('Use a validated family interface')
        return {'standard':s.standard_candidate(d['name'],'mating-interface',op['core_asset'],{'scope':'complete source interface, including holes and contact surfaces'},'Candidate from version '+v['id'])}
    if a=='p4_confirm_standard':s.confirm_standard(d['standard'],d['note'],d.get('confirmed'));return {'ok':True}
    if a=='p4_bind':return {'version':s.bind_interface(pid,d['standard'],d.get('confirmed'),d.get('override'),d.get('reason',''))}
    if a=='p4_cancel':s.db.execute("UPDATE p4_jobs SET status='cancelled' WHERE id=? AND status IN ('queued','running')",(d['job'],));return {'ok':True}
    raise IntegrityError('Unknown family action')

def read(s,path,q):
    if path=='/api/families':return s.state(q.get('id',[None])[0],q.get('q',[''])[0])
    if path=='/api/family_job':
        r=s.db.execute('SELECT * FROM p4_jobs WHERE id=?',(q['id'][0],)).fetchone()
        if not r:raise IntegrityError('Unknown family job')
        return dict(r)
    if path=='/api/family_impact':return s.migration_impact(q['id'][0])
    if path=='/api/family_view':
        if 'option' in q:model=s.get_proposal(q['option'][0])['model']
        elif 'base' in q:
            r=s.db.execute('SELECT model FROM p4_previews WHERE version_id=?',(q['base'][0],)).fetchone()
            if not r:raise IntegrityError('Preview is still processing')
            model=json.loads(r[0])
        else:model=s.version(s.project(q['project'][0])['head'])['model']
        op=model['operations'][0]
        return {'view':json.loads(s.asset(op['view_asset'])),'report':json.loads(s.asset(op['report_asset']))}
    raise IntegrityError('Unknown family endpoint')
