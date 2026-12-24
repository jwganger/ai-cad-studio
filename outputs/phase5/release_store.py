"""Immutable container masters and reviewable insert / split jobs."""
import sys,json,re,threading,subprocess
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'outputs/phase4'))
from families import FamilyStore,IntegrityError,Conflict,canonical,uid,now,digest,model_for
SCHEMA='''
CREATE TABLE IF NOT EXISTS p5_masters(id TEXT PRIMARY KEY,name TEXT NOT NULL,kind TEXT NOT NULL,definition TEXT NOT NULL,model TEXT NOT NULL,created TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS p5_verified(master_id TEXT PRIMARY KEY REFERENCES p5_masters(id),evidence TEXT NOT NULL,created TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS p5_projects(project_id TEXT PRIMARY KEY REFERENCES projects(id),container_id TEXT REFERENCES p5_masters(id),created TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS p5_jobs(id TEXT PRIMARY KEY,project_id TEXT REFERENCES projects(id),base_version TEXT REFERENCES versions(id),request TEXT NOT NULL,status TEXT NOT NULL,result TEXT,error TEXT,created TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS p5_options(id TEXT PRIMARY KEY REFERENCES p2_proposals(id),context TEXT NOT NULL,request TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS p5_commands(id TEXT PRIMARY KEY,request TEXT NOT NULL,result TEXT NOT NULL);
'''
MIGRATION_LOCK=threading.Lock()
class ReleaseStore(FamilyStore):
    def __init__(self,root):
        super().__init__(root)
        with MIGRATION_LOCK:
            if not self.db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='p5_masters'").fetchone() and self.db.execute('SELECT 1 FROM projects LIMIT 1').fetchone():
                from design_system.backup import Backups
                self.verify=lambda:FamilyStore.verify(self)
                try:Backups(self,Path(root).parent/'phase5-migration-backups').create()
                finally:del self.verify
            self.db.executescript(SCHEMA)
        for t in ['p5_masters','p5_verified','p5_projects','p5_options','p5_commands']:
            for v in ['UPDATE','DELETE']:self.db.execute(f"CREATE TRIGGER IF NOT EXISTS immutable_{t}_{v} BEFORE {v} ON {t} BEGIN SELECT RAISE(ABORT,'immutable release history'); END")
    def master(self,ident,verified=False,kind=None):
        r=self.db.execute('SELECT m.*,v.evidence FROM p5_masters m LEFT JOIN p5_verified v ON v.master_id=m.id WHERE m.id=?',(ident,)).fetchone()
        if not r:raise IntegrityError('Choose a saved container or tool')
        r=dict(r);r['model']=json.loads(r['model']);r['definition']=json.loads(r['definition'])
        if verified and not r['evidence']:raise IntegrityError('Verify the usable physical envelope before using this master')
        if kind and r['kind']!=kind:raise IntegrityError('Wrong master type')
        return r
    def confirm_master(self,ident,evidence,confirmed):
        self.master(ident)
        if confirmed is not True or not isinstance(evidence,str) or len(evidence.strip())<8:raise IntegrityError('Explicit physical evidence is required; a validated model alone does not prove usable dimensions')
        self.db.execute('INSERT OR IGNORE INTO p5_verified VALUES(?,?,?)',(ident,evidence.strip(),now()))
    def create_insert(self,name,container,confirmed):
        self.master(container,True,'container')
        if confirmed is not True or not isinstance(name,str) or not name.strip():raise IntegrityError('Name and confirm the new insert')
        with self.transaction():
            pid=self.create_project(name.strip());h=self.put(canonical({'container':container}).encode());self.checkpoint(pid,None,model_for(h),'Saved container selection; insert awaits geometry review')
            self.db.execute('INSERT INTO p2_projects(project_id,adopted) VALUES(?,1)',(pid,));self.db.execute('INSERT INTO p5_projects VALUES(?,?,?)',(pid,container,now()))
        return pid
    def queue_release(self,request,pid=None,ident=None):
        ident=ident or uid();request=json.loads(canonical(request));kind=request.get('kind')
        if not re.fullmatch('[a-f0-9]{32}',ident):raise IntegrityError('Invalid request identity')
        old=self.db.execute('SELECT * FROM p5_jobs WHERE id=?',(ident,)).fetchone()
        if old:
            if old['project_id']!=pid or json.loads(old['request'])['input']!=request:raise Conflict('Request identity belongs to different work')
            return ident
        head=self.project(pid)['head'] if pid else None
        if pid:self.guard(pid,head)
        if kind=='master':
            if pid or request.get('master_kind') not in ['container','tool'] or not request.get('name','').strip():raise IntegrityError('Name the container or tool master')
            d=request['definition']
            if d.get('shape') not in ['box','round','solid','footprint']:raise IntegrityError('Unsupported envelope definition')
            if d['shape'] in ['solid','footprint']:
                lib=self.db.execute('SELECT * FROM library WHERE id=?',(d.get('library'),)).fetchone()
                if not lib or lib['source_format'].lower().lstrip('.') not in ['step','stp']:raise IntegrityError('Choose an editable catalog STEP')
                source=lib['source_hash']
            else:source=None
        elif kind=='insert':
            row=self.db.execute('SELECT * FROM p5_projects WHERE project_id=?',(pid,)).fetchone()
            if not row or not row['container_id']:raise IntegrityError('Choose an insert project')
            self.master(row['container_id'],True,'container')
            if request.get('stage') not in ['footprint','full']:raise IntegrityError('Choose minimum footprint or full insert')
            for t in request.get('tools',[]):self.master(t['master'],True,'tool')
            if request['stage']=='footprint':
                ops=self.version(head)['model']['operations']
                if ops and ops[0].get('handler')=='release-v1':
                    previous=json.loads(self.asset(ops[0]['report_asset']))['request']
                    if previous.get('kind')=='insert' and any(previous[k]!=request[k] for k in ['height_mm','floor_mm','wall_mm','clearance_mm']):raise IntegrityError('Minimum footprint must match the approved insert dimensions and clearance')
            source=None
        elif kind=='split':
            model=self.version(head)['model']
            if model['geometry_status']!='validated':raise IntegrityError('Approve editable geometry before splitting')
            if model['components'][0]['standard_version']:raise IntegrityError('A locked whole-body standard cannot be split')
            source=model['components'][0]['asset']
            if request.get('stage')=='footprint':
                op=model['operations'][0]
                if op.get('handler')!='release-v1' or json.loads(self.asset(op['report_asset']))['request'].get('split')!=request['split']:raise IntegrityError('Minimum joint test must match the exact approved split settings')
        else:raise IntegrityError('Unknown release operation')
        payload={'input':request,'source':source,'context':self.context(pid) if pid else None}
        self.db.execute('INSERT INTO p5_jobs VALUES(?,?,?,?,?,?,?,?)',(ident,pid,head,canonical(payload),'queued',None,None,now()));return ident
    def materialize(self,row,out):
        payload=json.loads(row['request']);d=json.loads(canonical(payload['input']))
        def asset(h,name):
            p=out/name;p.write_bytes(self.asset(h));return str(p)
        if d['kind']=='master':
            # Whitelist fields; browser-supplied paths can never reach the worker.
            raw=d['definition'];d['definition']={k:raw[k] for k in ['shape','width_mm','depth_mm','height_mm','diameter_mm','resting_face'] if k in raw}
            if payload['source']:d['definition'].update(source_hash=payload['source'],source_path=asset(payload['source'],'source.step'))
        elif d['kind']=='insert':
            rowp=self.db.execute('SELECT container_id FROM p5_projects WHERE project_id=?',(row['project_id'],)).fetchone();m=self.master(rowp[0],True,'container');h=m['model']['components'][0]['asset']
            d={k:d[k] for k in ['kind','stage','height_mm','floor_mm','wall_mm','clearance_mm','tools','split'] if k in d};d.update(container_hash=h,container_path=asset(h,'container.step'))
            clean=[]
            for i,t in enumerate(d.get('tools',[])):
                h=self.master(t['master'],True,'tool')['model']['components'][0]['asset'];t={k:t[k] for k in ['master','x','y','rotation','clearance_mm','access_mm'] if k in t};t.update(hash=h,path=asset(h,f'tool-{i}.step'));clean.append(t)
            d['tools']=clean
        else:
            d={'kind':'split','stage':d.get('stage','full'),'split':d['split'],'source_hash':payload['source'],'source_path':asset(payload['source'],'source.step'),'protected':[]}
            for i,c in enumerate(self.version(row['base_version'])['model']['components']):
                if c['standard_version']:d['protected'].append({'hash':c['asset'],'path':asset(c['asset'],f'protected-{i}.step'),'transform':[c['transform'][k:k+4] for k in range(0,16,4)]})
        return d
    def ingest_release(self,out,base=None):
        report=json.loads((out/'report.json').read_text())
        if report.get('passed') is not True or report.get('worker')!='release-v1':raise IntegrityError('Geometry validation failed')
        assets={p.name:self.put(p.read_bytes()) for p in out.iterdir() if p.name in ['view.json','report.json','model.step','model.stl'] or re.fullmatch(r'part-\d+\.(step|stl)',p.name)}
        for part in [report['source']]+report['parts']:
            for ext in ['step','stl']:
                if assets[part[ext]]!=part[ext+'_hash']:raise IntegrityError('Worker geometry identity mismatch')
        model=model_for(assets['model.step']);model.update(geometry_status='validated',last_valid_stl=assets['model.stl'])
        if base:model['components'] += [c for c in self.version(base)['model']['components'] if c['standard_version'] and c['id']!='body']
        model['operations']=[{'handler':'release-v1','view_asset':assets['view.json'],'report_asset':assets['report.json'],'assets':assets}]
        self.db.execute('INSERT OR IGNORE INTO geometry_certificates VALUES(?,?)',(digest(canonical(model).encode()),canonical({'worker':'release-v1','assets':list(assets.values())})));return model
    def decide(self,ident,decision,confirmed):
        proposal=self.get_proposal(ident)
        ops=proposal['model']['operations']
        if ops and ops[0].get('handler')=='video-v1' and decision=='approve' and not getattr(self,'_video_review',False):raise IntegrityError('Review inferred geometry in Video to design before approving it')
        r=self.db.execute('SELECT * FROM p5_options WHERE id=?',(ident,)).fetchone()
        if r and decision=='approve' and not self.db.execute('SELECT 1 FROM p2_decisions WHERE proposal_id=?',(ident,)).fetchone():
            p=self.get_proposal(ident)
            if r['context']!=self.context(p['project_id']):raise Conflict('Design or measurements changed; regenerate before approval')
        return super().decide(ident,decision,confirmed)
    def rollback(self,pid,vid,confirmed):
        with self.transaction():
            result=super().rollback(pid,vid,confirmed)
            self.db.execute("UPDATE p2_projects SET stage='interface_fit' WHERE project_id=?",(pid,))
        return result
    def promote(self,pid,vid,note,confirmed):
        ops=self.version(vid)['model']['operations']
        if ops and ops[0].get('handler')=='video-v1':raise IntegrityError('Video-derived reference geometry is not a production-qualified interface; complete the holder fit workflow first')
        return super().promote(pid,vid,note,confirmed)
    def verify(self):
        super().verify()
        for r in self.db.execute('SELECT model FROM p5_masters'):
            m=json.loads(r[0]);op=m['operations'][0]
            for h in op['assets'].values():self.asset(h)
            if digest(canonical(m).encode()) not in [x[0] for x in self.db.execute('SELECT model_hash FROM geometry_certificates')]:raise IntegrityError('Master certificate missing')
        return True

