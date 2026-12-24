from __future__ import annotations
import json, os, re, shutil, sqlite3, tempfile
from pathlib import Path, PurePosixPath
from datetime import datetime, timezone, timedelta
from .store import Store, IntegrityError, canonical, digest, uid, now, confirmed

def write_file(path,data):
    path.parent.mkdir(parents=True,exist_ok=True)
    with path.open('xb') as f:f.write(data);f.flush();os.fsync(f.fileno())

def safe_name(name):
    return (re.sub(r'[^\w .-]','_',name).strip(' .') or 'Unnamed')[:90]

def inspect_snapshot(path):
    path=Path(path).resolve()
    try:
        raw=(path/'manifest.json').read_bytes();m=json.loads(raw)
        if m['schema']!=1 or not m['complete'] or m['id']!=path.name:raise IntegrityError('Incomplete snapshot')
        if (path/'COMPLETE').read_text()!=digest(raw):raise IntegrityError('Snapshot completion marker mismatch')
        if 'System/record.sqlite' not in m['files']:raise IntegrityError('Missing database')
        for name,entry in m['files'].items():
            p=PurePosixPath(name)
            if p.is_absolute() or '..' in p.parts or '\\' in name or ':' in name:raise IntegrityError('Unsafe snapshot path')
            f=path.joinpath(*p.parts)
            if not f.resolve().is_relative_to(path) or f.is_symlink():raise IntegrityError('Unsafe snapshot link')
            data=f.read_bytes()
            if len(data)!=entry['size'] or digest(data)!=entry['sha256']:raise IntegrityError('Snapshot content missing or corrupt: '+name)
        con=sqlite3.connect((path/'System/record.sqlite').as_uri()+'?mode=ro',uri=True)
        try:
            if con.execute('PRAGMA integrity_check').fetchone()[0]!='ok' or con.execute('PRAGMA foreign_key_check').fetchall():raise IntegrityError('Snapshot database invalid')
            if con.execute("SELECT value FROM meta WHERE key='schema'").fetchone()[0]!='1':raise IntegrityError('Unsupported snapshot schema')
            for h,size in con.execute('SELECT hash,size FROM assets'):
                name=f'Assets/{h[:2]}/{h}'
                if name not in m['files'] or m['files'][name]['sha256']!=h or m['files'][name]['size']!=size:raise IntegrityError('Snapshot dependency missing')
        finally:con.close()
        return m
    except (OSError,KeyError,ValueError,sqlite3.Error) as exc:
        if isinstance(exc,IntegrityError):raise
        raise IntegrityError('Invalid snapshot: '+str(exc)) from exc

