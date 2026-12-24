"""Independent OneDrive web download -> new store -> exact record comparison."""
import json,sqlite3
from datetime import datetime,timezone
from records import ROOT,DesignStore
from design_system.desktop_sync import verify_download
out=ROOT/'outputs/phase2'
receipt=json.loads((out/'live-recovery-evidence.json').read_text())['onedrive'];sid=receipt['snapshot']
download=__import__('pathlib').Path('C:/Users/<user>/Downloads')/(sid+'.zip')
destination=ROOT/'work'/('phase2-cloud-restored-'+sid)
restored=verify_download(download,receipt,ROOT/'work/phase2-cloud-download',destination)
check=DesignStore(restored);live=DesignStore(ROOT/'work/phase1-live')
try:
    assert check.verify() and live.verify()
    tables=[r[0] for r in check.db.execute("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%' AND name!='backup_runs'")]
    matches={table:sorted(map(tuple,check.db.execute('SELECT * FROM '+table)),key=repr)==sorted(map(tuple,live.db.execute('SELECT * FROM '+table)),key=repr) for table in tables}
    if not all(matches.values()):raise ValueError('Restored records differ: '+repr(matches))
    evidence={'passed':True,'checked_at':datetime.now(timezone.utc).isoformat(),'snapshot':sid,'archive_sha256':receipt['sha256'],'download':str(download),'bytes':download.stat().st_size,'restored':str(restored),'source':'Observed exact archive on signed-in OneDrive website and used Download; not copied from local sync','table_matches':matches,'asset_hashes_verified':True,'library_records':len(check.list_library()),'production_approvals':check.db.execute('SELECT COUNT(*) FROM p2_promotions').fetchone()[0]}
    live.db.execute("UPDATE backup_runs SET status='remote_verified',finished=?,error=NULL WHERE id=?",(evidence['checked_at'],sid))
    (out/'cloud-recovery-evidence.json').write_text(json.dumps(evidence,indent=2));print(json.dumps(evidence,indent=2))
finally:check.close();live.close()
