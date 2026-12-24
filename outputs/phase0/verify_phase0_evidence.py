"""Audit the final evidence without rerunning expensive geometry or implying approval."""
import json,hashlib,datetime
from pathlib import Path
root=Path(__file__).resolve().parents[2];out=root/'outputs/phase0'
def read(name):return json.loads((out/name).read_text(encoding='utf-8-sig'))
def check_manifest(name,base):
 rows=read(name)
 return all((base/r['path']).is_file() and hashlib.sha256((base/r['path']).read_bytes()).hexdigest()==r['sha256'] for r in rows)
d=read('repaired-dcb-outward-results.json');p=read('test-results.json')
upper=read('full-upper-results.json')
decisions=read('phase0-decisions.json');standards=read('standards-register.json')
checks={'six_synthetic_regressions':p['tests_run']==6 and p['failures']==0 and p['errors']==0,
 'repaired_dcb_edit_and_export':d['numerical_checks_passed'],
 'corrected_full_upper_target':upper['passed'] and upper['selected_surfaces']==2 and upper['amount_mm']==2,
 'cleat_locks_and_negative_control':read('cleat-lock-results.json')['passed'],
 'battery_import':read('bosch-source-check.json')['passed'],
 'clasp_import':read('clasp-source-check.json')['passed'],
 'packout_base_plate_import':read('packout-plate-source-check.json')['passed'],
 'packout_outer_boundary':read('packout-boundary-results.json')['passed'],
 'slicer_scale':read('slicer-observation.json')['scale_matches_expected_at_display_precision'],
 'source_manifest_matches':check_manifest('source-evidence-manifest.json',out),
 'trial_artifacts_match':check_manifest('feasibility-artifact-manifest.json',root),
 'original_samples_preserved':read('final-preservation-check.json')['all_passed'],
 'unrepaired_packout_failure_retained':not read('packout-8435-source-check.json')['passed'],
 'source_standards_not_fabricated':len(standards['references'])==4 and all(not x['owner_approved'] and len(x['source_sha256'])==64 for x in standards['references']) and standards['references'][0]['hole_spacing_mm']==read('cleat-lock-results.json')['hole_axis_spacing_mm'],
 'phone_scope_decided_without_claiming_owner_answer':decisions['phone']['initial_scope']=='home Wi-Fi' and 'builder' in decisions['phone']['decision_owner'],
 'backup_strategy_defined_without_cloud_claim':decisions['backup']['retention_days']==30 and not decisions['backup']['implemented'] and not read('onedrive-preparation-evidence.json')['cloud_backup_verified'],
 'test_expectations_documented':(out/'TEST-EXPECTATIONS.md').is_file()}
status={'checked_at':datetime.datetime.now().isoformat(),'technical_evidence_checks':checks,
 'bounded_technical_checks_passed':all(checks.values()),'phase0_complete':all(checks.values()),'phase1_started':False,
 'owner_confirmed_use':'charger alone or with battery; friction fit plus rear clasp',
 'user_instruction':'monitor visuals only; no printing or printer transmission',
 'owner_source_reply':'only sees one design and says it is correct; identity clarification pending',
 'fixture_policy':'Retain trials as regression evidence; no further part refinement or fixture adoption approval required for software preparation.',
 'build_baseline':'BUILD-BASELINE.md',
 'open_phase0_gates':[],
 'completion_scope':'Preparation complete: source-derived standards and test expectations documented, viable bounded CAD path proven, initial phone scope and backup strategy selected. No physical product or application release approval.',
 'later_phase_gates':['Phase 1: account connection, capacity/error handling and actual clean remote restore','Before standard/product promotion: authoritative fit/hardware/tolerance and physical evidence','Phase 2: general selection and approval workflow','Phase 3: iPhone HTTPS/capture validation'],
 'not_proved':['universal import fidelity','arbitrary face selection','physical fit/strength','application immutable versions','cloud restore']}
(out/'phase0-status.json').write_text(json.dumps(status,indent=2))
print(json.dumps(status,indent=2));raise SystemExit(0 if all(checks.values()) else 1)
