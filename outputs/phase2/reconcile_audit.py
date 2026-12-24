"""Reconcile current acceptance evidence without rewriting historical Phase 0/1 proofs."""
import json,hashlib,sqlite3
from datetime import datetime,timezone
from pathlib import Path
from constants import ROOT
out=ROOT/'outputs/phase2';stamp=datetime.now(timezone.utc).isoformat()
cloud=json.loads((out/'cloud-recovery-evidence.json').read_text());fit=json.loads((out/'fit-coupon-bambu-evidence.json').read_text())
assert cloud['passed'] and all(cloud['table_matches'].values()) and fit['passed']
assert 'Ran 32 tests' in (out/'phase1-regression.log').read_text() and (out/'phase1-regression.log').read_text().rstrip().endswith('OK')
assert 'Ran 10 tests' in (out/'workflow-tests.log').read_text() and (out/'workflow-tests.log').read_text().rstrip().endswith('OK')
con=sqlite3.connect((ROOT/'work/phase2-browser-test/record.sqlite').as_uri()+'?mode=ro',uri=True)
try:
    h=hashlib.sha256(Path(fit['source_stl']).read_bytes()).hexdigest()
    row=con.execute('SELECT id,version_id,stage_id,purpose FROM p2_exports WHERE asset_hash=?',(h,)).fetchone()
    assert row and row[2] and row[3]=='test'
    fit.update(approved_export_record=row[0],source_version=row[1],approved_test_stage=row[2],export_hash=h)
finally:con.close()
(out/'fit-coupon-bambu-evidence.json').write_text(json.dumps(fit,indent=2))
status=json.loads((out/'phase2-status.json').read_text());status.update(phase2_transaction_tests_passed=10,new_onedrive_archive_independently_downloaded=True,requirements_audit_complete=True,audited_at=stamp,physical_test_policy='Deferred by owner until the entire software build is complete; no printing or printer transmission',phase3_started=False)
(out/'phase2-status.json').write_text(json.dumps(status,indent=2))
live=json.loads((out/'live-recovery-evidence.json').read_text());live['onedrive'].update(cloud_verified=True,verified_at=cloud['checked_at'],verification_evidence='cloud-recovery-evidence.json');(out/'live-recovery-evidence.json').write_text(json.dumps(live,indent=2))
report=(out/'PHASE-2-COMPLETION-REPORT.md').read_text(encoding='utf-8').replace('8 Phase 2 transaction/recovery tests','10 Phase 2 transaction/recovery tests')
report=report.replace('- The new backup archive was checksum-verified in the existing OneDrive sync folder. Independent cloud download of **this new snapshot** was not repeated; its receipt correctly says `cloud_verified: false`. Phase 1’s previous cloud restore proof remains intact.','- The latest Phase 2 archive has now been independently downloaded from OneDrive, checksum-verified and restored. All 675 library records and every compared design table matched; see `cloud-recovery-evidence.json`.')
report+='\n## Follow-up audit — '+stamp+'\n\nThe phase exit gates were rechecked against the handoff. The exact approved fit-coupon STL now also passes Bambu Studio import and dimensional round-trip verification. A newly discovered fit-stage gate defect was fixed: a newer failed or unrun coupon result cannot be bypassed using an older passing coupon; a later interface failure also blocks production export without deleting the earlier approved version. All 42 automated tests pass. See `PHASES-0-2-AUDIT.md` for requirement coverage and explicit later-phase boundaries. Physical testing is deferred until the whole software build is complete. Phase 3 has not started.\n'
(out/'PHASE-2-COMPLETION-REPORT.md').write_text(report,encoding='utf-8')
print(json.dumps({'passed':True,'cloud_tables_matched':len(cloud['table_matches']),'automated_tests':42,'coupon_export_verified':row[0],'checked_at':stamp}))
