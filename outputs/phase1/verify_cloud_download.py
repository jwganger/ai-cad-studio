"""Verify the exact archive downloaded through the observed OneDrive web UI."""
import json
from pathlib import Path
from datetime import datetime,timezone
from design_system.desktop_sync import verify_download
from design_system.store import Store

ROOT=Path(__file__).resolve().parents[2];OUT=Path(__file__).resolve().parent
receipt=json.loads((ROOT/'work/phase1-backup-job.json').read_text())['staging']
sid=receipt['snapshot'];download=Path('C:/Users/<user>/Downloads')/(sid+'.zip')
restored=verify_download(download,receipt,ROOT/'work/phase1-cloud-download',ROOT/'work'/('phase1-cloud-restored-'+sid))
live=Store(ROOT/'work/phase1-live');check=Store(restored)
try:
    check.verify();live.verify()
    tables=['assets','projects','versions','version_assets','library','reviews','standards','standard_assets','confirmations','bindings','version_bindings','events','milestones','pins']
    match={table:sorted(tuple(r) for r in live.db.execute('SELECT * FROM '+table))==sorted(tuple(r) for r in check.db.execute('SELECT * FROM '+table)) for table in tables}
    if not all(match.values()):raise ValueError('Restored design records differ from live data')
    evidence={'checked_at':datetime.now(timezone.utc).isoformat(),'snapshot':sid,'archive_sha256':receipt['sha256'],'bytes':download.stat().st_size,'download':str(download),'restored':str(restored),'source':'OneDrive web Download action after observing exact archive in signed-in account; independent of the local sync folder','table_matches':match,'asset_hashes_verified':True,'cloud_restore_verified':True,'library_records':len(check.list_library())}
    (OUT/'cloud-recovery-evidence.json').write_text(json.dumps(evidence,indent=2))
    live.db.execute('UPDATE backup_runs SET status=?,finished=?,error=NULL WHERE id=?',('remote_verified',evidence['checked_at'],sid))
    print(json.dumps(evidence,indent=2))
finally:live.close();check.close()
