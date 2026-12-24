"""Mock AI transport + real CAD worker, isolated approval fixture. No live owner mutations."""
import sys,json,time
from unittest.mock import patch
from phase3_store import CaptureStore,ROOT,uid,canonical,Conflict
import jobs,server as p2
from constants import REGION
root=ROOT/'work'/('phase3-cad-proof-'+uid());root.mkdir();jobs.DATA=root/'store';p2.DATA=jobs.DATA;p2.JOBS=root/'jobs';p2.store=lambda:CaptureStore(jobs.DATA)
s=CaptureStore(jobs.DATA);pid=s.bootstrap('SYNTHETIC PHASE 3 CAD PROOF',ROOT/'work/phase2-trials/baseline-v2');vid=s.project(pid)['head'];s.adopt(pid,True)
ident=s.work(pid,vid,'design',{'text':'Make the entire upper part 2 mm thicker outward','selection':{'version':vid,'region':REGION}});s.close()
answer={'action':'thicken','delta_mm':2,'region':REGION,'question':'','explanation':'SYNTHETIC route result; real CAD validation follows.'}
with patch.object(jobs.provider,'available',return_value={'gpt-5.6-sol'}),patch.object(jobs.provider,'response',return_value=(answer,{'id':'SYNTHETIC-NO-PAID-REQUEST'})):jobs.worker(ident)
deadline=time.monotonic()+360;result=None
while time.monotonic()<deadline:
    s=CaptureStore(jobs.DATA)
    try:
        work=dict(s.db.execute('SELECT * FROM p3_work WHERE id=?',(ident,)).fetchone());assert work['status']=='ready',work
        jid=json.loads(work['result'])['job'];job=dict(s.db.execute('SELECT * FROM p2_jobs WHERE id=?',(jid,)).fetchone())
        if job['status']=='ready':
            proposal=s.get_proposal(job['result']);assert s.project(pid)['head']==vid
            # Changed measurements make the proposed geometry stale even if model head is unchanged.
            s.measure({'project':pid,'version':vid,'dimension':'proof width','region':REGION,'value_mm':20,'confirmed':True})
            try:s.decide(proposal['id'],'approve',True);raise AssertionError('Stale proposal accepted')
            except Conflict:pass
            report=json.loads(s.asset(proposal['model']['operations'][0]['report_asset']));assert report['passed']
            s.verify();result={'passed':True,'provider':'mocked structured output; zero paid calls','geometry':'real editable CAD worker','proposal_requires_approval':True,'measurement_change_blocks_approval':True,'original_head_preserved':s.project(pid)['head']==vid,'report':report,'store':str(jobs.DATA)};break
        if job['status'] in ['failed','interrupted','cancelled']:raise AssertionError(job)
    finally:s.close()
    time.sleep(1)
assert result,'CAD proof timed out'
(ROOT/'outputs/phase3/geometry-integration-evidence.json').write_text(json.dumps(result,indent=2));print('Real geometry pipeline and stale-measurement guard passed',flush=True)
