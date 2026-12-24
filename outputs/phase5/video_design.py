"""Saved video -> calibrated shape hypothesis -> editable CAD proposal.

Uses the existing bounded provider and ledger. Never promotes physical truth.
"""
import json,sys,re,threading,subprocess
from pathlib import Path
from release_store import ReleaseStore,ROOT,canonical,uid,now,digest,IntegrityError,Conflict,model_for
import provider,media,video_shape
from project_groups import group_jobs
from routing import choose

def evidence(s,cid):
    cap=s.db.execute('SELECT * FROM p3_captures WHERE id=?',(cid,)).fetchone()
    if not cap or s.db.execute('SELECT 1 FROM p3_detach WHERE capture_id=?',(cid,)).fetchone():raise IntegrityError('Choose an attached saved video')
    frames=[];transcript=None;analysis=None
    for row in s.db.execute('SELECT * FROM p3_evidence WHERE capture_id=? ORDER BY created DESC,rowid DESC',(cid,)):
        if row['kind']=='transcript' and transcript is None:transcript=json.loads(s.asset(row['asset']))
        if row['kind']=='analysis' and analysis is None:analysis=json.loads(s.asset(row['asset']))
    anchors=[]
    # Preserve exact spoken numbers and their uncertainty. They may scale a
    # PROPOSAL without silently marking the old project's observations confirmed.
    for group in s.measurements(cap['project_id'],cap['version_id']):
        candidates=[o for o in group['observations'] if o['capture_id']==cid and o['source'] in ['spoken','typed']]
        if not candidates:continue
        values={o['value_mm'] for o in candidates}
        selected=group.get('selected')
        if len(values)>1 and not selected:raise Conflict('Resolve conflicting manual readings for '+group['dimension']+' before using it as scale')
        o=selected if selected and selected in candidates else candidates[-1]
        anchors.append({k:o[k] for k in ['id','dimension','region','value_mm','seconds','source','confirmed','note']})
    if not anchors:raise IntegrityError('This recording needs at least one spoken or typed reference length. Existing readings are reused automatically.')
    return dict(cap),anchors,transcript or {},analysis or {}

def fingerprint(s,cid):
    cap,anchors,_,_=evidence(s,cid)
    return digest(canonical({'capture':cap['asset'],'anchors':anchors}).encode())

def queue(s,d):
    cid=d['capture'];cap,anchors,_,_=evidence(s,cid);ident=d.get('request_id','')
    if not re.fullmatch('[a-f0-9]{32}',ident):raise IntegrityError('A request identity is required')
    text=d.get('request','Infer the pictured battery and show an optional body-supporting cradle concept.')
    if not isinstance(text,str) or not text.strip() or len(text)>2000:raise IntegrityError('Use a short description of the desired part')
    request={'kind':'video_shape','capture':cid,'fingerprint':fingerprint(s,cid),'request':text,'name':d.get('name','').strip()[:100]}
    if d.get('base_job'):
        prior=view(s,d['base_job']);prior_recipe=prior['result']['recipe']
        parent=s.db.execute('SELECT request FROM p5_jobs WHERE id=?',(d['base_job'],)).fetchone();parent=json.loads(parent[0])
        if parent['capture']!=cid or parent['fingerprint']!=request['fingerprint']:raise Conflict('Revision source changed')
        if prior_recipe.get('holder_style'):request['holder_style']=prior_recipe['holder_style']
        request['parent_job']=d['base_job']
        if prior_recipe.get('housing_profile'):request['housing_profile']=prior_recipe['housing_profile']
    old=s.db.execute('SELECT * FROM p5_jobs WHERE id=?',(ident,)).fetchone()
    if old:
        if old['request']!=canonical(request):raise Conflict('Request ID belongs to different work')
        return {'job':ident}
    previous=s.db.execute("SELECT id FROM p5_jobs WHERE request=? AND status IN ('queued','running','ready') ORDER BY created DESC LIMIT 1",(canonical(request),)).fetchone()
    if previous:return {'job':previous[0],'cached':True}
    s.db.execute('INSERT INTO p5_jobs VALUES(?,?,?,?,?,?,?,?)',(ident,cap['project_id'],s.project(cap['project_id'])['head'],canonical(request),'queued',None,None,now()))
    threading.Thread(target=worker,args=(s.root,ident),daemon=True).start();return {'job':ident}

