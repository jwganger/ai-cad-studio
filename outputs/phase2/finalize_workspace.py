import json,time
from pathlib import Path
from records import DesignStore,ROOT
from design_system.backup import Backups,restore_to_new
from design_system.desktop_sync import stage
out=ROOT/'outputs/phase2';started=time.monotonic()
s=DesignStore(ROOT/'work/phase1-live')
try:
    before=s.db.execute('SELECT COUNT(*) FROM library').fetchone()[0]
    found=s.db.execute('SELECT project_id FROM p2_projects LIMIT 1').fetchone()
    pid=found[0] if found else s.bootstrap('DCB115 charger mount',ROOT/'work/phase2-trials/baseline-v2')
    state=s.project_state(pid)
    assert not state['adopted'] and not state['release_ready'] and not state['promotions']
    assert s.verify()
    backups=Backups(s,ROOT/'work/phase1-backups');snapshot=backups.create()
    destination=ROOT/'work'/('phase2-live-restore-'+snapshot.name)
    restore_to_new(snapshot,destination,True);restored=DesignStore(destination)
    try:
        assert restored.verify();assert restored.project_state(pid)['head']==state['head']
        assert restored.db.execute('SELECT COUNT(*) FROM library').fetchone()[0]>=before
    finally:restored.close()
    receipt=stage(backups,snapshot)
    result={'passed':True,'project':pid,'accepted_source_adoption':False,'physical_tests_run':False,'production_promoted':False,'library_records_before':before,'library_records_after':s.db.execute('SELECT COUNT(*) FROM library').fetchone()[0],'local_snapshot':str(snapshot),'restored_to':str(destination),'restored_head':state['head'],'onedrive':receipt,'elapsed_seconds':time.monotonic()-started}
    (out/'live-recovery-evidence.json').write_text(json.dumps(result,indent=2));print(json.dumps(result,indent=2))
finally:s.close()
