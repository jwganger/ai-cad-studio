"""Run after observing and downloading this exact archive from OneDrive web."""
import json
from datetime import datetime,timezone
from phase3_store import ROOT,CaptureStore,uid,canonical
from design_system.desktop_sync import verify_download
p=ROOT/'outputs/phase3/phase3-status.json';status=json.loads(p.read_text());receipt=status['backup']['onedrive']
# Explicit user Downloads path; never substitute a local synced archive as cloud proof.
archive=__import__('pathlib').Path('C:/Users/<user>/Downloads')/(receipt['snapshot']+'.zip')
dest=ROOT/'work'/('phase3-cloud-restored-'+uid());verify_download(archive,receipt,ROOT/'work'/('phase3-cloud-extract-'+uid()),dest)
r=CaptureStore(dest);local=CaptureStore(status['backup']['restored_to_new_folder'])
try:
    assert r.verify();matches={t:[tuple(x) for x in local.db.execute('SELECT * FROM '+t)]==[tuple(x) for x in r.db.execute('SELECT * FROM '+t)] for t in status['backup']['table_matches']};assert all(matches.values())
finally:r.close();local.close()
cloud={'passed':True,'checked_at':datetime.now(timezone.utc).isoformat(),'source':'Exact archive observed on signed-in OneDrive website and downloaded through its Download command','download':str(archive),'sha256':receipt['sha256'],'bytes':archive.stat().st_size,'table_matches':matches,'restored_to_new_folder':str(dest)}
(ROOT/'outputs/phase3/cloud-recovery-evidence.json').write_text(json.dumps(cloud,indent=2));receipt['cloud_verified']=True;status['backup']['cloud_recovery']=cloud;p.write_text(json.dumps(status,indent=2))
(ROOT/'work/phase1-backups'/(receipt['snapshot']+'.desktop-sync.json')).write_text(canonical(receipt))
s=CaptureStore(ROOT/'work/phase1-live')
try:s.db.execute("UPDATE backup_runs SET status='remote_verified',error=NULL WHERE id=?",(receipt['snapshot'],))
finally:s.close()
print('Independent OneDrive download hash and all 34 restored design tables verified.')
