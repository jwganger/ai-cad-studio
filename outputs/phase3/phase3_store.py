"""Evidence is immutable; upload cursors and work queues are recoverable state."""
import sys,json,math,re
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'outputs/phase2'))
import safe_images
from records import DesignStore,IntegrityError,Conflict,canonical,digest,uid,now

SCHEMA='''
CREATE TABLE IF NOT EXISTS p3_uploads(id TEXT PRIMARY KEY,project_id TEXT NOT NULL REFERENCES projects(id),version_id TEXT NOT NULL REFERENCES versions(id),name TEXT NOT NULL,mime TEXT NOT NULL,total INTEGER NOT NULL,offset INTEGER NOT NULL DEFAULT 0,kind TEXT NOT NULL,region TEXT NOT NULL,stage TEXT,status TEXT NOT NULL,created TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS p3_chunks(upload_id TEXT NOT NULL REFERENCES p3_uploads(id),offset INTEGER NOT NULL,hash TEXT NOT NULL REFERENCES assets(hash),size INTEGER NOT NULL,PRIMARY KEY(upload_id,offset));
CREATE TABLE IF NOT EXISTS p3_captures(id TEXT PRIMARY KEY REFERENCES p3_uploads(id),project_id TEXT NOT NULL REFERENCES projects(id),version_id TEXT NOT NULL REFERENCES versions(id),asset TEXT NOT NULL REFERENCES assets(hash),created TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS p3_evidence(id TEXT PRIMARY KEY,capture_id TEXT NOT NULL REFERENCES p3_captures(id),kind TEXT NOT NULL,asset TEXT NOT NULL REFERENCES assets(hash),seconds REAL,created TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS p3_detach(capture_id TEXT PRIMARY KEY REFERENCES p3_captures(id),created TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS p3_measurements(id TEXT PRIMARY KEY,project_id TEXT NOT NULL REFERENCES projects(id),version_id TEXT NOT NULL REFERENCES versions(id),dimension TEXT NOT NULL,region TEXT NOT NULL,value_mm REAL NOT NULL,source TEXT NOT NULL,capture_id TEXT REFERENCES p3_captures(id),seconds REAL,note TEXT NOT NULL,confirmed INTEGER NOT NULL,created TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS p3_resolutions(id TEXT PRIMARY KEY,project_id TEXT NOT NULL REFERENCES projects(id),version_id TEXT NOT NULL REFERENCES versions(id),dimension TEXT NOT NULL,region TEXT NOT NULL,observations TEXT NOT NULL,selected_id TEXT NOT NULL REFERENCES p3_measurements(id),note TEXT NOT NULL,created TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS p3_work(id TEXT PRIMARY KEY,project_id TEXT NOT NULL REFERENCES projects(id),version_id TEXT NOT NULL REFERENCES versions(id),kind TEXT NOT NULL,input TEXT NOT NULL,status TEXT NOT NULL,result TEXT,error TEXT,created TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS p3_superseded(measurement_id TEXT PRIMARY KEY REFERENCES p3_measurements(id),work_id TEXT NOT NULL REFERENCES p3_work(id));
CREATE TABLE IF NOT EXISTS p3_guards(job_id TEXT PRIMARY KEY REFERENCES p2_jobs(id),project_id TEXT NOT NULL REFERENCES projects(id),version_id TEXT NOT NULL REFERENCES versions(id),fingerprint TEXT NOT NULL);
'''

from evidence_units import disagree

