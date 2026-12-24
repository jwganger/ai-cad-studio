from __future__ import annotations
import contextlib, hashlib, json, math, os, sqlite3, uuid
from datetime import datetime, timezone
from pathlib import Path

class IntegrityError(ValueError): pass
class Conflict(IntegrityError): pass

def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(',', ':'), allow_nan=False)

def digest(data): return hashlib.sha256(data).hexdigest()
def uid(): return uuid.uuid4().hex
def now(): return datetime.now(timezone.utc).isoformat()
def confirmed(value):
    if value is not True: raise IntegrityError('Explicit owner confirmation is required')

SCHEMA = '''
PRAGMA foreign_keys=ON;
CREATE TABLE IF NOT EXISTS meta(key TEXT PRIMARY KEY,value TEXT NOT NULL);
INSERT OR IGNORE INTO meta VALUES('schema','1');
CREATE TABLE IF NOT EXISTS assets(hash TEXT PRIMARY KEY CHECK(length(hash)=64),size INTEGER NOT NULL CHECK(size>=0));
CREATE TABLE IF NOT EXISTS projects(id TEXT PRIMARY KEY,name TEXT NOT NULL,folder_name TEXT NOT NULL,reference INTEGER NOT NULL,head TEXT,created TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS versions(id TEXT PRIMARY KEY,project_id TEXT NOT NULL REFERENCES projects(id),parent_id TEXT REFERENCES versions(id),model TEXT NOT NULL,created TEXT NOT NULL,note TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS version_assets(version_id TEXT NOT NULL REFERENCES versions(id),asset_hash TEXT NOT NULL REFERENCES assets(hash),PRIMARY KEY(version_id,asset_hash));
CREATE TABLE IF NOT EXISTS library(id TEXT PRIMARY KEY,project_id TEXT NOT NULL REFERENCES projects(id),source_hash TEXT NOT NULL REFERENCES assets(hash),source_name TEXT NOT NULL,source_format TEXT NOT NULL,classification TEXT NOT NULL,provenance TEXT NOT NULL,created TEXT NOT NULL,UNIQUE(provenance,source_hash));
CREATE TABLE IF NOT EXISTS reviews(library_id TEXT PRIMARY KEY REFERENCES library(id),status TEXT NOT NULL CHECK(status IN ('pending','reviewed')),note TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS standards(id TEXT PRIMARY KEY,family TEXT NOT NULL,category TEXT NOT NULL,revision INTEGER NOT NULL,definition TEXT NOT NULL,previous_id TEXT REFERENCES standards(id),created TEXT NOT NULL,UNIQUE(family,revision));
CREATE TABLE IF NOT EXISTS standard_assets(standard_id TEXT NOT NULL REFERENCES standards(id),asset_hash TEXT NOT NULL REFERENCES assets(hash),PRIMARY KEY(standard_id,asset_hash));
CREATE TABLE IF NOT EXISTS confirmations(standard_id TEXT PRIMARY KEY REFERENCES standards(id),created TEXT NOT NULL,note TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS bindings(project_id TEXT NOT NULL REFERENCES projects(id),slot TEXT NOT NULL,standard_id TEXT NOT NULL REFERENCES standards(id),override_definition TEXT,override_reason TEXT,PRIMARY KEY(project_id,slot));
CREATE TABLE IF NOT EXISTS version_bindings(version_id TEXT NOT NULL REFERENCES versions(id),slot TEXT NOT NULL,standard_id TEXT NOT NULL REFERENCES standards(id),override_definition TEXT,override_reason TEXT,PRIMARY KEY(version_id,slot));
CREATE TABLE IF NOT EXISTS events(id TEXT PRIMARY KEY,project_id TEXT REFERENCES projects(id),kind TEXT NOT NULL,version_id TEXT REFERENCES versions(id),payload TEXT NOT NULL,created TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS milestones(id TEXT PRIMARY KEY,project_id TEXT NOT NULL REFERENCES projects(id),version_id TEXT NOT NULL REFERENCES versions(id),label TEXT NOT NULL,created TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS pins(version_id TEXT PRIMARY KEY REFERENCES versions(id),created TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS backup_runs(id TEXT PRIMARY KEY,started TEXT NOT NULL,finished TEXT,status TEXT NOT NULL,path TEXT,error TEXT,remote_key TEXT);
CREATE TABLE IF NOT EXISTS geometry_certificates(model_hash TEXT PRIMARY KEY,payload TEXT NOT NULL);
CREATE TRIGGER IF NOT EXISTS immutable_reference_head BEFORE UPDATE OF head ON projects WHEN OLD.reference=1 AND OLD.head IS NOT NULL BEGIN SELECT RAISE(ABORT,'reference baseline is immutable; branch first'); END;
CREATE TRIGGER IF NOT EXISTS immutable_reference_flag BEFORE UPDATE OF reference ON projects BEGIN SELECT RAISE(ABORT,'reference state is immutable'); END;
CREATE TRIGGER IF NOT EXISTS valid_project_head BEFORE UPDATE OF head ON projects WHEN NEW.head IS NOT NULL AND NOT EXISTS(SELECT 1 FROM versions WHERE id=NEW.head AND project_id=NEW.id) BEGIN SELECT RAISE(ABORT,'head must belong to project'); END;
'''

