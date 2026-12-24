"""Negative controls on real B-rep geometry, not UI appearance."""
import json,time
from geometry_worker import cq,ROOT,BASE,SOURCE,sha,upper_faces,EPS
start=time.monotonic();base=cq.importers.importStep(str(BASE)).val()
# A small sphere centred on an actual source vertex removes protected material.
point=base.Vertices()[0].Center();damaged=base.cut(cq.Solid.makeSphere(2,point))
removed=base.cut(damaged);removed_volume=abs(removed.Volume(1e-10))
# An addition far outside either approved upper allowance must fail the allowance rule.
source=cq.importers.importStep(str(SOURCE)).val();faces=upper_faces(source)
allowance=cq.Compound.makeCompound([f.thicken(2).toNURBS() for f in faces])
rogue=cq.Solid.makeBox(2,2,2,cq.Vector(-100,-100,-100));outside=rogue.cut(allowance)
outside_volume=abs(outside.Volume(1e-10))
reports={k:json.loads((ROOT/'work/phase2-trials'/d/'report.json').read_text()) for k,d in [('baseline','baseline-v2'),('thickening','thicken-2mm'),('coupon','coupon')]}
result={'passed':removed.isValid() and removed_volume>EPS and outside.isValid() and outside_volume>EPS and all(r['passed'] for r in reports.values()),'protected_removal_rejected_mm3':removed_volume,'outside_allowance_rejected_mm3':outside_volume,'source_sha256':sha(SOURCE),'working_base_sha256':sha(BASE),'valid_original_target_faces':len(faces),'elapsed_seconds':time.monotonic()-start,'fixture_reports':{k:{'model_hash':v['model_hash'],'stl_hash':v['stl_hash'],'checks':v['checks']} for k,v in reports.items()}}
(ROOT/'outputs/phase2/geometry-regression.json').write_text(json.dumps(result,indent=2));print(json.dumps(result,indent=2))
raise SystemExit(0 if result['passed'] else 1)
