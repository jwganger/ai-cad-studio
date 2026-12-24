"""Use the owner's existing OneDrive client; staging is never cloud proof."""
import os,shutil,zipfile,json
from pathlib import Path
from .store import IntegrityError,digest,uid,canonical
from .backup import inspect_snapshot,restore_to_new

def sync_root():
    root=Path(os.environ.get('OneDriveConsumer') or os.environ.get('OneDrive') or 'C:/Users/<user>/OneDrive')
    if not root.is_dir():raise IntegrityError('Existing OneDrive folder is unavailable')
    return root/'Automation Studio Codex'/'Projects'/'AI 3D Design System'/'Backups'

def stage(backups,snapshot,destination=None):
    snapshot=Path(snapshot);manifest=inspect_snapshot(snapshot);sid=manifest['id']
    try:
        dest=Path(destination) if destination else sync_root();dest.mkdir(parents=True,exist_ok=True)
        package=backups.root/(sid+'.zip');target=dest/package.name
        if not package.exists():
            temp=backups.root/('.package-'+uid())
            with zipfile.ZipFile(temp,'w',compression=zipfile.ZIP_DEFLATED,compresslevel=1) as z:
                for name in list(manifest['files'])+['manifest.json','COMPLETE']:
                    z.write(snapshot/name,sid+'/'+name)
            os.rename(temp,package)
        with zipfile.ZipFile(package) as z:
            if z.testzip():raise IntegrityError('Backup archive failed CRC verification')
            expected={sid+'/'+n for n in list(manifest['files'])+['manifest.json','COMPLETE']}
            if set(z.namelist())!=expected:raise IntegrityError('Archive record set mismatch')
            for name in expected:
                if digest(z.read(name))!=digest((snapshot/name[len(sid)+1:]).read_bytes()):raise IntegrityError('Archive content mismatch')
        checksum=digest(package.read_bytes())
        if target.exists():
            if digest(target.read_bytes())!=checksum:raise IntegrityError('Refusing to overwrite a different staged backup')
        else:
            partial=dest/('.pending-'+uid())
            with package.open('rb') as src,partial.open('xb') as dst:
                shutil.copyfileobj(src,dst);dst.flush();os.fsync(dst.fileno())
            if digest(partial.read_bytes())!=checksum:raise IntegrityError('OneDrive staging copy mismatch')
            os.rename(partial,target)
        receipt={'snapshot':sid,'archive':str(target),'sha256':checksum,'bytes':target.stat().st_size,'local_staging_verified':True,'cloud_verified':False,'transport':'existing OneDrive desktop client'}
        (backups.root/(sid+'.desktop-sync.json')).write_text(canonical(receipt))
        backups.store.db.execute('UPDATE backup_runs SET status=?,remote_key=?,error=NULL WHERE id=?',('sync_pending',str(target),sid))
        return receipt
    except Exception as exc:
        backups.store.db.execute('UPDATE backup_runs SET status=?,error=? WHERE id=?',('sync_error',str(exc),sid));raise

def daily(backups):
    snapshot=backups.run_daily()
    if not snapshot:
        rows=[r for r in backups.status() if r['path'] and Path(r['path']).is_dir() and r['status'] in ('local_verified','sync_pending','sync_error','remote_verified')]
        if not rows:return None
        if rows[0]['status']=='remote_verified':
            receipt=json.loads((backups.root/(rows[0]['id']+'.desktop-sync.json')).read_text());receipt['cloud_verified']=True;prune(backups);return receipt
        snapshot=Path(rows[0]['path'])
    return stage(backups,snapshot)

def prune(backups,destination=None,at=None):
    """Request desktop-synced deletion only after a newer cloud-verified recovery."""
    rows=backups.status()
    if not rows or rows[0]['status']!='remote_verified':return []
    inspect_snapshot(rows[0]['path']);dest=(Path(destination) if destination else sync_root()).resolve();removed=[]
    for row in backups.retention_candidates(at):
        original=Path(row['path']);snapshot=original.resolve();archive=dest/(row['id']+'.zip');local_archive=backups.root/archive.name
        if original.is_symlink() or snapshot.parent!=backups.root or snapshot.name!=row['id'] or archive.is_symlink() or archive.resolve().parent!=dest or local_archive.is_symlink():raise IntegrityError('Unsafe archive retention target')
        if row['remote_key']!=str(archive):raise IntegrityError('Retention provider mismatch')
        archive.unlink(missing_ok=True)
        shutil.rmtree(snapshot)
        local_archive.unlink(missing_ok=True)
        backups.store.db.execute("UPDATE backup_runs SET status='expired_pending_sync' WHERE id=?",(row['id'],));removed.append(row['id'])
    return removed

def verify_download(archive,receipt,workspace,restore_destination):
    """Caller must obtain archive independently from OneDrive web, not local sync."""
    archive=Path(archive);workspace=Path(workspace)
    if digest(archive.read_bytes())!=receipt['sha256']:raise IntegrityError('Downloaded archive hash mismatch')
    sid=receipt['snapshot'];folder=workspace/sid
    if folder.exists():raise IntegrityError('Download extraction target already exists')
    workspace.mkdir(parents=True,exist_ok=True)
    with zipfile.ZipFile(archive) as z:
        names=z.namelist()
        if len(names)!=len(set(names)):raise IntegrityError('Duplicate archive entries')
        for name in names:
            parts=Path(name)
            if not name.startswith(sid+'/') or '\\' in name or ':' in name or '..' in parts.parts or not (workspace/parts).resolve().is_relative_to(workspace.resolve()):raise IntegrityError('Unsafe archive entry')
        z.extractall(workspace)
    inspect_snapshot(folder)
    return restore_to_new(folder,restore_destination,True)