IMMUTABLE=('assets','versions','version_assets','version_bindings','library','standards','standard_assets','confirmations','events','milestones','geometry_certificates')

class Store:
    def __init__(self, root):
        self.root=Path(root).resolve()
        from .lease import Lease
        self.lease=Lease(self.root)
        from .backup import recover_restore
        recover_restore(self.root)
        self.root.mkdir(parents=True,exist_ok=True)
        self.blobs=self.root/'assets';self.blobs.mkdir(exist_ok=True)
        self.db=sqlite3.connect(self.root/'record.sqlite',timeout=20,isolation_level=None)
        self.db.row_factory=sqlite3.Row
        self.db.execute('PRAGMA journal_mode=WAL');self.db.execute('PRAGMA synchronous=FULL')
        self.db.executescript(SCHEMA)
        if self.db.execute("SELECT value FROM meta WHERE key='schema'").fetchone()[0]!='1':raise IntegrityError('Unsupported schema')
        for table in IMMUTABLE:
            for verb in ('UPDATE','DELETE'):
                self.db.execute(f"CREATE TRIGGER IF NOT EXISTS immutable_{table}_{verb} BEFORE {verb} ON {table} BEGIN SELECT RAISE(ABORT,'immutable record'); END")

    def close(self,keep_lease=False):
        self.db.close()
        if not keep_lease:self.lease.close()
    @contextlib.contextmanager
    def transaction(self):
        self.db.execute('BEGIN IMMEDIATE')
        try:
            yield
            self.db.execute('COMMIT')
        except BaseException:
            self.db.execute('ROLLBACK');raise

    def asset_path(self,h):
        if len(h)!=64 or any(c not in '0123456789abcdef' for c in h):raise IntegrityError('Invalid asset hash')
        return self.blobs/h[:2]/h

    def put(self,data:bytes):
        h=digest(data);p=self.asset_path(h);p.parent.mkdir(exist_ok=True)
        # Exclusive creation cannot overwrite any accepted content. Unreferenced blobs are harmless.
        try:
            with p.open('xb') as f:f.write(data);f.flush();os.fsync(f.fileno())
        except FileExistsError: pass
        if p.read_bytes()!=data:raise IntegrityError('Asset collision or interrupted asset write')
        self.db.execute('INSERT OR IGNORE INTO assets VALUES(?,?)',(h,len(data)))
        return h

    def asset(self,h):
        row=self.db.execute('SELECT size FROM assets WHERE hash=?',(h,)).fetchone()
        if not row:raise IntegrityError('Unknown asset')
        try:data=self.asset_path(h).read_bytes()
        except OSError as exc:raise IntegrityError('Missing asset') from exc
        if len(data)!=row[0] or digest(data)!=h:raise IntegrityError('Corrupt asset')
        return data

    def project(self,pid):
        r=self.db.execute('SELECT * FROM projects WHERE id=?',(pid,)).fetchone()
        if not r:raise IntegrityError('Unknown project')
        return dict(r)

    def version(self,vid):
        r=self.db.execute('SELECT * FROM versions WHERE id=?',(vid,)).fetchone()
        if not r:raise IntegrityError('Unknown version')
        r=dict(r);r['model']=json.loads(r['model']);return r

    def event(self,pid,kind,vid,payload):
        eid=uid();self.db.execute('INSERT INTO events VALUES(?,?,?,?,?,?)',(eid,pid,kind,vid,canonical(payload),now()));return eid

    def create_project(self,name,reference=False):
        name=name.strip()
        if not name:raise IntegrityError('Project name is required')
        pid=uid()
        with self.transaction():
            self.db.execute('INSERT INTO projects VALUES(?,?,?,?,?,?)',(pid,name,name,reference,None,now()))
            self.event(pid,'created',None,{'name':name})
        return pid

    @staticmethod
    def rigid(t):
        if not isinstance(t,list) or len(t)!=16 or any(type(v) not in (int,float) or not math.isfinite(v) for v in t):raise IntegrityError('Invalid transform')
        if t[12:]!=[0,0,0,1]:raise IntegrityError('Invalid affine transform')
        r=[t[0:3],t[4:7],t[8:11]]
        for i in range(3):
            for j in range(3):
                if abs(sum(r[i][k]*r[j][k] for k in range(3))-(i==j))>1e-9:raise IntegrityError('Scaling/shearing locked geometry is forbidden')
        det=r[0][0]*(r[1][1]*r[2][2]-r[1][2]*r[2][1])-r[0][1]*(r[1][0]*r[2][2]-r[1][2]*r[2][0])+r[0][2]*(r[1][0]*r[2][1]-r[1][1]*r[2][0])
        if abs(det-1)>1e-9:raise IntegrityError('Reflected geometry is forbidden')

    def validate_model(self,pid,model,saved_version=None):
        if set(model)!={'schema','units','components','operations','geometry_status','last_valid_stl'} or model['schema']!=1 or model['units'] not in ('mm','unknown'):raise IntegrityError('Unsupported source schema/units')
        certificate=self.db.execute('SELECT payload FROM geometry_certificates WHERE model_hash=?',(digest(canonical(model).encode()),)).fetchone()
        certified=certificate is not None
        if model['operations']!=[] and not certified:raise IntegrityError('Geometry operations require the Phase 2 trusted worker')
        if model['geometry_status'] not in ('reference','not_evaluated','validated'):raise IntegrityError('Invalid geometry status')
        # Phase 1 cannot certify new geometry. Imported validation evidence is metadata, not authority.
        if model['geometry_status']=='validated' and not certified:raise IntegrityError('No trusted geometry certificate for this model')
        hashes=set();slots={}
        for c in model['components']:
            if set(c)!={'id','asset','transform','standard_version'} or not isinstance(c['id'],str) or not c['id'] or c['id'] in slots:raise IntegrityError('Invalid/duplicate component')
            self.rigid(c['transform']);self.asset(c['asset']);hashes.add(c['asset']);slots[c['id']]=c
        bindings=list(self.db.execute('SELECT * FROM version_bindings WHERE version_id=?',(saved_version,))) if saved_version else list(self.db.execute('SELECT * FROM bindings WHERE project_id=?',(pid,)))
        if bindings and model['units']!='mm':raise IntegrityError('Resolve source units before binding dimensional standards')
        for binding in bindings:
            c=slots.get(binding['slot'])
            d=json.loads(binding['override_definition'] or self.db.execute('SELECT definition FROM standards WHERE id=?',(binding['standard_id'],)).fetchone()[0])
            if not c or c['asset']!=d['geometry_asset'] or c['standard_version']!=binding['standard_id']:raise IntegrityError('Protected standard cannot drift or disappear')
        for c in slots.values():
            if c['standard_version'] and not any(b['slot']==c['id'] and b['standard_id']==c['standard_version'] for b in bindings):raise IntegrityError('Unbound standard claim')
        stl=model['last_valid_stl']
        if stl is not None:
            if not certified:raise IntegrityError('Validated STL requires the Phase 2 trusted geometry worker')
            self.asset(stl);hashes.add(stl)
        if certified:
            for h in json.loads(certificate[0])['assets']:self.asset(h);hashes.add(h)
        return hashes

    def _version(self,pid,parent,model,note):
        hashes=self.validate_model(pid,model);vid=uid()
        self.db.execute('INSERT INTO versions VALUES(?,?,?,?,?,?)',(vid,pid,parent,canonical(model),now(),note))
        self.db.executemany('INSERT INTO version_assets VALUES(?,?)',[(vid,h) for h in sorted(hashes)])
        self.db.execute('INSERT INTO version_bindings SELECT ?,slot,standard_id,override_definition,override_reason FROM bindings WHERE project_id=?',(vid,pid))
        self.db.execute('UPDATE projects SET head=? WHERE id=?',(vid,pid));self.event(pid,'checkpoint',vid,{'note':note})
        return vid

    def checkpoint(self,pid,expected_head,model,note='Saved checkpoint'):
        with self.transaction():
            p=self.project(pid)
            if p['reference'] and p['head']:raise IntegrityError('Branch the reference baseline first')
            if p['head']!=expected_head:raise Conflict('Project changed; reload before saving')
            return self._version(pid,expected_head,model,note)

    def import_file(self,path,expected_hash=None,classification=None):
        path=Path(path).resolve();data=path.read_bytes();h=digest(data)
        if expected_hash and h!=expected_hash:raise IntegrityError('Source changed since inventory')
        ext=path.suffix.lower();fmt=ext.lstrip('.') or 'unknown'
        # No format gets automatic physical approval or editable-history claims.
        default={'.stl':'mesh_reference','.3mf':'mesh_reference','.f3d':'native_archive','.step':'editable_candidate','.stp':'editable_candidate'}.get(ext,'reference_only')
        if classification not in (None,default,'reference_only','requires_reconstruction'):raise IntegrityError('Unverified import classification')
        with self.transaction():
            old=self.db.execute('SELECT id,project_id FROM library WHERE provenance=? AND source_hash=?',(str(path),h)).fetchone()
            if old:return dict(old)
            self.put(data);pid=uid();lid=uid()
            self.db.execute('INSERT INTO projects VALUES(?,?,?,?,?,?)',(pid,path.stem,path.stem,1,None,now()))
            self._version(pid,None,model_for(h,'unknown'),'Preserved original source; pending review')
            self.db.execute('INSERT INTO library VALUES(?,?,?,?,?,?,?,?)',(lid,pid,h,path.name,fmt,classification or default,str(path),now()))
            self.db.execute("INSERT INTO reviews VALUES(?,'pending','')",(lid,))
            self.event(pid,'imported',None,{'source_hash':h,'source_name':path.name})
        if digest(path.read_bytes())!=h:raise IntegrityError('Source changed during import; preserved copy kept for review')
        return {'id':lid,'project_id':pid}

    def branch(self,vid,name,note=''):
        source=self.version(vid);name=name.strip()
        if not name:raise IntegrityError('Project name is required')
        with self.transaction():
            pid=uid();self.db.execute('INSERT INTO projects VALUES(?,?,?,?,?,?)',(pid,name,name,0,None,now()))
            # Bind exactly the standard versions recorded by this saved version, never latest globals.
            for c in source['model']['components']:
                if c['standard_version']:
                    b=self.db.execute('SELECT * FROM version_bindings WHERE version_id=? AND slot=?',(vid,c['id'])).fetchone()
                    if not b or b['standard_id']!=c['standard_version']:raise IntegrityError('Historical binding cannot be resolved safely')
                    self.db.execute('INSERT INTO bindings VALUES(?,?,?,?,?)',(pid,b['slot'],b['standard_id'],b['override_definition'],b['override_reason']))
            self._version(pid,vid,source['model'],note or 'Branched from saved version')
            self.event(pid,'branched',self.project(pid)['head'],{'parent_version':vid,'note':note})
        return pid

    def rollback(self,pid,vid,owner_confirmed=False):
        confirmed(owner_confirmed)
        with self.transaction():
            p=self.project(pid);v=self.version(vid)
            if p['reference'] or v['project_id']!=pid:raise IntegrityError('Cannot rollback this project to that version')
            self.db.execute('DELETE FROM bindings WHERE project_id=?',(pid,))
            self.db.execute('INSERT INTO bindings SELECT ?,slot,standard_id,override_definition,override_reason FROM version_bindings WHERE version_id=?',(pid,vid))
            self.validate_model(pid,v['model'])
            self.db.execute('UPDATE projects SET head=? WHERE id=?',(vid,pid));self.event(pid,'rollback',vid,{'previous_head':p['head']})

    def rename(self,pid,name,rename_managed_folder=False,owner_confirmed=False):
        if not name.strip():raise IntegrityError('Project name is required')
        if rename_managed_folder:confirmed(owner_confirmed)
        with self.transaction():
            p=self.project(pid)
            self.db.execute('UPDATE projects SET name=?,folder_name=? WHERE id=?',(name.strip(),name.strip() if rename_managed_folder else p['folder_name'],pid))
            self.event(pid,'renamed',p['head'],{'name':name.strip(),'folder_rename':rename_managed_folder})

    def milestone(self,pid,label):
        if not label.strip():raise IntegrityError('Milestone label is required')
        with self.transaction():
            p=self.project(pid)
            if not p['head']:raise IntegrityError('Save a checkpoint first')
            self.db.execute('INSERT INTO milestones VALUES(?,?,?,?,?)',(uid(),pid,p['head'],label,now()))

    def pin(self,vid):
        self.version(vid);self.db.execute('INSERT OR IGNORE INTO pins VALUES(?,?)',(vid,now()))

    def annotate_log(self,event_id,note):
        r=self.db.execute('SELECT project_id,version_id FROM events WHERE id=?',(event_id,)).fetchone()
        if not r:raise IntegrityError('Unknown log entry')
        return self.event(r[0],'log_annotation',r[1],{'event_id':event_id,'note':note})

    def review(self,lid,note,owner_confirmed=False):
        confirmed(owner_confirmed)
        with self.transaction():
            r=self.db.execute('SELECT project_id FROM library WHERE id=?',(lid,)).fetchone()
            if not r:raise IntegrityError('Unknown library item')
            self.db.execute("UPDATE reviews SET status='reviewed',note=? WHERE library_id=?",(note,lid));self.event(r[0],'reviewed',None,{'note':note})

    def standard_candidate(self,family,category,geometry_asset,parameters,provenance,previous=None):
        self.asset(geometry_asset)
        if not family.strip() or not category.strip() or not provenance:raise IntegrityError('Standard provenance/name/category required')
        definition={'geometry_asset':geometry_asset,'parameters':parameters,'units':'mm','provenance':provenance}
        canonical(definition)
        with self.transaction():
            rev=self.db.execute('SELECT COALESCE(MAX(revision),0)+1 FROM standards WHERE family=?',(family,)).fetchone()[0]
            if previous and not self.db.execute('SELECT 1 FROM standards WHERE id=? AND family=?',(previous,family)).fetchone():raise IntegrityError('Invalid previous standard')
            sid=uid();self.db.execute('INSERT INTO standards VALUES(?,?,?,?,?,?,?)',(sid,family,category,rev,canonical(definition),previous,now()))
            self.db.execute('INSERT INTO standard_assets VALUES(?,?)',(sid,geometry_asset))
        return sid

    def confirm_standard(self,sid,note,owner_confirmed=False):
        confirmed(owner_confirmed)
        if not note.strip():raise IntegrityError('Confirmation evidence is required')
        self.db.execute('INSERT INTO confirmations VALUES(?,?,?)',(sid,now(),note))

    def bind_standard(self,pid,slot,sid,expected_head,override=None,reason=None,owner_confirmed=False):
        # Binding/migration creates a new immutable project checkpoint. Never mutates global standard.
        confirmed(owner_confirmed)
        with self.transaction():
            p=self.project(pid)
            if p['reference'] or not p['head'] or p['head']!=expected_head:raise Conflict('Branch/reload project before binding')
            r=self.db.execute('SELECT definition FROM standards WHERE id=?',(sid,)).fetchone()
            if not r or not self.db.execute('SELECT 1 FROM confirmations WHERE standard_id=?',(sid,)).fetchone():raise IntegrityError('Owner-confirmed standard required')
            if override is not None:
                if not reason or set(override)!=set(json.loads(r[0])):raise IntegrityError('Labelled complete project-only override required')
                self.asset(override['geometry_asset']);canonical(override)
            d=override or json.loads(r[0]);m=self.version(p['head'])['model'];found=False
            for c in m['components']:
                if c['id']==slot:c['asset']=d['geometry_asset'];c['standard_version']=sid;found=True
            if not found:raise IntegrityError('Unknown component')
            self.db.execute('INSERT OR REPLACE INTO bindings VALUES(?,?,?,?,?)',(pid,slot,sid,canonical(override) if override else None,reason))
            return self._version(pid,p['head'],m,'Project-only override: '+reason if override else 'Bound explicit standard version')

    def list_library(self):return [dict(r) for r in self.db.execute('SELECT l.*,p.name,r.status AS review_status FROM library l JOIN projects p ON p.id=l.project_id JOIN reviews r ON r.library_id=l.id ORDER BY p.name')]
    def list_projects(self):return [dict(r) for r in self.db.execute('SELECT * FROM projects ORDER BY created')]
    def search_standards(self,query=''):return [dict(r) for r in self.db.execute('SELECT s.*,c.created AS confirmed_at FROM standards s LEFT JOIN confirmations c ON c.standard_id=s.id WHERE s.family LIKE ? OR s.category LIKE ? ORDER BY s.family,s.revision',('%'+query+'%','%'+query+'%'))]
    def history(self,pid):return [dict(r) for r in self.db.execute('SELECT * FROM events WHERE project_id=? ORDER BY created,id',(pid,))]
    def verify(self):
        if self.db.execute('PRAGMA integrity_check').fetchone()[0]!='ok' or self.db.execute('PRAGMA foreign_key_check').fetchall():raise IntegrityError('Database integrity failure')
        for r in self.db.execute('SELECT hash FROM assets'):self.asset(r[0])
        for r in self.db.execute('SELECT id,head FROM projects WHERE head IS NOT NULL'):
            if self.version(r['head'])['project_id']!=r['id']:raise IntegrityError('Project head belongs to another project')
        for r in self.db.execute('SELECT id,project_id,model FROM versions'):
            hashes=self.validate_model(r['project_id'],json.loads(r['model']),r['id'])
            stored={v[0] for v in self.db.execute('SELECT asset_hash FROM version_assets WHERE version_id=?',(r['id'],))}
            if stored!=hashes:raise IntegrityError('Version asset dependencies do not match model')
        return True

IDENTITY=[1,0,0,0,0,1,0,0,0,0,1,0,0,0,0,1]
def model_for(asset,units='mm'):
    return {'schema':1,'units':units,'components':[{'id':'body','asset':asset,'transform':IDENTITY.copy(),'standard_version':None}],'operations':[],'geometry_status':'reference','last_valid_stl':None}
