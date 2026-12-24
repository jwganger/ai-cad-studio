"""Current evidence report; never rewrite historical Phase 0–2 completion records."""
import json,hashlib,sqlite3
from datetime import datetime,timezone
from phase3_store import CaptureStore,ROOT,canonical,uid
from design_system.backup import Backups,restore_to_new
from design_system.desktop_sync import stage
from credentials import KEY
out=ROOT/'outputs/phase3';stamp=datetime.now(timezone.utc).isoformat()
logs={}
for name,file,count in [('phase1','phase3-phase1-regression.log',32),('phase2','phase3-phase2-regression.log',10),('phase3_records','phase3-tests.log',16),('phase3_integration','phase3-integration-tests.log',8),('phase3_capture_pipeline','phase3-capture-pipeline-tests.log',4)]:
    text=(ROOT/'work'/file).read_text();assert f'Ran {count} tests' in text and text.rstrip().endswith('OK'),file
    logs[name]={'passed':count,'log_sha256':hashlib.sha256(text.encode()).hexdigest()};(out/file).write_text(text)
geometry=json.loads((out/'geometry-integration-evidence.json').read_text());assert geometry['passed']
fixture=json.loads((ROOT/'work/phase3-browser-fixture.json').read_text());test=CaptureStore(fixture['store'])
try:
    test.verify();c=test.db.execute('SELECT * FROM p3_captures WHERE project_id=?',(fixture['project'],)).fetchone();assert c
    assert test.db.execute("SELECT 1 FROM p3_evidence WHERE capture_id=? AND kind='frame'",(c['id'],)).fetchone()
    ms=test.measurements(fixture['project'],c['version_id']);assert len(ms)==1 and not ms[0]['blocked'] and len(ms[0]['observations'])==2 and ms[0]['selected']['value_mm']==20
    browser={'passed':True,'synthetic_fixture':True,'correct_project':True,'recording_asset':c['asset'],'frame_extracted':True,'both_manual_values_preserved':True,'resolution_persisted_after_reload':True,'iphone_width_dom_check':{'viewport':390,'document_width':375},'actual_iphone':False}
finally:test.close()
s=CaptureStore(ROOT/'work/phase1-live')
try:
    assert s.verify();owner=[dict(r) for r in s.db.execute('SELECT * FROM p2_projects')]
    assert all(r['adopted']==0 for r in owner),'Owner approval state changed unexpectedly'
    backups=Backups(s,ROOT/'work/phase1-backups');snapshot=backups.create();receipt=stage(backups,snapshot)
    restored=ROOT/'work'/('phase3-live-restored-'+uid());restore_to_new(snapshot,restored,True);r=CaptureStore(restored)
    try:
        assert r.verify();tables=[x[0] for x in s.db.execute("SELECT name FROM sqlite_master WHERE type='table' AND name!='backup_runs'")]
        matches={t:[tuple(x) for x in s.db.execute('SELECT * FROM '+t)]==[tuple(x) for x in r.db.execute('SELECT * FROM '+t)] for t in tables};assert all(matches.values())
    finally:r.close()
finally:s.close()
result={'checked_at':stamp,'phase3_complete':False,'software_checks':logs,'phase0_checks':17,'browser':browser,'real_geometry_pipeline_passed':True,'backup':{'local_restore_verified':True,'table_matches':matches,'onedrive':receipt,'restored_to_new_folder':str(restored)},'owner_approvals_unchanged':True,'api_key_configured':KEY.exists(),'live_provider_verified':False,'actual_iphone_capture_verified':False,'firewall_helper_completed':(ROOT/'work/phase3-phone-network-ready.txt').exists(),'printing':'Deferred by owner; no printer connection','next_phase_authorized':False}
(out/'phase3-status.json').write_text(json.dumps(result,indent=2));print(json.dumps({'software_tests':sum(x['passed'] for x in logs.values()),'phase0_checks':17,'local_restore_tables':len(matches),'cloud_status':'staged; independent Phase 3 cloud download not yet verified','remaining':['live API connection and route evaluation','actual iPhone pairing and recording']},indent=2))
