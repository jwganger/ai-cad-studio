"""Desktop workspace and paired-phone transport for Phase 3."""
import safe_images,image_watch
import diagnostics,time
import sys,json,threading,os,secrets,re
from pathlib import Path
from http.server import ThreadingHTTPServer,BaseHTTPRequestHandler
from urllib.parse import urlparse,parse_qs
from phase3_store import CaptureStore,ROOT,uid,canonical,Conflict,IntegrityError
import server as p2
import jobs,transport
from credentials import KEY,PRIVATE
sys.path.insert(0,str(ROOT/'outputs/phase4'))
from families import FamilyStore
sys.path.insert(0,str(ROOT/'outputs/phase5'))
from release_store import ReleaseStore
import release_api
sys.path.insert(0,str(ROOT/'outputs/tool-studio'))
import tool_store,tool_api
import api as family_api
from budget import Ledger
OUT=Path(__file__).resolve().parent;DATA=Path(os.environ.get('DESIGN_DATA',ROOT/'work/phase1-live'));PORT=int(os.environ.get('DESIGN_PORT','8767'));TOKEN=secrets.token_urlsafe(32)
jobs.DATA=DATA;p2.DATA=DATA;p2.store=lambda:ReleaseStore(DATA)
def store():return ReleaseStore(DATA)
def ledger_summary():
    l=Ledger()
    try:return l.summary()
    finally:l.close()
def details(s,pid):
    state=s.project_state(pid);vid=state['head'];measurements=s.measurements(pid,vid)
    captures=[dict(r) for r in s.db.execute('SELECT c.*,u.name,u.mime,u.kind,u.region,u.stage,d.capture_id AS detached FROM p3_captures c JOIN p3_uploads u ON u.id=c.id LEFT JOIN p3_detach d ON d.capture_id=c.id WHERE c.project_id=? ORDER BY c.created DESC',(pid,))]
    for c in captures:c['evidence']=[dict(r) for r in s.db.execute('SELECT id,kind,seconds FROM p3_evidence WHERE capture_id=? ORDER BY created',(c['id'],))]
    work=[dict(r) for r in s.db.execute('SELECT * FROM p3_work WHERE project_id=? ORDER BY created DESC LIMIT 30',(pid,))]
    todo=[]
    if not state['adopted']:todo.append('Review the disclosed working base in Model & approvals.')
    if any(g['blocked'] for g in measurements):todo.append('Resolve the highlighted measurement questions.')
    if any(w['status'] in ['needs_key','failed','interrupted'] for w in work):todo.append('Review processing that needs attention; no paid request retries automatically.')
    if any(not p['decision'] for p in state['proposals']):todo.append('Review pending model proposals.')
    if not todo:todo.append('Capture the physical input or describe the next change.')
    return {'project':pid,'release_workspace':bool(s.db.execute('SELECT 1 FROM p5_projects WHERE project_id=?',(pid,)).fetchone()),'family_workspace':bool(s.db.execute('SELECT 1 FROM p4_projects WHERE project_id=?',(pid,)).fetchone()),'name':state['name'],'version':vid,'captures':captures,'measurements':measurements,'work':work,'checklist':todo,'budget':ledger_summary(),'ai_connected':KEY.exists(),'stages':state['stages'],'physical_tests':'Deferred until build completion; no printing is initiated.'}