class CaptureStore(DesignStore):
    def __init__(self,root):
        super().__init__(root);self.db.executescript(SCHEMA)
        for table in ['p3_chunks','p3_captures','p3_evidence','p3_detach','p3_measurements','p3_resolutions','p3_guards','p3_superseded']:
            for verb in ['UPDATE','DELETE']:self.db.execute(f"CREATE TRIGGER IF NOT EXISTS immutable_{table}_{verb} BEFORE {verb} ON {table} BEGIN SELECT RAISE(ABORT,'immutable evidence'); END")
    def bound(self,pid,vid):
        if self.version(vid)['project_id']!=pid:raise IntegrityError('Evidence belongs to another project')
    def begin_upload(self,d):
        ident=d['id'];pid=d['project'];vid=d['version'];self.bound(pid,vid)
        if not re.fullmatch('[a-f0-9]{32}',ident):raise IntegrityError('Invalid recording identity')
        total=d['total'];mime=d['mime'].split(';')[0]
        if type(total)!=int or not 0<total<=100*1024*1024:raise IntegrityError('Recording must be between 1 byte and 100 MB')
        if mime not in ['video/mp4','video/webm','audio/mp4','audio/webm','audio/wav','audio/mpeg','video/quicktime','image/jpeg','image/png','image/webp','application/step','model/step','model/stl','application/pdf']:raise IntegrityError('Unsupported recording format')
        kind=d.get('kind','capture');region=d.get('region','unassigned');stage=d.get('stage')
        if kind not in ['capture','voice','feedback','tool']:raise IntegrityError('Invalid recording purpose')
        if stage and not self.db.execute('SELECT 1 FROM p2_stages WHERE id=? AND project_id=? AND base_version=?',(stage,pid,vid)).fetchone():raise IntegrityError('Feedback stage does not match project version')
        values=(ident,pid,vid,str(d.get('name','Recording'))[:120],mime,total,0,kind,str(region)[:100],stage,'uploading',now())
        prior=self.db.execute('SELECT * FROM p3_uploads WHERE id=?',(ident,)).fetchone()
        if prior:
            if tuple(prior[k] for k in ['project_id','version_id','mime','total','kind','region','stage'])!=(pid,vid,mime,total,kind,region,stage):raise Conflict('Recording identity already belongs to different inputs')
            return dict(prior)
        self.db.execute('INSERT INTO p3_uploads VALUES(?,?,?,?,?,?,?,?,?,?,?,?)',values)
        return self.upload(ident)
    def upload(self,ident):
        r=self.db.execute('SELECT * FROM p3_uploads WHERE id=?',(ident,)).fetchone()
        if not r:raise IntegrityError('Unknown upload')
        return dict(r)
    def chunk(self,ident,offset,raw):
        r=self.upload(ident)
        if not 0<len(raw)<=1024*1024 or type(offset)!=int or offset<0:raise IntegrityError('Invalid chunk')
        prior=self.db.execute('SELECT hash,size FROM p3_chunks WHERE upload_id=? AND offset=?',(ident,offset)).fetchone()
        if prior:
            if prior['hash']!=digest(raw) or prior['size']!=len(raw):raise Conflict('Retried chunk differs from stored evidence')
            return self.upload(ident)
        if r['status']!='uploading' or offset!=r['offset'] or offset+len(raw)>r['total']:raise Conflict('Resume at the server-confirmed offset')
        with self.transaction():
            h=self.put(raw);self.db.execute('INSERT INTO p3_chunks VALUES(?,?,?,?)',(ident,offset,h,len(raw)))
            self.db.execute('UPDATE p3_uploads SET offset=offset+? WHERE id=?',(len(raw),ident))
        return self.upload(ident)
    def finish(self,ident):
        r=self.upload(ident)
        existing=self.db.execute('SELECT * FROM p3_captures WHERE id=?',(ident,)).fetchone()
        if existing:return dict(existing)
        if r['offset']!=r['total']:raise IntegrityError('Recording is not safely uploaded yet')
        chunks=self.db.execute('SELECT * FROM p3_chunks WHERE upload_id=? ORDER BY offset',(ident,)).fetchall();parts=[];offset=0
        for c in chunks:
            if c['offset']!=offset:raise IntegrityError('Upload has a gap')
            parts.append(self.asset(c['hash']));offset+=c['size']
        if offset!=r['total']:raise IntegrityError('Recording size mismatch')
        raw=b''.join(parts)
        if r['mime'].startswith('image/'):
            try:safe_images.decode(raw,mime=r['mime'],operation='validate')
            except safe_images.ImageRejected as exc:raise IntegrityError(str(exc)) from exc
        with self.transaction():
            h=self.put(raw);self.db.execute('INSERT INTO p3_captures VALUES(?,?,?,?,?)',(ident,r['project_id'],r['version_id'],h,now()))
            self.db.execute("UPDATE p3_uploads SET status='saved' WHERE id=?",(ident,))
            self.event(r['project_id'],'recording_saved',r['version_id'],{'capture':ident,'asset':h,'kind':r['kind']})
        return dict(self.db.execute('SELECT * FROM p3_captures WHERE id=?',(ident,)).fetchone())
    def detach(self,ident):
        r=self.upload(ident)
        with self.transaction():
            self.db.execute('INSERT OR IGNORE INTO p3_detach VALUES(?,?)',(ident,now()))
            self.db.execute("UPDATE p3_work SET status='cancelled' WHERE json_extract(input,'$.capture')=? AND status IN ('queued','running')",(ident,))
            self.event(r['project_id'],'recording_detached',r['version_id'],{'capture':ident})
    def evidence(self,capture,kind,data,seconds=None):
        if self.db.execute('SELECT 1 FROM p3_detach WHERE capture_id=?',(capture,)).fetchone():raise Conflict('Recording was detached')
        ident=uid()
        with self.transaction():
            h=self.put(data);self.db.execute('INSERT INTO p3_evidence VALUES(?,?,?,?,?,?)',(ident,capture,kind,h,seconds,now()))
        return ident
    def measure(self,d):
        pid=d['project'];vid=d['version'];self.bound(pid,vid)
        if d.get('unit','mm')!='mm':raise IntegrityError('Convert to millimetres before saving')
        value=d['value_mm'];source=d.get('source','typed');dimension=d['dimension'].strip();region=d.get('region','unassigned').strip()
        if isinstance(value,bool) or not isinstance(value,(float,int)) or not math.isfinite(value) or not 0<value<=10000:raise IntegrityError('Enter a positive measurement in millimetres')
        if source not in ['typed','spoken','visual','inferred','web'] or not dimension or len(dimension)>100 or not region or len(region)>100:raise IntegrityError('Name the dimension and area')
        cid=d.get('capture');seconds=d.get('seconds')
        if cid:
            r=self.upload(cid)
            if (r['project_id'],r['version_id'])!=(pid,vid) or not self.db.execute('SELECT 1 FROM p3_captures WHERE id=?',(cid,)).fetchone():raise IntegrityError('Measurement evidence belongs to another design')
        if source=='spoken' and not cid:raise IntegrityError('Spoken measurements require recording provenance')
        if seconds is not None and (isinstance(seconds,bool) or not isinstance(seconds,(int,float)) or not math.isfinite(seconds) or seconds<0 or seconds>180):raise IntegrityError('Invalid evidence timestamp')
        ident=uid();confirmed=source in ('typed','spoken') and d.get('confirmed') is True
        if source=='typed' and not confirmed:raise IntegrityError('Confirm the measurement and region')
        self.db.execute('INSERT INTO p3_measurements VALUES(?,?,?,?,?,?,?,?,?,?,?,?)',(ident,pid,vid,dimension.lower(),region,value,source,cid,seconds,str(d.get('note',''))[:2000],int(confirmed),now()))
        return ident
    def supersede_unreviewed(self,capture,work,old_ids):
        job=self.db.execute("SELECT * FROM p3_work WHERE id=?",(work,)).fetchone()
        if not job or json.loads(job['input']).get('capture')!=capture:raise IntegrityError('Invalid analysis lineage')
        for ident in old_ids:
            row=self.db.execute('SELECT * FROM p3_measurements WHERE id=?',(ident,)).fetchone()
            if not row or row['capture_id']!=capture or row['confirmed'] or self.db.execute('SELECT 1 FROM p3_resolutions WHERE selected_id=?',(ident,)).fetchone():continue
            self.db.execute('INSERT OR IGNORE INTO p3_superseded VALUES(?,?)',(ident,work))
    def measurements(self,pid,vid):
        self.bound(pid,vid);rows=[dict(r) for r in self.db.execute('SELECT m.* FROM p3_measurements m WHERE project_id=? AND version_id=? AND NOT EXISTS(SELECT 1 FROM p3_detach d WHERE d.capture_id=m.capture_id) AND NOT EXISTS(SELECT 1 FROM p3_superseded x WHERE x.measurement_id=m.id) ORDER BY created,m.rowid',(pid,vid))]
        groups={}
        for r in rows:groups.setdefault((r['dimension'],r['region']),[]).append(r)
        result=[]
        for (dim,reg),observations in groups.items():
            ids=sorted(r['id'] for r in observations);manual=[r for r in observations if r['source'] in ['typed','spoken']]
            resolution=self.db.execute('SELECT * FROM p3_resolutions WHERE project_id=? AND version_id=? AND dimension=? AND region=? ORDER BY created DESC,rowid DESC LIMIT 1',(pid,vid,dim,reg)).fetchone()
            selected=None;blocked=False;reason=''
            if resolution and json.loads(resolution['observations'])==ids:selected=next(r for r in observations if r['id']==resolution['selected_id'])
            elif manual:
                blocked=any(not r['confirmed'] for r in manual) or disagree(r['value_mm'] for r in manual)
                reason='Confirm the spoken measurement and its area' if any(not r['confirmed'] for r in manual) else 'Manual measurements disagree'
                if not blocked:selected=manual[-1]
            else:
                rank={'visual':2,'inferred':1,'web':0};selected=max(observations,key=lambda r:rank[r['source']])
                # Reference evidence never becomes an approved CAD dimension.
                reason='Reference estimate; confirm a physical measurement before sizing'
            result.append({'dimension':dim,'region':reg,'observations':observations,'selected':selected,'blocked':blocked,'reason':reason if blocked or not manual else ''})
        return result
    def resolve(self,d):
        if d.get('confirmed') is not True or not str(d.get('note','')).strip():raise IntegrityError('Confirm the correct measurement and explain the choice')
        groups=self.measurements(d['project'],d['version']);group=next((g for g in groups if any(r['id']==d['selected'] for r in g['observations'])),None)
        if not group:raise IntegrityError('Unknown measurement')
        selected=next(r for r in group['observations'] if r['id']==d['selected'])
        if selected['source'] not in ['typed','spoken']:raise IntegrityError('Resolve with a physical measurement, not an estimate')
        self.db.execute('INSERT INTO p3_resolutions VALUES(?,?,?,?,?,?,?,?,?)',(uid(),d['project'],d['version'],group['dimension'],group['region'],canonical(sorted(r['id'] for r in group['observations'])),d['selected'],d['note'][:2000],now()))
    def fingerprint(self,pid,vid):return digest(canonical(self.measurements(pid,vid)).encode())
    def guard(self,pid,vid):
        if any(g['blocked'] for g in self.measurements(pid,vid)):raise Conflict('Resolve conflicting or unconfirmed measurements before changing geometry')
    def parse_intent(self,pid,base_version,selection,text):
        self.guard(pid,base_version);return super().parse_intent(pid,base_version,selection,text)
    def decide(self,proposal,decision,confirmed):
        prop=self.get_proposal(proposal)
        if decision=='approve':
            self.guard(prop['project_id'],prop['base_version'])
            guard=self.db.execute('SELECT g.* FROM p3_guards g JOIN p2_jobs j ON j.id=g.job_id WHERE j.result=?',(proposal,)).fetchone()
            if guard and guard['fingerprint']!=self.fingerprint(guard['project_id'],guard['version_id']):raise Conflict('Measurements changed after this proposal; generate a fresh preview')
        return super().decide(proposal,decision,confirmed)
    def work(self,pid,vid,kind,data,ident=None):
        self.bound(pid,vid);ident=ident or uid();payload=canonical(data)
        old=self.db.execute('SELECT * FROM p3_work WHERE id=?',(ident,)).fetchone()
        if old:
            if (old['project_id'],old['version_id'],old['kind'],old['input'])!=(pid,vid,kind,payload):raise Conflict('Work identity has different inputs')
            return ident
        self.db.execute('INSERT INTO p3_work VALUES(?,?,?,?,?,?,?,?,?)',(ident,pid,vid,kind,payload,'queued',None,None,now()))
        return ident
    def verify(self):
        result=super().verify()
        if self.db.execute('PRAGMA foreign_key_check').fetchone():raise IntegrityError('Evidence reference failure')
        for table in ['p3_uploads','p3_captures','p3_measurements','p3_resolutions','p3_work','p3_guards']:
            for r in self.db.execute('SELECT project_id,version_id FROM '+table):self.bound(r[0],r[1])
        for table,col in [('p3_chunks','hash'),('p3_captures','asset'),('p3_evidence','asset')]:
            for r in self.db.execute(f'SELECT {col} FROM {table}'):self.asset(r[0])
        return result