class Backups:
    def __init__(self,store:Store,root):
        self.store=store;self.root=Path(root).resolve()
        if self.root==store.root or self.root.is_relative_to(store.root):raise IntegrityError('Backups must be outside the live store')
        self.root.mkdir(parents=True,exist_ok=True)

    def create(self,fault=None):
        sid=datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')+'-'+uid()
        stage=self.root/('.staging-'+sid);dest=self.root/sid
        self.store.db.execute('INSERT INTO backup_runs VALUES(?,?,NULL,?,NULL,NULL,NULL)',(sid,now(),'creating'))
        try:
            self.store.verify();stage.mkdir()
            (stage/'System').mkdir()
            source=sqlite3.connect(self.store.root/'record.sqlite');target=sqlite3.connect(stage/'System/record.sqlite')
            try:source.backup(target)
            finally:target.close();source.close()
            if fault:fault('after_database')
            con=sqlite3.connect(stage/'System/record.sqlite');con.row_factory=sqlite3.Row
            try:
                # Snapshot asset set is read from the saved database, never the changing live DB.
                for row in con.execute('SELECT hash FROM assets'):
                    h=row[0];write_file(stage/'Assets'/h[:2]/h,self.store.asset(h))
                for p in con.execute('SELECT * FROM projects'):
                    folder=stage/'Projects'/(safe_name(p['folder_name'])+'--'+p['id'])
                    record=dict(p)
                    record['versions']=[dict(v) for v in con.execute('SELECT * FROM versions WHERE project_id=?',(p['id'],))]
                    record['history']=[dict(e) for e in con.execute('SELECT * FROM events WHERE project_id=?',(p['id'],))]
                    write_file(folder/'record.json',canonical(record).encode())
                write_file(stage/'Library/standards.json',canonical([dict(r) for r in con.execute('SELECT * FROM standards')]).encode())
                write_file(stage/'Library/catalog.json',canonical([dict(r) for r in con.execute('SELECT * FROM library')]).encode())
            finally:con.close()
            files={str(p.relative_to(stage)).replace('\\','/'):{'sha256':digest(p.read_bytes()),'size':p.stat().st_size} for p in sorted(stage.rglob('*')) if p.is_file()}
            manifest={'schema':1,'id':sid,'created':now(),'complete':True,'files':files}
            raw=canonical(manifest).encode();write_file(stage/'manifest.json',raw)
            if fault:fault('before_complete')
            write_file(stage/'COMPLETE',digest(raw).encode())
            os.rename(stage,dest) # never replace a previous snapshot
            inspect_snapshot(dest)
            self.store.db.execute('UPDATE backup_runs SET finished=?,status=?,path=? WHERE id=?',(now(),'local_verified',str(dest),sid))
            return dest
        except BaseException as exc:
            self.store.db.execute('UPDATE backup_runs SET finished=?,status=?,error=? WHERE id=?',(now(),'failed',str(exc),sid))
            raise

    def due(self,at=None):
        at=at or datetime.now(timezone.utc)
        row=self.store.db.execute("SELECT MAX(finished) FROM backup_runs WHERE status IN ('local_verified','sync_pending','remote_verified','sync_error')").fetchone()
        return not row[0] or datetime.fromisoformat(row[0]).date()<at.date()

    def run_daily(self,provider=None,at=None):
        if not self.due(at):return None
        path=self.create()
        if provider:self.publish(path,provider)
        return path

    def publish(self,path,provider):
        path=Path(path);m=inspect_snapshot(path);sid=m['id'];prefix='Backups/'+sid
        self.store.db.execute('UPDATE backup_runs SET status=?,remote_key=?,error=NULL WHERE id=?',('sync_pending',prefix,sid))
        try:
            names=list(m['files'])+['manifest.json','COMPLETE']
            for name in names:provider.put(prefix+'/'+name,(path/name).read_bytes())
            # Compare each downloaded byte stream to the local verified snapshot, not provider assertions.
            for name in names:
                if digest(provider.get(prefix+'/'+name))!=digest((path/name).read_bytes()):raise IntegrityError('Remote readback mismatch: '+name)
            self.store.db.execute('UPDATE backup_runs SET status=?,finished=?,error=NULL WHERE id=?',('remote_verified',now(),sid))
        except Exception as exc:
            self.store.db.execute('UPDATE backup_runs SET status=?,error=? WHERE id=?',('sync_error',str(exc),sid));raise

    def fetch_remote(self,sid,provider,destination):
        # Caller chooses an exact snapshot, never latest mutable working files.
        if not re.fullmatch(r'[0-9]{8}T[0-9]{6}Z-[a-f0-9]{32}',sid):raise IntegrityError('Invalid snapshot id')
        destination=Path(destination).resolve();target=destination/sid
        if target.exists():raise IntegrityError('Download target already exists')
        prefix='Backups/'+sid;raw=provider.get(prefix+'/manifest.json');m=json.loads(raw)
        if m.get('id')!=sid:raise IntegrityError('Remote manifest id mismatch')
        target.mkdir(parents=True)
        for name in list(m['files'])+['manifest.json','COMPLETE']:
            parts=PurePosixPath(name)
            if parts.is_absolute() or '..' in parts.parts or '\\' in name or ':' in name:raise IntegrityError('Unsafe remote path')
            p=target.joinpath(*parts.parts)
            if not p.resolve().is_relative_to(target):raise IntegrityError('Unsafe remote path')
            write_file(p,raw if name=='manifest.json' else provider.get(prefix+'/'+name))
        inspect_snapshot(target);return target

    def retention_candidates(self,at=None):
        # Plan only: provider deletion and local pruning are explicit. Never prune design history.
        at=at or datetime.now(timezone.utc);rows=self.store.db.execute("SELECT * FROM backup_runs WHERE status='remote_verified' ORDER BY finished DESC").fetchall()
        if len(rows)<2:return []
        return [dict(r) for r in rows[1:] if datetime.fromisoformat(r['finished'])<at-timedelta(days=30)]

    def prune(self,provider,at=None):
        latest=self.store.db.execute('SELECT status,path FROM backup_runs ORDER BY started DESC LIMIT 1').fetchone()
        if not latest or latest['status']!='remote_verified':return []
        inspect_snapshot(latest['path']);expired=[]
        for row in self.retention_candidates(at):
            p=Path(row['path']).resolve()
            if p.parent!=self.root or p.name!=row['id'] or p.is_symlink():raise IntegrityError('Unsafe retention target')
            provider.delete_snapshot(row['id'])
            shutil.rmtree(p) # verified exact child snapshot directory; never the store or backup root
            self.store.db.execute("UPDATE backup_runs SET status='expired' WHERE id=?",(row['id'],));expired.append(row['id'])
        return expired

    def status(self):return [dict(r) for r in self.store.db.execute('SELECT * FROM backup_runs ORDER BY started DESC')]

