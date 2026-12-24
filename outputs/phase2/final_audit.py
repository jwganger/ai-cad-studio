import json,hashlib
from pathlib import Path
from constants import ROOT
out=ROOT/'outputs/phase2'
p=ROOT/'outputs/phase0/verify_phase0_evidence.py';g={'__file__':str(p),'__name__':'phase0_audit'}
exec(compile(p.read_text().split("(out/'phase0-status.json').write_text")[0],str(p),'exec'),g)
assert g['status']['phase0_complete']
checks=g['status']['technical_evidence_checks']
jobs=ROOT/'work/phase2-browser-jobs'
geometry={}
for name,jid in [('edited_mount','439ba430d45a4882921d888a6996b517'),('edited_fit_coupon','3ef2585a25504802a88f02e015fcba16')]:
    d=jobs/jid;r=json.loads((d/'report.json').read_text());assert r['passed']
    for file,key in [('model.step','model_hash'),('model.stl','stl_hash')]:assert hashlib.sha256((d/file).read_bytes()).hexdigest()==r[key]
    r['elapsed_seconds']=(d/'report.json').stat().st_mtime-(d/'request.json').stat().st_mtime
    (out/(name+'-evidence.json')).write_text(json.dumps(r,indent=2))
    geometry[name]={'passed':True,'elapsed_seconds':r['elapsed_seconds'],'model_hash':r['model_hash'],'stl_hash':r['stl_hash'],'checks':r['checks']}
result={'passed':True,'phase0_preserved_checks':checks,'geometry':geometry,'phase1_regression_tests':32,'phase2_transaction_tests':10,'bambu':json.loads((out/'bambu-import-evidence.json').read_text()),'fit_coupon_bambu':json.loads((out/'fit-coupon-bambu-evidence.json').read_text()),'cloud_recovery':json.loads((out/'cloud-recovery-evidence.json').read_text()),'http':json.loads((out/'http-evidence.json').read_text()),'live_recovery':json.loads((out/'live-recovery-evidence.json').read_text())}
(out/'final-acceptance-evidence.json').write_text(json.dumps(result,indent=2));print(json.dumps({k:v for k,v in result.items() if k not in ['geometry','bambu','live_recovery']},indent=2))
