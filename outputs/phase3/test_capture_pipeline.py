import unittest,json
from unittest.mock import patch
from phase3_store import CaptureStore,ROOT,uid
import jobs,media

class CapturePipeline(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.root=ROOT/'work'/('phase3-pipeline-test-'+uid());cls.root.mkdir();jobs.DATA=cls.root/'store';jobs.WORK=cls.root/'jobs';cls.fake_key=cls.root/'fixture-key-present';cls.fake_key.write_text('NOT A REAL API KEY')
        source=cls.root/'synthetic.mp4';media.run(['-y','-f','lavfi','-i','testsrc=size=160x120:rate=5','-f','lavfi','-i','sine=frequency=440:sample_rate=16000','-t','2','-c:v','libx264','-pix_fmt','yuv420p','-c:a','aac',str(source)]);cls.raw=source.read_bytes()
    def setUp(self):
        s=CaptureStore(jobs.DATA)
        try:
            self.pid=s.bootstrap('SYNTHETIC CAPTURE PIPELINE',ROOT/'work/phase2-trials/baseline-v2');self.vid=s.project(self.pid)['head'];self.cid=uid();s.begin_upload({'id':self.cid,'project':self.pid,'version':self.vid,'total':len(self.raw),'mime':'video/mp4'});s.chunk(self.cid,0,self.raw);s.finish(self.cid);self.jid=s.work(self.pid,self.vid,'capture',{'capture':self.cid})
        finally:s.close()
        self.transcript={'text':'The charger width is 80 millimetres.','segments':[{'start':.2,'end':1.5,'text':'The charger width is 80 millimetres.'}]}
        self.answer={'summary':'Synthetic evidence','question':'Confirm the width and area','intent':'','measurements':[{'dimension':'width','region':'charger-interface','value_mm':80,'source':'spoken','seconds':.5,'quotation':'The charger width is 80 millimetres.'},{'dimension':'width','region':'charger-interface','value_mm':75,'source':'visual','seconds':1,'quotation':'Untrusted visual estimate'}]}
    def run_job(self,callback=None):
        self.answer['subject']='Synthetic battery interface'
        for m in self.answer['measurements']:
            m.update(frame_seconds=.655,contacts='Synthetic opposing edges',certainty='visible')
        with patch.object(jobs,'KEY',self.fake_key),patch.object(jobs.provider,'available',return_value={'whisper-1','gpt-5.6-luna','gpt-5.6-terra'}),patch.object(jobs.provider,'transcribe',return_value=self.transcript) as transcription,patch.object(jobs.provider,'response',side_effect=callback,return_value=(self.answer,{'id':'SYNTHETIC'})) as analysis:
            jobs.worker(self.jid);return transcription.call_count,analysis.call_count
    def test_pipeline_retains_all_evidence_and_manual_priority(self):
        self.assertEqual(self.run_job(),(1,1));s=CaptureStore(jobs.DATA)
        try:
            self.assertEqual(s.db.execute('SELECT status FROM p3_work WHERE id=?',(self.jid,)).fetchone()[0],'ready')
            kinds={r[0] for r in s.db.execute('SELECT kind FROM p3_evidence WHERE capture_id=?',(self.cid,))};self.assertTrue({'frame','audio','transcript','alignment','analysis','provider_receipt'}<=kinds)
            group=s.measurements(self.pid,self.vid)[0];self.assertTrue(group['blocked']);spoken=next(m for m in group['observations'] if m['source']=='spoken')
            s.resolve({'project':self.pid,'version':self.vid,'selected':spoken['id'],'confirmed':True,'note':'SYNTHETIC confirmed spoken value and region'})
            self.assertEqual(s.measurements(self.pid,self.vid)[0]['selected']['value_mm'],80);self.assertEqual(s.project(self.pid)['head'],self.vid);s.verify()
        finally:s.close()
    def test_cancel_during_provider_call_cannot_add_measurements(self):
        def cancel(*args,**kwargs):jobs.update(self.jid,'cancelled');return self.answer,{'id':'SYNTHETIC'}
        self.run_job(cancel);s=CaptureStore(jobs.DATA)
        try:self.assertEqual(s.db.execute('SELECT status FROM p3_work WHERE id=?',(self.jid,)).fetchone()[0],'cancelled');self.assertEqual(s.measurements(self.pid,self.vid),[]);self.assertEqual(s.project(self.pid)['head'],self.vid)
        finally:s.close()
    def test_interrupted_job_is_not_automatically_dispatched(self):
        jobs.update(self.jid,'interrupted',error='SYNTHETIC restart');self.assertEqual(self.run_job(),(0,0))
    def test_fabricated_spoken_provenance_is_rejected(self):
        self.answer['measurements'][0]['quotation']='A different sentence never spoken';self.run_job();s=CaptureStore(jobs.DATA)
        try:self.assertEqual(s.db.execute('SELECT status FROM p3_work WHERE id=?',(self.jid,)).fetchone()[0],'failed');self.assertEqual(s.measurements(self.pid,self.vid),[])
        finally:s.close()

    def test_later_invalid_observation_cannot_commit_partial_measurements(self):
        self.answer['measurements'][1]['value_mm']=-1
        self.run_job();s=CaptureStore(jobs.DATA)
        try:self.assertEqual(s.measurements(self.pid,self.vid),[])
        finally:s.close()

    def test_reanalysis_preserves_originals_and_owner_resolutions(self):
        self.run_job();s=CaptureStore(jobs.DATA)
        try:
            originals=s.measurements(self.pid,self.vid)[0]['observations'];spoken=next(m for m in originals if m['source']=='spoken')
            s.resolve({'project':self.pid,'version':self.vid,'selected':spoken['id'],'confirmed':True,'note':'Owner accepted this feature'})
            self.jid=s.work(self.pid,self.vid,'capture',{'capture':self.cid,'revision':2})
        finally:s.close()

        self.run_job();s=CaptureStore(jobs.DATA)
        try:
            self.assertEqual(s.db.execute('SELECT count(*) FROM p3_measurements WHERE capture_id=?',(self.cid,)).fetchone()[0],4)
            self.assertIsNone(s.db.execute('SELECT 1 FROM p3_superseded WHERE measurement_id=?',(spoken['id'],)).fetchone())
            self.assertEqual(s.db.execute('SELECT count(*) FROM p3_superseded WHERE measurement_id IN (?,?)',tuple(m['id'] for m in originals)).fetchone()[0],1)
            s.verify()
        finally:s.close()

    def test_battery_evidence_cannot_automatically_authorize_charger_edit(self):
        self.answer['measurements'][0]['region']='Battery upper interface'
        self.run_job();s=CaptureStore(jobs.DATA)
        try:
            with self.assertRaises(jobs.Conflict):s.guard(self.pid,self.vid)
            self.assertEqual(s.project(self.pid)['head'],self.vid)
            self.assertEqual(s.db.execute('SELECT count(*) FROM p3_resolutions WHERE project_id=?',(self.pid,)).fetchone()[0],0)
        finally:s.close()

if __name__=='__main__':unittest.main(verbosity=2)
