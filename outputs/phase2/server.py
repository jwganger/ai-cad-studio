import sys,json,threading,subprocess,secrets,time,mimetypes,os,re
from pathlib import Path
from http.server import ThreadingHTTPServer,BaseHTTPRequestHandler
from urllib.parse import urlparse,parse_qs,unquote
from records import DesignStore,ROOT,IntegrityError,Conflict,canonical,digest,uid,now

OUT=Path(__file__).resolve().parent;DATA=Path(os.environ.get('DESIGN_DATA',ROOT/'work/phase1-live'));JOBS=Path(os.environ.get('DESIGN_JOBS',ROOT/'work/phase2-jobs'));EXPORTS=Path(os.environ.get('DESIGN_EXPORTS',OUT/'exports'))
BASELINE=ROOT/'work/phase2-trials/baseline-v2';TOKEN=secrets.token_urlsafe(32);PORT=int(os.environ.get('DESIGN_PORT','8767'))
worker_lock=threading.Lock();processes={}
def store():
    # Legacy entry points must retain later measurement/approval guards.
    phase3=ROOT/'outputs/phase3'
    if (phase3/'phase3_store.py').exists():
        if str(phase3) not in sys.path:sys.path.insert(0,str(phase3))
        from phase3_store import CaptureStore
        return CaptureStore(DATA)
    return DesignStore(DATA)
def model_data(s,model):
    op=model['operations'][0]
    return {'view':json.loads(s.asset(op['view_asset'])),'report':json.loads(s.asset(op['report_asset']))}
def job_worker(jid,pid,request):
    directory=JOBS/jid;directory.mkdir(parents=True,exist_ok=True);request_file=directory/'request.json';request_file.write_text(canonical(request))
    with worker_lock:
        s=store()
        try:
            r=s.db.execute('SELECT status FROM p2_jobs WHERE id=?',(jid,)).fetchone()
            if not r or r[0]=='cancelled':return
            s.db.execute("UPDATE p2_jobs SET status='running' WHERE id=?",(jid,))
        finally:s.close()
        try:
            with (directory/'worker.log').open('w') as log:
                p=subprocess.Popen([sys.executable,str(OUT/'geometry_worker.py'),str(request_file),str(directory)],stdout=log,stderr=log,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0));processes[jid]=p
                try:code=p.wait(timeout=300)
                except subprocess.TimeoutExpired:p.kill();p.wait();raise IntegrityError('Geometry exceeded its time limit. Accepted work is unchanged; retry explicitly.')
                finally:processes.pop(jid,None)
            s=store()
            try:
                if s.db.execute('SELECT status FROM p2_jobs WHERE id=?',(jid,)).fetchone()[0]=='cancelled':return
                if code:
                    failure=directory/'failure.json';raise IntegrityError(json.loads(failure.read_text())['error'] if failure.exists() else 'Geometry worker stopped; accepted work is unchanged')
                with s.transaction():model=s.ingest(directory)
                summary=('Minimum interface coupon: one original upper contact section. Not a latch or strength test.' if request['kind']=='fit_coupon' else f"Thicken both entire upper retaining sections {request['delta_mm']:g} mm outward; preserve original material and protected interfaces.")
                prop=s.proposal(pid,request['base_version'],request['kind'],model,summary)
                s.db.execute("UPDATE p2_jobs SET status='ready',result=? WHERE id=?",(prop,jid))
            finally:s.close()
        except Exception as exc:
            s=store()
            try:s.db.execute("UPDATE p2_jobs SET status='failed',error=? WHERE id=? AND status!='cancelled'",(str(exc),jid))
            finally:s.close()
def queue_job(s,pid,request):
    jid=uid();directory=JOBS/jid;directory.mkdir(parents=True,exist_ok=True)
    op=s.version(request['base_version'])['model']['operations'][0]
    for key,name in [('source_original','source.step'),('working_base','working-base.step')]:
        (directory/name).write_bytes(s.asset(op[key]))
    request={**request,'source_path':str(directory/'source.step'),'working_base_path':str(directory/'working-base.step'),'working_base_hash':op['working_base']}
    if request['kind']=='fit_coupon':
        model=s.version(request['base_version'])['model'];h=model['components'][0]['asset'];(directory/'accepted.step').write_bytes(s.asset(h))
        request.update(accepted_path=str(directory/'accepted.step'),accepted_hash=h)
    s.db.execute('INSERT INTO p2_jobs VALUES(?,?,?,?,?,?,?)',(jid,pid,canonical(request),'queued',None,None,now()))
    # Start only after caller releases the store lease; thread waits on it safely.
    threading.Thread(target=job_worker,args=(jid,pid,request),daemon=True).start();return {'job':jid}
