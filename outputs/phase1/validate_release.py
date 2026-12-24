"""Read-only source audit, full isolated restore, and automated test evidence."""
import hashlib,io,json,unittest
from pathlib import Path
from datetime import datetime,timezone
from design_system.store import Store
from design_system.backup import restore_to_new

OUT=Path(__file__).resolve().parent;ROOT=OUT.parents[1]
def main():
    result={'checked_at':datetime.now(timezone.utc).isoformat()}
    stream=io.StringIO();suite=unittest.defaultTestLoader.discover(str(OUT/'tests'))
    tests=unittest.TextTestRunner(stream=stream,verbosity=2).run(suite)
    (OUT/'test-results.log').write_text(stream.getvalue(),encoding='utf-8')
    result['automated_tests']={'run':tests.testsRun,'failures':len(tests.failures),'errors':len(tests.errors),'skipped':len(tests.skipped)}
    # Evaluate the existing Phase 0 auditor without its status-file write or exit.
    script=ROOT/'outputs/phase0/verify_phase0_evidence.py'
    scope={'__file__':str(script)}
    exec(compile(script.read_text().split("(out/'phase0-status.json').write_text")[0],str(script),'exec'),scope)
    result['phase0_regression']=scope['checks']
    record=json.loads((OUT/'onboarding-results.json').read_text())
    snapshot=Path(record['complete_catalog_local_snapshot'])
    restored=ROOT/'work'/('phase1-full-restore-'+snapshot.name)
    if not restored.exists():restore_to_new(snapshot,restored,True)
    source=Store(ROOT/'work/phase1-live');target=Store(restored)
    try:
        source.verify();target.verify()
        tables=['assets','projects','versions','version_assets','library','reviews','standards','standard_assets','confirmations','bindings','version_bindings','events','milestones','pins']
        comparisons={table:sorted(tuple(r) for r in source.db.execute('SELECT * FROM '+table))==sorted(tuple(r) for r in target.db.execute('SELECT * FROM '+table)) for table in tables}
        result['full_catalog_restore']={'path':str(restored),'tables_match':comparisons,'passed':all(comparisons.values())}
        result['source_files_unchanged']=all(hashlib.sha256(Path(r['provenance']).read_bytes()).hexdigest()==r['source_hash'] for r in source.list_library())
        result['counts']={table:source.db.execute('SELECT COUNT(*) FROM '+table).fetchone()[0] for table in tables}
        result['pending_review']=sum(r['review_status']=='pending' for r in source.list_library())
    finally:source.close();target.close()
    result['local_checks_passed']=tests.wasSuccessful() and all(scope['checks'].values()) and result['full_catalog_restore']['passed'] and result['source_files_unchanged']
    result['live_cloud_verified']=False
    (OUT/'validation-results.json').write_text(json.dumps(result,indent=2),encoding='utf-8')
    print(json.dumps(result,indent=2));return 0 if result['local_checks_passed'] else 1
if __name__=='__main__':raise SystemExit(main())