def dispatch(s,d,local):
    a=d['action'];pid=d.get('project');vid=d.get('version')
    if a=='product_open':
        from product_editor import open_design
        return open_design(s,d['id'])
    if a.startswith('construction_'):
        import construction_store
        if a=='construction_save':return construction_store.save(s,d)
        if a=='construction_preview':
            construction_store.source(s,d['key'])
            from construction_geometry import build
            return {'references':construction_store.resolved(s,d['key'],d['references'])}
        if a=='construction_surface':return construction_store.surface(s,d['key'],d['point'],d.get('face'),d.get('face_kind'),d.get('ucs',False))
        raise IntegrityError('Unknown construction command')
    if a=='tool_command_preview':
        from command_preview import preview
        return preview(s,d)
    if a.startswith('tool_'):return tool_store.dispatch(s,d)
    if a in ['video_generate','video_decide','video_resume','video_style']:
        import video_design
        return {'video_generate':video_design.queue,'video_decide':video_design.decide,'video_resume':video_design.resume,'video_style':video_design.style}[a](s,d)
    if a.startswith('p5_'):return release_api.dispatch(s,d)
    if a=='export' and pid and s.version(d['version'])['model']['operations'] and s.version(d['version'])['model']['operations'][0].get('handler')=='release-v1':raise IntegrityError('Review every printable section and filename in Inserts & release')
    if a.startswith('p4_'):return family_api.dispatch(s,d)
    if a=='upload_begin':return s.begin_upload(d)
    if a=='upload_finish':
        c=s.finish(d['id'])
        if s.upload(d['id'])['kind']=='tool':return {'capture':c,'work':None}
        ident=s.work(c['project_id'],c['version_id'],'capture',{'capture':c['id']},c['id']);jobs.start(ident);return {'capture':c,'work':ident}
    if a=='detach':s.detach(d['id']);return {'ok':True}
    if a=='measurement_review':
        from evidence_units import readiness
        required={(x['dimension'],x['region']):(x['target_mm'],x['tolerance_mm']) for x in d['specifications']}
        if len(required)!=len(d['specifications']):raise IntegrityError('Duplicate specifications')
        return {'checks':readiness(s.measurements(pid,vid),required),'production_approved':False}
    if a=='measure':
        if d.get('source','typed')!='typed':raise IntegrityError('Only processing may add inferred or spoken evidence')
        return {'id':s.measure({**d,'source':'typed'})}
    if a=='resolve':s.resolve(d);return {'ok':True}
    if a=='process':
        c=s.db.execute('SELECT * FROM p3_captures WHERE id=?',(d['capture'],)).fetchone()
        if not c or s.db.execute('SELECT 1 FROM p3_detach WHERE capture_id=?',(d['capture'],)).fetchone():raise IntegrityError('Recording is not attached')
        ready=s.db.execute("SELECT id FROM p3_work WHERE json_extract(input,'$.capture')=? AND status='ready' ORDER BY created DESC LIMIT 1",(d['capture'],)).fetchone()
        if ready:return {'work':ready['id'],'cached':True}
        if s.db.execute("SELECT 1 FROM p3_work WHERE json_extract(input,'$.capture')=? AND status IN ('queued','running')",(d['capture'],)).fetchone():raise Conflict('Recording is already processing')
        ident=s.work(c['project_id'],c['version_id'],'capture',{'capture':c['id']});jobs.start(ident);return {'work':ident}
    if a=='ai_design':
        s.guard(pid,vid)
        if s.db.execute('SELECT 1 FROM p4_projects WHERE project_id=?',(pid,)).fetchone():raise IntegrityError('Open Reuse & families to preview changes to this product family')
        state=s.project_state(pid)
        if not state['adopted'] or state['head']!=vid:raise IntegrityError('Review and accept the current working base in Model & approvals first')
        if not KEY.exists():raise IntegrityError('Connect AI using the desktop setup screen first')
        if not d.get('selection') or d['selection'].get('version')!=vid:raise IntegrityError('Select the intended current region first')
        from constants import REGION
        if d['selection'].get('region')!=REGION:raise IntegrityError('The selected region is not supported by the proven geometry handler')
        if not isinstance(d.get('text'),str) or not d['text'].strip() or len(d['text'])>6000:raise IntegrityError('Describe the change in at most 6,000 characters')
        payload={'text':d['text'],'selection':d['selection'],'measurement_fingerprint':s.fingerprint(pid,vid)}
        cached=s.db.execute("SELECT * FROM p3_work WHERE project_id=? AND version_id=? AND kind='design' AND input=? AND status IN ('queued','running','ready','question') ORDER BY created DESC LIMIT 1",(pid,vid,canonical(payload))).fetchone()
        if cached:
            result=json.loads(cached['result']) if cached['result'] else {};cad=s.db.execute('SELECT status FROM p2_jobs WHERE id=?',(result.get('job'),)).fetchone()
            if not cad or cad[0] not in ['failed','cancelled','interrupted']:return {'work':cached['id'],'cached':True}
        ident=s.work(pid,vid,'design',payload,d['id']);jobs.start(ident);return {'work':ident}
    if a=='cancel_work':s.db.execute("UPDATE p3_work SET status='cancelled' WHERE id=? AND status IN ('queued','running')",(d['id'],));return {'ok':True}
    if a=='pairing':
        if not local:raise IntegrityError('Pair new phones from the desktop only')
        return transport.pairing()
    if a=='forget_phones':
        if not local:raise IntegrityError('Manage saved phones from the desktop only')
        return transport.forget_phones()
    if a=='enable_phone':
        if not local:raise IntegrityError('Enable network access from the desktop only')
        import shutil,subprocess
        runtime=shutil.which('pwsh.exe') or str(Path(sys.base_prefix).parent/'native/powershell/pwsh.exe')
        if not Path(runtime).is_file():raise IntegrityError('The installed PowerShell runtime is unavailable')
        subprocess.Popen([runtime,'-NoProfile','-File',str(OUT/'Enable-iPhone.ps1')],creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
        return {'message':'Windows will request administrator approval. If you cancel, phone network access stays disabled.'}
    if a=='lookup_skip':s.event(pid,'lookup_skipped',vid,{'note':'Owner skipped reference lookup; physical measurements still required'});return {'ok':True}
    if a=='propose':
        request=s.parse_intent(pid,vid,d.get('selection'),d['text']);result=p2.queue_job(s,pid,request)
        s.db.execute('INSERT INTO p3_guards VALUES(?,?,?,?)',(result['job'],pid,vid,s.fingerprint(pid,vid)));return result
    return p2.dispatch(s,d)

PAIR_PAGE='''<!doctype html><meta name="viewport" content="width=device-width,initial-scale=1"><title>Pair Design Studio</title><style>body{font:20px system-ui;max-width:500px;margin:50px auto;padding:20px}input,button{font:inherit;padding:14px;width:100%;box-sizing:border-box;margin:10px 0}</style><h1>Connect your iPhone</h1><p>On the PC, select Connect iPhone and enter its pairing code here.</p><form><label>Pairing code<input id="code" autocomplete="off" required></label><button>Connect</button></form><p id="status"></p><script>document.querySelector('form').onsubmit=async e=>{e.preventDefault();const r=await fetch('/pair',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({code:document.getElementById('code').value})});const d=await r.json();if(r.ok)location.href='/phone';else document.getElementById('status').textContent=d.error;};</script>'''

class StudioServer(ThreadingHTTPServer):
    # A cold editor requests many local JS modules at once.
    request_queue_size=64

class Handler(BaseHTTPRequestHandler):
    def log_message(self,*args):pass
    def setup(self):super().setup();self.connection.settimeout(30)
    def loopback(self):return self.server.server_address[0]=='127.0.0.1'
    def local(self):return self.loopback() and not self.headers.get('X-Design-Bridge')
    def origin(self):return ('http' if self.loopback() else 'https')+'://'+self.headers.get('Host','')
    def host_valid(self):return self.headers.get('Host') in ([f'127.0.0.1:{PORT}',f'localhost:{PORT}'] if self.loopback() else [f'{transport.IP}:{transport.TLS_PORT}',f'localhost:{transport.TLS_PORT}'])
    def auth(self):
        if self.headers.get('X-Design-Bridge'):
            from cloud_bridge import bridge_authorized
            result={'csrf':TOKEN} if self.loopback() and bridge_authorized(self.headers['X-Design-Bridge']) else None
        else:result={'csrf':TOKEN} if self.local() else transport.session(self.headers.get('Cookie'))
        self.renew_cookie=result.get('cookie') if result else None
        return result
    def send(self,data,kind='application/json',status=200,cookie=None):
        diagnostics.event(DATA.parent/'diagnostics',getattr(self,'operation',self.path.split('?')[0]),status,getattr(self,'started',time.monotonic()))
        raw=data if isinstance(data,bytes) else json.dumps(data,allow_nan=False).encode()
        extra={}
        if status==200 and isinstance(data,bytes) and not kind.startswith(('text/','application/json')):
            extra['Accept-Ranges']='bytes'
            requested=self.headers.get('Range')
            if requested:
                match=re.fullmatch(r'bytes=(\d*)-(\d*)',requested)
                if not match or not any(match.groups()):status=416;extra['Content-Range']=f'bytes */{len(raw)}';raw=b''
                else:
                    total=len(raw);first,last=match.groups()
                    start=int(first) if first else max(0,total-int(last));end=min(total-1,int(last)) if first and last else total-1
                    if start>=total or end<start:status=416;extra['Content-Range']=f'bytes */{total}';raw=b''
                    else:
                        end=min(end,start+1048576-1);raw=raw[start:end+1];status=206;extra['Content-Range']=f'bytes {start}-{end}/{total}'
        self.send_response(status)
        for k,v in {'Content-Type':kind,'Content-Length':str(len(raw)),'Cache-Control':'no-store','X-Content-Type-Options':'nosniff','Referrer-Policy':'same-origin','X-Frame-Options':'SAMEORIGIN','Permissions-Policy':'camera=(self), microphone=(self)'}.items():self.send_header(k,v)
        for k,v in extra.items():self.send_header(k,v)
        cookie=cookie or getattr(self,'renew_cookie',None)
        if cookie:self.send_header('Set-Cookie',cookie)
        try:
            self.end_headers();self.wfile.write(raw)
        except (ConnectionError,TimeoutError):
            self.close_connection=True
    def do_GET(self):
        self.started=time.monotonic()
        if not self.host_valid():self.send({'error':'Invalid host'},status=403);return
        auth=self.auth();path=urlparse(self.path).path;q=parse_qs(urlparse(self.path).query);s=None
        if not auth:
            if path in ['/','/phone']:self.send(PAIR_PAGE.encode(),'text/html');return
            self.send({'error':'Pair this device from the PC first'},status=401);return
        try:
            if path=='/api/health' and self.local():
                health=diagnostics.health(DATA,KEY.exists(),ledger_summary)
                health['image_security']={'math_blocked':sys.modules.get('PIL.ImageMath',False) is None,'decode':'isolated','patch':image_watch.report()}
                self.send(health,status=200 if health['ready'] else 503);return
            if path=='/api/operator-tabs' and self.local():
                from studio_operator import live
                self.send(live());return
            if path in ['/','/home']:
                self.send((ROOT/'outputs/phase5/web/home.html').read_bytes(),'text/html; charset=utf-8');return
            if path in ['/home.js','/home.css']:
                self.send((ROOT/'outputs/phase5/web'/path[1:]).read_bytes(),'text/css' if path.endswith('.css') else 'text/javascript');return
            if path=='/api/studio-ai-budget':
                from budget import PRICES, pricing_review
                from routing import choose
                from datetime import datetime, timezone
                summary=ledger_summary()
                model=choose('design',PRICES)['model']
                reviewed,expires=pricing_review(model)
                input_rate,output_rate=PRICES[model]
                # Illustrative mix of four input tokens per output token, with the ledger's allowances.
                blended_rate=(4*input_rate*1.25+output_rate)*1.2/5
                self.send({'month':summary['month'],'remaining_usd':summary['remaining_usd'],
                           'estimated_tokens':int(summary['remaining_usd']*1000000/blended_rate),
                           'model':model,'price_date':reviewed,
                           'pricing_expired':datetime.now(timezone.utc).date().isoformat()>expires})
                return
            if path=='/api/home':
                import home_api
                data=home_api.snapshot(DATA)
                try:data['budget']={k:v for k,v in ledger_summary().items() if k!='calls'}
                except Exception:data['budget']=None
                self.send(data);return
            if path=='/tool':
                page=(ROOT/'outputs/tool-studio/web/tool.html').read_text(encoding='utf-8').replace('__TOKEN__',auth['csrf'])
                if self.local():
                    page=page.replace('<head>','<head><meta name="studio-checks" content="step">',1)
                self.send(page.encode(),'text/html; charset=utf-8');return
            if path in ['/tool.js','/tool.css','/manual-cad.js','/cad-shell.js','/product-library.js','/construction.js','/face-extrude.js','/pattern-cad.js','/command-session.js','/revolve-cad.js','/angular-gizmo.js','/combine-cad.js','/combine-preview.js','/edge-treatment-cad.js','/move-preview.js','/movement-increments.js','/free-move-gizmo.js','/dimension-expression.js','/voice-cad.js','/slice-mode.js']:
                self.send((ROOT/'outputs/tool-studio/web'/path[1:]).read_bytes(),'text/css' if path.endswith('.css') else 'text/javascript');return
            if path=='/phone':
                page=(OUT/'web/phone.html').read_text(encoding='utf-8').replace('__TOKEN__',auth['csrf']).replace('__LOCAL__','true' if self.local() else 'false')
                from cloud_bridge import CONFIG as cloud_config
                hosted=os.environ.get('DESIGN_STUDIO_URL','').strip()
                if self.local() and cloud_config.exists() and hosted.startswith(('https://','http://')):
                    page=page.replace('<button id="pair"', '<a id="hosted-phone" href="'+hosted.replace('"','')+'" target="_blank" rel="noopener">Open phone dashboard</a><button hidden id="pair"')
                self.send(page.encode(),'text/html; charset=utf-8');return
            if path=='/play':self.send((OUT/'cloud/templates/player.html').read_bytes(),'text/html; charset=utf-8');return
            if path=='/recording-player.js':self.send((OUT/'cloud/public/recording-player.js').read_bytes(),'text/javascript');return
            if path=='/devices':self.send((ROOT/'outputs/phase5/web/device.html').read_bytes(),'text/html; charset=utf-8');return
            if path=='/device-evidence.js':self.send((ROOT/'outputs/phase5/web/device-evidence.js').read_bytes(),'text/javascript');return
            if path=='/video':
                page=(ROOT/'outputs/phase5/web/video.html').read_text(encoding='utf-8').replace('__TOKEN__',auth['csrf']);self.send(page.encode(),'text/html; charset=utf-8');return
            if path=='/video-design.js':self.send((ROOT/'outputs/phase5/web/video-design.js').read_bytes(),'text/javascript');return
            if path=='/release':
                page=(ROOT/'outputs/phase5/web/index.html').read_text(encoding='utf-8').replace('__TOKEN__',auth['csrf']);self.send(page.encode(),'text/html; charset=utf-8');return
            if path=='/release.js':self.send((ROOT/'outputs/phase5/web/release.js').read_bytes(),'text/javascript');return
            if path=='/families':
                page=(ROOT/'outputs/phase4/web/index.html').read_text(encoding='utf-8').replace('__TOKEN__',auth['csrf']);self.send(page.encode(),'text/html; charset=utf-8');return
            if path=='/families.js':self.send((ROOT/'outputs/phase4/web/families.js').read_bytes(),'text/javascript');return
            if path=='/model':
                page=(p2.OUT/'web/index.html').read_text(encoding='utf-8').replace('__TOKEN__',auth['csrf']);page=page.replace('<body>','<body><a href="/phone" style="position:fixed;bottom:8px;left:8px;z-index:999;background:white;padding:8px">Capture & measurements</a>');self.send(page.encode(),'text/html; charset=utf-8');return
            static={'/vendor/TransformControls.js':p2.OUT/'node_modules/three/examples/jsm/controls/TransformControls.js','/phone.js':OUT/'web/phone.js','/phone.css':OUT/'web/phone.css','/main.js':p2.OUT/'web/main.js','/style.css':p2.OUT/'web/style.css','/vendor/three.module.js':p2.OUT/'node_modules/three/build/three.module.js','/vendor/three.core.js':p2.OUT/'node_modules/three/build/three.core.js','/vendor/OrbitControls.js':p2.OUT/'node_modules/three/examples/jsm/controls/OrbitControls.js'}
            if path in static:self.send(static[path].read_bytes(),'text/css' if path.endswith('css') else 'text/javascript');return
            if path=='/api/reference':
                from references import lookup
                self.send(lookup(store,q['id'][0]));return
            if path=='/api/release_job':
                # Status reads stay responsive while a consistent backup holds
                # the single-writer lease. This connection cannot write.
                import sqlite3
                db=sqlite3.connect((DATA/'record.sqlite').resolve().as_uri()+'?mode=ro',uri=True);db.row_factory=sqlite3.Row
                try:row=db.execute('SELECT * FROM p5_jobs WHERE id=?',(q['id'][0],)).fetchone()
                finally:db.close()
                if not row:raise IntegrityError('Unknown release job')
                self.send(dict(row));return
            if path=='/api/construction':
                import construction_store
                s=tool_api.Reader(DATA);self.send(construction_store.get(s,q.get('key',[''])[0]));return
            if path in ['/api/products','/api/product_view','/api/product_thumbnail','/api/product_original','/api/product_archive']:
                import product_library
                s=tool_api.Reader(DATA)
                if path=='/api/products':self.send(product_library.catalog(s));return
                ident=q.get('id',[''])[0]
                if path=='/api/product_archive':self.send(product_library.archive(s,ident),'application/octet-stream');return
                if path=='/api/product_view':self.send(product_library.preview(s,ident));return
                if path=='/api/product_original':self.send(product_library.original(s,product_library.record(s,ident)),'application/octet-stream');return
                image=product_library.thumbnail(s,ident)
                if image:self.send(image,'image/png')
                else:self.send(b'','image/png',status=202)
                return
            if path in ['/api/tools','/api/tool','/api/tool_source','/api/tool_view','/api/tool_export','/api/tool_fit_test']:
                s=tool_api.Reader(DATA)
                data,kind=tool_api.get(s,path,q);self.send(data,kind);return
            s=store()
            if path in ['/api/device_evidence','/api/device_reference_image']:
                import device_api
                data=device_api.read(s,q.get('id',[None])[0])
                if path=='/api/device_evidence':self.send(data);return
                index=int(q.get('index',['-1'])[0])
                if not 0<=index<len(data['images']):raise IntegrityError('Unknown reference image')
                self.send(s.asset(data['images'][index]['image_asset']),'image/jpeg');return
            if path in ['/api/video_design','/api/video_view','/api/video_frame']:
                import video_design
                if path=='/api/video_design':self.send(video_design.state(s));return
                data=video_design.view(s,q['id'][0])
                if path=='/api/video_view':self.send(data);return
                index=int(q['index'][0])
                if not 0<=index<len(data['result']['frames']):raise IntegrityError('Unknown evidence frame')
                self.send(s.asset(data['result']['frames'][index]['asset']),'image/jpeg');return
            if path in ['/api/release','/api/release_view','/api/release_job']:self.send(release_api.read(s,path,q));return
            if path in ['/api/families','/api/family_job','/api/family_view','/api/family_impact']:self.send(family_api.read(s,path,q));return
            if path=='/api/projects':self.send([dict(r) for r in s.db.execute('SELECT p.id,p.name,p.head FROM projects p JOIN p2_projects x ON x.project_id=p.id')]);return
            if path=='/api/phase3':self.send(details(s,q['id'][0]));return
            if path=='/api/upload':self.send(s.upload(q['id'][0]));return
            if path=='/api/state':
                if s.db.execute('SELECT 1 FROM p5_projects WHERE project_id=?',(q['id'][0],)).fetchone():self.send({'release_workspace':True});return
                if s.db.execute('SELECT 1 FROM p4_projects WHERE project_id=?',(q['id'][0],)).fetchone():self.send({'family_workspace':True});return
                state=s.project_state(q['id'][0]);state.update(p2.model_data(s,state['version']['model']));self.send(state);return
            if path=='/api/proposal':
                prop=s.get_proposal(q['id'][0]);prop.update(p2.model_data(s,prop['model']));self.send(prop);return
            if path=='/api/job':
                row=s.db.execute('SELECT * FROM p2_jobs WHERE id=?',(q['id'][0],)).fetchone();self.send(dict(row) if row else {'error':'Unknown job'},status=200 if row else 404);return
            if path=='/api/library':self.send([dict(r) for r in s.db.execute('SELECT id,source_name,source_format,classification FROM library ORDER BY source_name LIMIT 1000')]);return
            if path=='/api/evidence':
                r=s.db.execute('SELECT * FROM p3_evidence WHERE id=?',(q['id'][0],)).fetchone()
                if not r:raise IntegrityError('Unknown evidence')
                self.send(s.asset(r['asset']),'image/jpeg' if r['kind']=='frame' else 'audio/wav' if r['kind']=='audio' else 'application/json');return
            if path=='/api/recording':
                r=s.db.execute('SELECT c.asset,u.mime FROM p3_captures c JOIN p3_uploads u ON u.id=c.id WHERE c.id=?',(q['id'][0],)).fetchone()
                if not r:raise IntegrityError('Unknown recording')
                if r['mime'].startswith('image/') and q.get('preview')==['1']:
                    from tool_jobs import normalize
                    raw,_=normalize(s.asset(r['asset']));self.send(raw,'image/jpeg');return
                self.send(s.asset(r['asset']),r['mime']);return
            if path.startswith('/download/'):
                row=s.db.execute('SELECT * FROM p2_exports WHERE id=?',(path.split('/')[-1],)).fetchone()
                if not row:
                    package=s.db.execute("SELECT result FROM p5_jobs WHERE id=? AND status='ready' AND json_extract(request,'$.task')='portable'",(path.split('/')[-1],)).fetchone()
                    if not package:raise IntegrityError('Export needs approval')
                    record=json.loads(package[0]);raw=Path(record['package']).read_bytes()
                    if __import__('hashlib').sha256(raw).hexdigest()!=record['sha256']:raise IntegrityError('Portable archive changed; create a new verified copy')
                    self.send(raw,'application/zip');return
                self.send(s.asset(row['asset_hash']),'model/stl');return
            self.send({'error':'Not found'},status=404)
        except IntegrityError as exc:self.send({'error':str(exc)},status=400)
        except (ValueError,KeyError,TypeError):self.send({'error':'Check the input, units and selected project, then retry.'},status=400)
        except (BrokenPipeError,ConnectionResetError,TimeoutError):return
        except Exception:self.send({'error':'Studio could not complete the request. Check local health and saved history before retrying.'},status=500)
        finally:
            if s:s.close()
    def do_POST(self):
        self.started=time.monotonic()
        self.connection.settimeout(15)
        if not self.host_valid() or self.headers.get('Origin')!=self.origin():
            # Bounded drain prevents a Windows reset from swallowing the rejection.
            try:
                size=int(self.headers.get('Content-Length','0'))
                if 0<size<=65536:
                    self.connection.settimeout(1)
                    self.rfile.read(size)
            except (OSError,ValueError):pass
            self.send({'error':'Origin verification failed'},status=403);return
        s=None
        try:
            if self.headers.get('Transfer-Encoding') or len(self.headers.get_all('Content-Length',[]))!=1:raise IntegrityError('Expected one request size')
            length=int(self.headers.get('Content-Length','0'));path=urlparse(self.path).path
            if not 0<length<=1048576:raise IntegrityError('Invalid request size')
            if path=='/pair' and not self.local():
                if length>1024:raise IntegrityError('Invalid pairing')
                token,session=transport.pair(diagnostics.body(self.rfile,length)['code']);self.send({'ok':True},cookie=transport.cookie_header(token));return
            auth=self.auth()
            if not auth or not secrets.compare_digest(self.headers.get('X-Design-Session',''),auth['csrf']):self.send({'error':'Session verification failed'},status=403);return
            if self.local() and path=='/api/design-references':
                if not 0 < length < 4096:raise IntegrityError('Invalid reference request')
                from studio_checks import references
                request=diagnostics.body(self.rfile,length)
                s=tool_api.Reader(DATA) if request.get('action')=='list' else store()
                self.send(references(s,request))
                return
            if self.local() and path=='/api/design-checks':
                if not 0 < length < 4096:raise IntegrityError('Invalid analysis request')
                from studio_checks import analyse
                s=tool_api.Reader(DATA)
                self.send(analyse(s,diagnostics.body(self.rfile,length)))
                return
            if self.local() and path=='/api/studio-slice':
                import studio_slice
                s=tool_api.Reader(DATA)
                result=studio_slice.handle(s,diagnostics.body(self.rfile,length))
                self.send(result,"application/octet-stream" if isinstance(result,bytes) else "application/json")
                return
            if self.local() and path in ('/api/operator-presence','/api/operator-command'):
                from studio_operator import command,live
                if length>16384:raise IntegrityError('Request too large')
                request=diagnostics.body(self.rfile,length)
                if path.endswith('presence'):self.send(live(request));return
                if request.get('command')=='fit_history':
                    s=tool_api.Reader(DATA)
                    project=request['project']
                    tool_api.read(s,project)
                    rows=[json.loads(r[0]) for r in s.db.execute(
                      "SELECT payload FROM events WHERE project_id=? AND kind='printed_fit_observation' ORDER BY rowid",(project,))]
                    self.send([r for r in rows if not request.get('revision') or r['revision']==request['revision']])
                    return
                s=store();self.send(command(s,request));return
            if path=='/api/chunk':
                q=parse_qs(urlparse(self.path).query);raw=self.rfile.read(length)
                if len(raw)!=length:raise IntegrityError('Incomplete chunk. Resume at the last confirmed offset.')
                s=store();self.send(s.chunk(q['id'][0],int(q['offset'][0]),raw));return
            if path!='/api/action' or length>65536:raise IntegrityError('Unsupported request')
            d=diagnostics.body(self.rfile,length);self.operation=str(d.get('action',''));s=store();self.send(dispatch(s,d,self.local()))
        except Conflict as exc:self.send({'error':str(exc)},status=409)
        except IntegrityError as exc:self.send({'error':str(exc)},status=400)
        except (ValueError,KeyError,TypeError):self.send({'error':'Check the input, units and selected project, then retry.'},status=400)
        except (BrokenPipeError,ConnectionResetError,TimeoutError):return
        except Exception:self.send({'error':'Studio could not complete the request. Check local health and saved history before retrying.'},status=500)
        finally:
            if s:s.close()

class CertificateHandler(BaseHTTPRequestHandler):
    def log_message(self,*args):pass
    def do_GET(self):
        if self.path=='/certificate.cer':
            from cryptography import x509
            from cryptography.hazmat.primitives import serialization
            body=x509.load_pem_x509_certificate((PRIVATE/'phone-ca.pem').read_bytes()).public_bytes(serialization.Encoding.DER);kind='application/x-x509-ca-cert'
        elif self.path=='/':body=f'<h1>Design Studio phone setup</h1><p>Install only if you opened this address from your Design Studio PC.</p><p><a href="/certificate.cer">Download local phone certificate</a></p><p>SHA-256: {transport.certificate_fingerprint()}</p><p>This server serves only this certificate. Pairing and design data use HTTPS.</p>'.encode();kind='text/html'
        else:self.send_error(404);return
        self.send_response(200);self.send_header('Content-Type',kind);self.send_header('Content-Length',str(len(body)));self.end_headers();self.wfile.write(body)

if __name__=='__main__':
    _tools=store()
    try:tool_api.recover(_tools)
    finally:_tools.close()
    from cloud_bridge import CONFIG as CLOUD_CONFIG
    cloud_enabled=CLOUD_CONFIG.exists()
    lan=not cloud_enabled and bool(os.environ.get('DESIGN_LAN_IP')) and diagnostics.lan_allowed(transport.IP)
    ctx=transport.prepare_tls() if lan else None;s=store()
    try:
        # A restored design database on a replacement PC must not start a fresh budget.
        if not (PRIVATE/'spending.sqlite').exists() and s.db.execute("SELECT 1 FROM p3_work WHERE status NOT IN ('needs_key','queued') LIMIT 1").fetchone():(PRIVATE/'spending-required').touch()
        s.db.execute("UPDATE p5_jobs SET status='interrupted',error='Home service restarted; saved work is unchanged. Retry explicitly.' WHERE status IN ('queued','running')")
        s.db.execute("UPDATE p4_jobs SET status='interrupted',error='Home service restarted; candidate work was not automatically replayed.' WHERE status IN ('queued','running')")
        s.db.execute("UPDATE p3_work SET status='interrupted',error='Host restarted. Recording is preserved; paid steps will not automatically repeat.' WHERE status IN ('queued','running')")
        s.db.execute("UPDATE p2_jobs SET status='interrupted',error='Host restarted; retry explicitly.' WHERE status IN ('queued','running')")
    finally:s.close()
    l=Ledger();l.recover();l.close()
    if lan:
        tls=ThreadingHTTPServer((transport.IP,transport.TLS_PORT),Handler);tls.socket=ctx.wrap_socket(tls.socket,server_side=True)
        threading.Thread(target=tls.serve_forever,daemon=True).start()
        bootstrap=ThreadingHTTPServer((transport.IP,8770),CertificateHandler);threading.Thread(target=bootstrap.serve_forever,daemon=True).start()
    from maintenance import daily
    if not os.environ.get('DESIGN_DISABLE_DAILY'):
        threading.Thread(target=daily,args=(DATA,),daemon=True).start()
        threading.Thread(target=image_watch.monitor,daemon=True).start()
    print(f'Design Studio http://127.0.0.1:{PORT}/phone',flush=True);StudioServer(('127.0.0.1',PORT),Handler).serve_forever()