def restore_to_new(snapshot,destination,owner_confirmed=False):
    confirmed(owner_confirmed);inspect_snapshot(snapshot)
    snapshot=Path(snapshot);dest=Path(destination).resolve()
    if dest.exists():raise IntegrityError('Restore target exists; no data will be overwritten')
    stage=dest.parent/('.restore-'+uid());stage.mkdir(parents=True)
    try:
        shutil.copy2(snapshot/'System/record.sqlite',stage/'record.sqlite')
        if (snapshot/'Assets').exists():shutil.copytree(snapshot/'Assets',stage/'assets')
        else:(stage/'assets').mkdir()
        restored=Store(stage)
        try:restored.verify()
        finally:restored.close()
        os.rename(stage,dest)
    except BaseException:raise # retain failed staging for diagnosis; never replace a live store
    return dest

def restore_live(store,backups,snapshot,owner_confirmed=False):
    confirmed(owner_confirmed);inspect_snapshot(snapshot)
    # Safety checkpoint must succeed before any live data is replaced.
    safety=backups.create();root=store.root;candidate=root.parent/('restore-candidate-'+uid())
    restore_to_new(snapshot,candidate,True)
    previous=root.parent/('pre-restore-'+uid())
    journal=root.parent/('.restore-'+root.name+'.json')
    write_file(journal,canonical({'root':str(root),'candidate':str(candidate),'previous':str(previous),'confirmed':True}).encode())
    store.close(keep_lease=True)
    try:
        os.rename(root,previous)
        try:os.rename(candidate,root)
        except BaseException:os.rename(previous,root);raise
    except BaseException:raise
    finally:store.lease.close()
    journal.unlink()
    return {'root':str(root),'safety_snapshot':str(safety),'previous_store':str(previous)}

def recover_restore(root):
    """Recover a crash between directory renames before opening/creating any database."""
    root=Path(root).resolve();journal=root.parent/('.restore-'+root.name+'.json')
    if not journal.exists():return
    r=json.loads(journal.read_text());previous=Path(r['previous']).resolve();candidate=Path(r['candidate']).resolve()
    if r.get('confirmed') is not True or Path(r['root']).resolve()!=root or previous.parent!=root.parent or candidate.parent!=root.parent or not previous.name.startswith('pre-restore-') or not candidate.name.startswith('restore-candidate-'):raise IntegrityError('Invalid restore recovery journal')
    if not root.exists():
        if not previous.is_dir():raise IntegrityError('Restore interrupted; original store unavailable, manual recovery required')
        os.rename(previous,root) # restore previous accepted data, not an uncommitted candidate
    if not (root/'record.sqlite').is_file():raise IntegrityError('Recovery found no database')
    journal.unlink()

class BackupCountdown:
    """Clock-driven controller: expiration can ONLY create a backup."""
    def __init__(self,backups,clock):self.backups=backups;self.clock=clock;self.deadline=None;self.done=False
    def start(self):self.deadline=self.clock()+10;self.done=False
    def skip(self):self.deadline=None
    def tick(self):
        if self.deadline is not None and not self.done and self.clock()>=self.deadline:
            self.done=True;return self.backups.create()
        return None