def export_stl(s,data):
    pid=data['project'];vid=data['version'];purpose=data.get('purpose','test');stage=data.get('stage');ident=data.get('request_id')
    if data.get('confirmed') is not True or not ident or not re.fullmatch('[a-f0-9]{32}',ident):raise IntegrityError('Explicit export approval and request identity are required')
    if purpose not in ('test','production'):raise IntegrityError('Unknown export purpose')
    version=s.version(vid)
    if version['project_id']!=pid:raise IntegrityError('Wrong project version')
    state=s.project_state(pid)
    if not state['adopted']:raise IntegrityError('Accept the disclosed source before test export')
    model=version['model']
    if purpose=='test' and not stage and (state['stage']!='full_design' or vid!=state['head']):raise IntegrityError('Approve and test the minimum interface, then advance before full-model test export')
    if stage:
        row=s.db.execute('SELECT * FROM p2_stages WHERE id=? AND project_id=? AND base_version=?',(stage,pid,vid)).fetchone()
        if not row:raise IntegrityError('Approved fit coupon for this version required')
        model=json.loads(row['model'])
    if purpose=='production':
        if stage or not s.db.execute('SELECT 1 FROM p2_promotions WHERE project_id=? AND version_id=?',(pid,vid)).fetchone():raise IntegrityError('Production export requires tested, owner-promoted exact version')
        if not s.interface_passed(pid,vid):raise IntegrityError('The latest interface result blocks production for this version')
        for name in ['fit','latch','strength','visual','actual_device_access']:
            latest=s.db.execute('SELECT outcome FROM p2_feedback WHERE project_id=? AND version_id=? AND test_name=? ORDER BY created DESC,rowid DESC LIMIT 1',(pid,vid,name)).fetchone()
            if not latest or latest[0]!='pass':raise IntegrityError('Later feedback blocks production for this version')
    s.validate_model(pid,model);payload=s.asset(model['last_valid_stl'])
    filename=data.get('filename',s.project(pid)['name']+'.stl').strip()
    if not filename.lower().endswith('.stl') or Path(filename).name!=filename or re.search(r'[<>:"/\\|?*\x00-\x1f]',filename) or len(filename)>160:raise IntegrityError('Choose a plain STL filename without folder characters')
    old=s.db.execute('SELECT * FROM p2_exports WHERE id=?',(ident,)).fetchone()
    if old:
        if (old['project_id'],old['version_id'],old['stage_id'],old['asset_hash'],old['filename'],old['purpose'])!=(pid,vid,stage,model['last_valid_stl'],filename,purpose):raise Conflict('Export request ID was already used for different work')
        return dict(old)
    folder=EXPORTS/pid;folder.mkdir(parents=True,exist_ok=True);target=folder/filename
    try:
        with target.open('xb') as f:f.write(payload);f.flush();os.fsync(f.fileno())
    except FileExistsError:
        if digest(target.read_bytes())!=digest(payload):raise Conflict('That export name already contains a different STL. Choose a new name explicitly.')
    if digest(target.read_bytes())!=model['last_valid_stl']:raise IntegrityError('Export verification failed')
    with s.transaction():
        s.db.execute('INSERT INTO p2_exports VALUES(?,?,?,?,?,?,?,?)',(ident,pid,vid,stage,model['last_valid_stl'],filename,purpose,now()))
        s.event(pid,'stl_exported',vid,{'note':'Owner approved '+purpose+' STL export','filename':filename,'sha256':model['last_valid_stl'],'units':'mm','export':ident})
    return {'id':ident,'filename':filename,'hash':model['last_valid_stl'],'download':'/download/'+ident}

def dispatch(s,d):
    action=d['action'];pid=d.get('project')
    if action=='create':return {'project':s.bootstrap(d['name'],BASELINE)}
    if action=='adopt':s.adopt(pid,d.get('confirmed'));return {'ok':True}
    if action=='propose':return queue_job(s,pid,s.parse_intent(pid,d['version'],d.get('selection'),d['text']))
    if action=='coupon':
        p=s.project_state(pid)
        if not p['adopted'] or p['head']!=d['version']:raise Conflict('Accept the current base before generating a fit coupon')
        return queue_job(s,pid,{'kind':'fit_coupon','amount_mm':p['version']['model']['operations'][0]['amount_mm'],'base_version':p['head']})
    if action=='decide':return s.decide(d['proposal'],d['decision'],d.get('confirmed'))
    if action=='feedback':s.feedback(pid,d['version'],d['test'],d['outcome'],d['note'],d.get('confirmed'),d.get('region'));return {'ok':True}
    if action=='stage_feedback':s.stage_feedback(pid,d['stage'],d['outcome'],d['note'],d.get('confirmed'));return {'ok':True}
    if action=='advance':s.advance(pid,d.get('confirmed'));return {'ok':True}
    if action=='pin':
        if s.version(d['version'])['project_id']!=pid:raise IntegrityError('Wrong project')
        s.pin(d['version']);return {'ok':True}
    if action=='promote':return {'promotion':s.promote(pid,d['version'],d['note'],d.get('confirmed'))}
    if action=='export':return export_stl(s,d)
    if action=='milestone':s.milestone(pid,d['label']);return {'ok':True}
    if action=='rollback':s.rollback(pid,d['version'],d.get('confirmed'));return {'ok':True}
    if action=='annotate':s.annotate_log(d['event'],d['note']);return {'ok':True}
    if action=='cancel':
        s.db.execute("UPDATE p2_jobs SET status='cancelled' WHERE id=? AND status IN ('queued','running')",(d['job'],))
        p=processes.get(d['job'])
        if p:p.terminate()
        return {'ok':True}
    raise IntegrityError('Unsupported action')