def worker(root,ident):
    s=None;out=ROOT/'work/video-shape-jobs'/ident
    try:
        s=ReleaseStore(root);row=s.db.execute('SELECT * FROM p5_jobs WHERE id=?',(ident,)).fetchone()
        if not row or s.db.execute("UPDATE p5_jobs SET status='running' WHERE id=? AND status='queued'",(ident,)).rowcount!=1:return
        req=json.loads(row['request']);cap,anchors,transcript,analysis=evidence(s,req['capture']);out.mkdir(parents=True,exist_ok=True)
        if fingerprint(s,req['capture'])!=req['fingerprint']:raise Conflict('Source measurements changed; start a new proposal')
        cached=s.db.execute('SELECT result FROM p5_commands WHERE id=?',(ident,)).fetchone()
        if cached:
            saved=json.loads(cached[0]);answer=saved['answer'];frame_records=saved['frames'];frames=frame_records;route=saved['route'];s.close();s=None
        else:
            source=out/'recording';source.write_bytes(s.asset(cap['asset']));s.close();s=None
            decoded=media.extract(source,out/'frames');frames=decoded['frames']
            # Sample the whole rotation, and include the best known contact view.
            strongest=next((m for m in analysis.get('measurements',[]) if m.get('certainty')=='visible'),None)
            if strongest and frames:
                t=strongest['frame_seconds'];path=out/'anchor.jpg';media.run(['-y','-ss',str(t),'-i',str(source),'-frames:v','1','-vf','scale=1024:1024:force_original_aspect_ratio=decrease','-q:v','4',str(path)])
                if len(frames)>=6:frames[-1]={'seconds':t,'path':path}
                else:frames.append({'seconds':t,'path':path})
            if len(frames)<2:raise IntegrityError('A second view of the object is needed to infer depth; the saved recording remains intact')
            route=choose('design',provider.available());answer,receipt=provider.response(ident+'-visual-shape',route['model'],canonical(video_shape.prompt(anchors,frames,transcript,req['request'])),video_shape.SCHEMA,[f['path'].read_bytes() for f in frames],max_output_tokens=4096)
            # Store the completed paid step before CAD validation. Never replay a
            # dispatched paid step automatically after a crash or geometry failure.
            s=ReleaseStore(root);frame_records=[{'seconds':f['seconds'],'asset':s.put(f['path'].read_bytes())} for f in frames]
            s.db.execute('INSERT INTO p5_commands VALUES(?,?,?)',(ident,canonical({'action':'video_analysis','capture':req['capture']}),canonical({'answer':answer,'receipt_asset':s.put(canonical(receipt).encode()),'frames':frame_records,'route':route})));s.close();s=None
        recipe=saved['contour_recipe'] if cached and saved.get('contour_recipe') else video_shape.recipe(answer,anchors,frames)
        if req.get('housing_profile'):recipe['housing_profile']=req['housing_profile']
        if req.get('holder_style'):
            recipe['holder_style']=req['holder_style']
            recipe['summary']=('Rounded, tapered BAUER 2501C-B exterior with shaped deck and estimated release button. ' if recipe.get('housing_profile') else '')+'DeWalt-style mounting plate and side guides around the inferred Bauer upper interface, with a central opening and open-ended latch access. Rail retention and latch engagement remain unverified.'
            recipe['unknowns']=[x for x in recipe['unknowns'] if not x.startswith('Mounting holes')]
            recipe['unknowns'].append('Bauer retention lip profile and latch movement are not established by the DeWalt style reference.')
        (out/'recipe.json').write_text(canonical(recipe),encoding='utf8')
        with (out/'geometry.log').open('w') as log:r=subprocess.run([sys.executable,str(Path(__file__).with_name('video_geometry.py')),str(out/'recipe.json'),str(out)],stdout=log,stderr=log,timeout=600,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
        if r.returncode:raise IntegrityError(json.loads((out/'failure.json').read_text())['error'] if (out/'failure.json').exists() else 'Editable shape validation failed; saved work is unchanged')
        s=ReleaseStore(root)
        with s.transaction():
            if s.db.execute('SELECT status FROM p5_jobs WHERE id=?',(ident,)).fetchone()[0]!='running':return
            if fingerprint(s,req['capture'])!=req['fingerprint']:raise Conflict('Source measurements changed during analysis; the result cannot be committed')
            report=json.loads((out/'report.json').read_text());assets={name:s.put((out/name).read_bytes()) for name in ['model.step','model.stl','cradle.step','cradle.stl','recipe.json','view.json','report.json']}
            for key,prefix in [('source','model'),('cradle','cradle')]:
                for ext in ['step','stl']:
                    if assets[prefix+'.'+ext]!=report[key][ext+'_hash']:raise IntegrityError('CAD output identity mismatch')
            pid=s.create_project(req['name'] or answer['subject']+' - video proposal');head=s.checkpoint(pid,None,model_for(cap['asset']),'Linked existing video as source; original project preserved')
            s.db.execute('INSERT INTO p2_projects(project_id,adopted) VALUES(?,1)',(pid,));s.db.execute('INSERT INTO p5_projects VALUES(?,?,?)',(pid,None,now()))
            primary='cradle' if recipe.get('holder_style') else 'model'
            model=model_for(assets[primary+'.step']);model.update(geometry_status='validated',last_valid_stl=assets[primary+'.stl']);model['operations']=[{'handler':'video-v1','assets':assets,'view_asset':assets['view.json'],'report_asset':assets['report.json'],'source_capture':req['capture'],'source_fingerprint':req['fingerprint'],'recipe':recipe,'job':ident}]
            s.db.execute('INSERT INTO geometry_certificates VALUES(?,?)',(digest(canonical(model).encode()),canonical({'worker':'video-shape-v1','assets':list(assets.values())+[cap['asset']]+([recipe['holder_style']['source_hash']] if recipe.get('holder_style') else [])+[f['asset'] for f in frame_records]+[ref['image_asset'] for ref in recipe.get('reference_images',[])]})))
            proposal=s.proposal(pid,s.project(pid)['head'],'video_shape',model,'Inferred battery geometry calibrated from video; dimensions and hidden interfaces require review')
            s.db.execute('INSERT INTO p5_options VALUES(?,?,?)',(proposal,s.context(pid),canonical(req)))
            result={'project':pid,'proposal':proposal,'recipe':recipe,'frames':frame_records,'route':route,'report_asset':assets['report.json']};s.db.execute("UPDATE p5_jobs SET status='ready',result=? WHERE id=?",(canonical(result),ident))
    except Exception as e:
        if s is None:s=ReleaseStore(root)
        s.db.execute("UPDATE p5_jobs SET status='failed',error=? WHERE id=? AND status!='cancelled'",(str(e)[:1000],ident))
    finally:
        if s:s.close()

def state(s):
    captures=[]
    for row in s.db.execute('SELECT c.id,c.project_id,p.name,u.name AS recording FROM p3_captures c JOIN projects p ON p.id=c.project_id JOIN p3_uploads u ON u.id=c.id LEFT JOIN p3_detach d ON d.capture_id=c.id WHERE d.capture_id IS NULL ORDER BY c.created DESC'):
        r=dict(row)
        try:_,r['anchors'],_,_=evidence(s,r['id']);captures.append(r)
        except IntegrityError:pass
    jobs=[dict(r) for r in s.db.execute("SELECT * FROM p5_jobs WHERE json_extract(request,'$.kind')='video_shape' ORDER BY created DESC")]
    return {'captures':captures,'jobs':jobs,'groups':[{'root':root,'jobs':[j['id'] for j in attempts]} for root,attempts in group_jobs(jobs).items()]}

def decide(s,d):
    p=s.get_proposal(d['proposal']);op=p['model']['operations'][0]
    if op.get('handler')!='video-v1':raise IntegrityError('Not a video-derived proposal')
    if d['decision']=='approve':
        if d.get('reviewed') is not True:raise IntegrityError('Review the measured anchor, inferred dimensions and unresolved interfaces first')
        if fingerprint(s,op['source_capture'])!=op['source_fingerprint']:raise Conflict('Source readings changed; review a new proposal')
    s._video_review=d.get('reviewed') is True
    try:return s.decide(p['id'],d['decision'],d.get('confirmed'))
    finally:del s._video_review

def view(s,jid):
    row=s.db.execute("SELECT result FROM p5_jobs WHERE id=? AND status='ready' AND json_extract(request,'$.kind')='video_shape'",(jid,)).fetchone()
    if not row:raise IntegrityError('Video shape is not ready')
    result=json.loads(row[0]);p=s.get_proposal(result['proposal']);op=p['model']['operations'][0]
    decision=s.db.execute('SELECT * FROM p2_decisions WHERE proposal_id=?',(p['id'],)).fetchone()
    return {'view':json.loads(s.asset(op['view_asset'])),'report':json.loads(s.asset(op['report_asset'])),'result':result,'decision':dict(decision) if decision else None}

def resume(s,d):
    row=s.db.execute('SELECT * FROM p5_jobs WHERE id=?',(d['job'],)).fetchone()
    if not row or row['status']!='failed' or json.loads(row['request']).get('kind')!='video_shape':raise IntegrityError('Only failed video geometry can be resumed')
    if not s.db.execute('SELECT 1 FROM p5_commands WHERE id=?',(d['job'],)).fetchone():raise IntegrityError('No completed analysis is saved; automatic paid retries are disabled')
    s.db.execute("UPDATE p5_jobs SET status='queued',error=NULL WHERE id=?",(d['job'],))
    threading.Thread(target=worker,args=(s.root,d['job']),daemon=True).start()
    return {'job':d['job'],'cached_analysis':True}

def style(s,d):
    source=d['job'];data=view(s,source);row=s.db.execute('SELECT request FROM p5_jobs WHERE id=?',(source,)).fetchone();req=json.loads(row[0])
    if fingerprint(s,req['capture'])!=req['fingerprint']:raise Conflict('Source readings changed; regenerate the battery first')
    ref=s.db.execute("SELECT id,source_name,source_hash FROM library WHERE id='e7a29606ea95454a90a5081343861bfc'").fetchone()
    if not ref:raise IntegrityError('DeWalt Battery Hanger reference is not in this library')
    s.asset(ref['source_hash'])
    ident=d['request_id']
    if not re.fullmatch('[a-f0-9]{32}',ident):raise IntegrityError('Request identity required')
    req.update(holder_style=dict(ref),parent_job=source,name='Bauer holder - DeWalt style')
    old=s.db.execute('SELECT request FROM p5_jobs WHERE id=?',(ident,)).fetchone()
    if old:
        if old[0]!=canonical(req):raise Conflict('Request identity reused')
        return {'job':ident}
    previous=s.db.execute("SELECT id FROM p5_jobs WHERE request=? AND status IN ('queued','running','ready') ORDER BY created DESC LIMIT 1",(canonical(req),)).fetchone()
    if previous:return {'job':previous[0],'cached':True}
    cached=s.db.execute('SELECT result FROM p5_commands WHERE id=?',(source,)).fetchone()
    if not cached:raise IntegrityError('Saved video analysis is unavailable')
    with s.transaction():
        s.db.execute('INSERT INTO p5_jobs VALUES(?,?,?,?,?,?,?,?)',(ident,data['result']['project'],s.project(data['result']['project'])['head'],canonical(req),'queued',None,None,now()))
        s.db.execute('INSERT INTO p5_commands VALUES(?,?,?)',(ident,canonical({'action':'video_style','parent':source,'reference':dict(ref)}),cached[0]))
    threading.Thread(target=worker,args=(s.root,ident),daemon=True).start()
    return {'job':ident,'cached_analysis':True}
