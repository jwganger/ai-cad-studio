"""Backup-only countdown, portable snapshots and explicitly requested recovery copies."""
import json,threading,time,zipfile,os
from pathlib import Path
from release_store import ReleaseStore,ROOT,IntegrityError,Conflict,uid,now,canonical
from design_system.backup import Backups,inspect_snapshot,restore_to_new
from design_system import desktop_sync
BACKUPS=ROOT/'work/backups'

def dispatch(s,d):
    action=d['action']
    if action=='p5_maintenance_cancel':
        s.db.execute("UPDATE p5_jobs SET status='cancelled' WHERE id=? AND status='queued'",(d['job'],));return {'ok':True}
    if action!='p5_maintenance_start':raise IntegrityError('Unknown maintenance request')
    kind=d.get('kind')
    if kind not in ['backup','portable','recover']:raise IntegrityError('Choose backup, portable copy or recovery copy')
    if kind=='recover':
        if d.get('confirmed') is not True:raise IntegrityError('Recovery requires separate explicit confirmation; the backup countdown never approves recovery')
        row=s.db.execute('SELECT path FROM backup_runs WHERE id=?',(d.get('snapshot'),)).fetchone()
        if not row or not row[0]:raise IntegrityError('Choose an existing complete snapshot')
        inspect_snapshot(row[0])
    ident=uid();request={'kind':'maintenance','task':kind,'snapshot':d.get('snapshot'),'not_before':time.time()+10,'operation_explicitly_requested':True,'recovery_confirmed':d.get('confirmed') is True if kind=='recover' else False}
    s.db.execute('INSERT INTO p5_jobs VALUES(?,NULL,NULL,?,?,?,?,?)',(ident,canonical(request),'queued',None,None,now()));threading.Thread(target=worker,args=(s.root,ident),daemon=True).start();return {'job':ident,'countdown_seconds':10}

def worker(root,ident):
    s=ReleaseStore(root)
    try:
        row=s.db.execute('SELECT * FROM p5_jobs WHERE id=?',(ident,)).fetchone();d=json.loads(row['request']);delay=max(0,d['not_before']-time.time());s.close();s=None
        if delay:time.sleep(delay)
        s=ReleaseStore(root)
        if s.db.execute("UPDATE p5_jobs SET status='running' WHERE id=? AND status='queued'",(ident,)).rowcount!=1:return
        backups=Backups(s,BACKUPS)
        if d['task']=='recover':
            source=s.db.execute('SELECT path FROM backup_runs WHERE id=?',(d['snapshot'],)).fetchone()[0]
            safety=backups.create();dest=ROOT/'work/recovered'/ident;restore_to_new(source,dest,True);copy=ReleaseStore(dest)
            try:copy.verify()
            finally:copy.close()
            result={'recovered_copy':str(dest),'safety_snapshot':str(safety),'live_data_unchanged':True}
        else:
            snapshot=backups.create();m=inspect_snapshot(snapshot);result={'snapshot':m['id'],'local_verified':True}
            if d['task']=='backup':
                try:result.update(desktop_sync.stage(backups,snapshot))
                except Exception as e:result.update(cloud_verified=False,sync_error=str(e))
            else:
                # Portability uses the exact same checked restore format as backups.
                # This system copy is separate from routine STL-only delivery.
                folder=ROOT/'work/portable';folder.mkdir(exist_ok=True);path=folder/(ident+'.zip');temp=folder/(ident+'.partial')
                with zipfile.ZipFile(temp,'w',zipfile.ZIP_DEFLATED,compresslevel=1) as z:
                    for n in list(m['files'])+['manifest.json','COMPLETE']:z.write(snapshot/n,m['id']+'/'+n)
                with zipfile.ZipFile(temp) as z:
                    if z.testzip():raise IntegrityError('Portable archive CRC failed')
                    from design_system.store import digest
                    for n in list(m['files'])+['manifest.json','COMPLETE']:
                        if digest(z.read(m['id']+'/'+n))!=digest((snapshot/n).read_bytes()):raise IntegrityError('Portable archive content mismatch')
                os.replace(temp,path);result.update(package=str(path),sha256=digest(path.read_bytes()),download='/download/'+ident,filename='Design Studio portable workspace.zip',bytes=path.stat().st_size,includes='Editable geometry, original captures, history, standards and all projects; no credentials')
        s.db.execute("UPDATE p5_jobs SET status='ready',result=? WHERE id=?",(canonical(result),ident))
    except Exception as e:
        if s is None:s=ReleaseStore(root)
        s.db.execute("UPDATE p5_jobs SET status='failed',error=? WHERE id=?",(str(e)[:1000],ident))
    finally:
        if s:s.close()

def daily(root):
    # Startup catch-up and hourly due checks; the app does not need to be open.
    while True:
        s=None
        try:
            s=ReleaseStore(root);desktop_sync.daily(Backups(s,BACKUPS))
        except Exception as e:
            (ROOT/'work/phase5-backup-health.json').write_text(canonical({'checked':now(),'error':str(e),'cloud_verified':False}))
        finally:
            if s:s.close()
        time.sleep(3600)