def worker(root,ident):
    s=ReleaseStore(root);out=ROOT/'work/phase5-jobs'/ident
    try:
        row=s.db.execute('SELECT * FROM p5_jobs WHERE id=?',(ident,)).fetchone()
        if not row or s.db.execute("UPDATE p5_jobs SET status='running' WHERE id=? AND status='queued'",(ident,)).rowcount!=1:return
        row=dict(row);payload=json.loads(row['request']);request=payload['input'];out.mkdir(parents=True,exist_ok=True);d=s.materialize(row,out);(out/'request.json').write_text(canonical(d));s.close();s=None
        with (out/'worker.log').open('w') as log:r=subprocess.run([sys.executable,str(Path(__file__).with_name('geometry.py')),str(out/'request.json'),str(out)],stdout=log,stderr=log,timeout=600,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
        s=ReleaseStore(root)
        if r.returncode:raise IntegrityError(json.loads((out/'failure.json').read_text())['error'] if (out/'failure.json').exists() else 'Geometry worker failed; saved work is unchanged')
        with s.transaction():
            if s.db.execute('SELECT status FROM p5_jobs WHERE id=?',(ident,)).fetchone()[0]!='running':return
            if row['project_id'] and payload['context']!=s.context(row['project_id']):raise Conflict('Design changed during generation')
            model=s.ingest_release(out,row['base_version'])
            if request['kind']=='master':
                mid=uid();s.db.execute('INSERT INTO p5_masters VALUES(?,?,?,?,?,?)',(mid,request['name'].strip(),request['master_kind'],canonical(request['definition']),canonical(model),now()));result={'master':mid}
            else:
                pid=row['project_id'];coupon=request.get('stage')=='footprint';summary='Minimum container footprint for physical fit testing' if coupon else 'Insert layout with preserved container boundary' if request['kind']=='insert' else 'Printable sections with reviewed alignment joints; assembled strength requires physical testing'
                option=s.proposal(pid,row['base_version'],'fit_coupon' if coupon else 'release',model,summary);s.db.execute('INSERT INTO p5_options VALUES(?,?,?)',(option,payload['context'],canonical(request)));result={'option':option}
                if request['kind']=='split':s.db.execute('INSERT OR IGNORE INTO p5_projects VALUES(?,?,?)',(pid,None,now()))
            s.db.execute("UPDATE p5_jobs SET status='ready',result=? WHERE id=?",(canonical(result),ident))
    except Exception as e:
        if s is None:s=ReleaseStore(root)
        s.db.execute("UPDATE p5_jobs SET status='failed',error=? WHERE id=? AND status!='cancelled'",(str(e)[:1000],ident))
    finally:
        if s:s.close()
def start(root,ident):threading.Thread(target=worker,args=(root,ident),daemon=True).start()