class Handler(BaseHTTPRequestHandler):
    def log_message(self,*args):pass
    def send(self,body,kind='application/json',status=200):
        if not isinstance(body,bytes):body=json.dumps(body,allow_nan=False).encode()
        self.send_response(status);self.send_header('Content-Type',kind);self.send_header('Content-Length',str(len(body)));self.send_header('Cache-Control','no-store');self.send_header('X-Content-Type-Options','nosniff');self.end_headers();self.wfile.write(body)
    def do_GET(self):
        if self.headers.get('Host') not in (f'127.0.0.1:{PORT}',f'localhost:{PORT}'):self.send({'error':'Invalid local host'},status=403);return
        path=urlparse(self.path).path;s=None
        try:
            if path=='/':self.send((OUT/'web/index.html').read_text(encoding='utf-8').replace('__TOKEN__',TOKEN).encode(),'text/html; charset=utf-8');return
            static={'/main.js':OUT/'web/main.js','/style.css':OUT/'web/style.css','/vendor/three.module.js':OUT/'node_modules/three/build/three.module.js','/vendor/three.core.js':OUT/'node_modules/three/build/three.core.js','/vendor/OrbitControls.js':OUT/'node_modules/three/examples/jsm/controls/OrbitControls.js'}
            if path in static:self.send(static[path].read_bytes(),'text/css' if path.endswith('.css') else 'text/javascript');return
            s=store();query=parse_qs(urlparse(self.path).query)
            if path=='/api/projects':self.send([dict(r) for r in s.db.execute('SELECT p.id,p.name,p.head FROM projects p JOIN p2_projects x ON x.project_id=p.id')]);return
            if path=='/api/state':
                state=s.project_state(query['id'][0]);state.update(model_data(s,state['version']['model']));self.send(state);return
            if path=='/api/proposal':
                prop=s.get_proposal(query['id'][0]);prop.update(model_data(s,prop['model']));self.send(prop);return
            if path=='/api/job':
                row=s.db.execute('SELECT * FROM p2_jobs WHERE id=?',(query['id'][0],)).fetchone()
                if not row:raise IntegrityError('Unknown job')
                row=dict(row);progress=JOBS/row['id']/'progress.json'
                if progress.exists():
                    try:row['progress']=json.loads(progress.read_text())['message']
                    except ValueError:pass
                self.send(row);return
            if path.startswith('/download/'):
                row=s.db.execute('SELECT * FROM p2_exports WHERE id=?',(path.split('/')[-1],)).fetchone()
                if not row:raise IntegrityError('Export requires approval')
                body=s.asset(row['asset_hash']);self.send_response(200);self.send_header('Content-Type','model/stl');self.send_header('Content-Disposition',"attachment; filename*=UTF-8''"+__import__('urllib.parse',fromlist=['quote']).quote(row['filename']));self.send_header('Content-Length',str(len(body)));self.end_headers();self.wfile.write(body);return
            self.send({'error':'Not found'},status=404)
        except Exception as exc:self.send({'error':str(exc)},status=400)
        finally:
            if s:s.close()
    def do_POST(self):
        if self.path!='/api/action' or self.headers.get('Origin') not in (f'http://127.0.0.1:{PORT}',f'http://localhost:{PORT}') or self.headers.get('X-Design-Session')!=TOKEN:self.send({'error':'Local session verification failed'},status=403);return
        s=None
        try:
            length=int(self.headers.get('Content-Length','0'))
            if not 0<length<=65536:raise IntegrityError('Invalid request size')
            d=json.loads(self.rfile.read(length));s=store();result=dispatch(s,d);self.send(result)
        except Conflict as exc:self.send({'error':str(exc)},status=409)
        except Exception as exc:self.send({'error':str(exc)},status=400)
        finally:
            if s:s.close()
if __name__=='__main__':
    JOBS.mkdir(parents=True,exist_ok=True);s=store()
    try:s.db.execute("UPDATE p2_jobs SET status='interrupted',error='Host restarted; accepted work is unchanged. Retry explicitly.' WHERE status IN ('queued','running')")
    finally:s.close()
    print(f'Phase 2 workspace http://127.0.0.1:{PORT}',flush=True)
    ThreadingHTTPServer(('127.0.0.1',PORT),Handler).serve_forever()
