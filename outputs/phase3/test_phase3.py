"""Isolated fixtures. No owner approvals or paid requests in automated tests."""
import unittest,sys,json,sqlite3,threading,concurrent.futures,subprocess
from pathlib import Path
from phase3_store import CaptureStore,ROOT,uid,Conflict,IntegrityError,digest
from budget import Ledger,quote,LIMIT
from design_system.backup import Backups,restore_to_new
import media
from unittest.mock import patch
import budget

class EvidenceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.root=ROOT/'work'/('phase3-tests-'+uid());cls.root.mkdir();cls.s=CaptureStore(cls.root/'store')
        cls.pid=cls.s.bootstrap('PHASE 3 SYNTHETIC TEST',ROOT/'work/phase2-trials/baseline-v2');cls.vid=cls.s.project(cls.pid)['head']
        cls.other=cls.s.bootstrap('OTHER SYNTHETIC PROJECT',ROOT/'work/phase2-trials/baseline-v2')
    @classmethod
    def tearDownClass(cls):cls.s.close()
    def upload(self,raw=b'recording fixture'):
        d={'id':uid(),'project':self.pid,'version':self.vid,'total':len(raw),'mime':'video/mp4','name':'TEST'};self.s.begin_upload(d);self.s.chunk(d['id'],0,raw);return self.s.finish(d['id'])
    def test_upload_resume_idempotent_and_binding(self):
        d={'id':uid(),'project':self.pid,'version':self.vid,'total':6,'mime':'video/mp4'};self.s.begin_upload(d);self.s.chunk(d['id'],0,b'abc')
        self.assertEqual(self.s.chunk(d['id'],0,b'abc')['offset'],3)
        with self.assertRaises(Conflict):self.s.chunk(d['id'],0,b'xyz')
        with self.assertRaises(Conflict):self.s.chunk(d['id'],4,b'de')
        with self.assertRaises(IntegrityError):self.s.finish(d['id'])
        self.s.close();self.s=CaptureStore(self.root/'store');type(self).s=self.s
        self.assertEqual(self.s.upload(d['id'])['offset'],3);self.s.chunk(d['id'],3,b'def');c=self.s.finish(d['id'])
        self.assertEqual(c,self.s.finish(d['id']));self.assertEqual(self.s.asset(c['asset']),b'abcdef');self.assertEqual(c['project_id'],self.pid)
        with self.assertRaises(Conflict):self.s.begin_upload({**d,'project':self.other,'version':self.s.project(self.other)['head']})
    def test_wrong_version_rejected(self):
        with self.assertRaises(IntegrityError):self.s.begin_upload({'id':uid(),'project':self.other,'version':self.vid,'total':1,'mime':'video/mp4'})
    def test_original_immutable_and_undo(self):
        c=self.upload();self.s.evidence(c['id'],'transcript',b'{"text":"test"}')
        with self.assertRaises(sqlite3.IntegrityError):self.s.db.execute('UPDATE p3_captures SET asset=? WHERE id=?',(c['asset'],c['id']))
        self.s.detach(c['id']);self.assertEqual(self.s.asset(c['asset']),b'recording fixture')
        with self.assertRaises(Conflict):self.s.evidence(c['id'],'analysis',b'{}')
    def test_manual_priority_conflict_resolution_and_new_evidence(self):
        dimension='width '+uid();base={'project':self.pid,'version':self.vid,'dimension':dimension,'region':'test','value_mm':10,'confirmed':True}
        self.s.measure({**base,'source':'visual','value_mm':99});typed=self.s.measure(base)
        group=lambda:next(g for g in self.s.measurements(self.pid,self.vid) if g['dimension']==dimension)
        self.assertEqual(group()['selected']['id'],typed)
        self.assertFalse(group()['observations'][0]['confirmed'])
        with self.assertRaises(IntegrityError):self.s.measure({**base,'unit':'inch'})
        c=self.upload();spoken=self.s.measure({**base,'source':'spoken','capture':c['id'],'seconds':1,'value_mm':11,'confirmed':False})
        self.assertTrue(group()['blocked'])
        with self.assertRaises(Conflict):self.s.guard(self.pid,self.vid)
        self.s.resolve({**base,'selected':spoken,'note':'SYNTHETIC confirmed correct area','confirmed':True});self.assertEqual(group()['selected']['value_mm'],11);self.assertFalse(group()['blocked'])
        self.s.measure({**base,'value_mm':12});self.assertTrue(group()['blocked'])
        self.s.resolve({**base,'selected':typed,'note':'SYNTHETIC resolved','confirmed':True})
    def test_measurement_invalid_inputs(self):
        d={'project':self.pid,'version':self.vid,'dimension':'x','region':'x','confirmed':True}
        for val in [True,float('nan'),float('inf'),-1,0,10001]:
            with self.subTest(val=val),self.assertRaises(IntegrityError):self.s.measure({**d,'value_mm':val})
        with self.assertRaises(IntegrityError):self.s.measure({**d,'value_mm':10,'source':'spoken'})
    def test_work_idempotency(self):
        ident=uid();self.assertEqual(self.s.work(self.pid,self.vid,'design',{'text':'test'},ident),self.s.work(self.pid,self.vid,'design',{'text':'test'},ident))
        with self.assertRaises(Conflict):self.s.work(self.pid,self.vid,'design',{'text':'other'},ident)
    def test_full_disk_does_not_acknowledge_chunk(self):
        d={'id':uid(),'project':self.pid,'version':self.vid,'total':3,'mime':'video/mp4'};self.s.begin_upload(d)
        with patch.object(self.s,'put',side_effect=OSError('disk full')):
            with self.assertRaises(OSError):self.s.chunk(d['id'],0,b'abc')
        self.assertEqual(self.s.upload(d['id'])['offset'],0)
        self.assertEqual(self.s.db.execute('SELECT COUNT(*) FROM p3_chunks WHERE upload_id=?',(d['id'],)).fetchone()[0],0)
    def test_backup_restore_evidence(self):
        c=self.upload(b'backup representative evidence');self.s.evidence(c['id'],'analysis',b'{"summary":"TEST"}');self.s.verify()
        backup=Backups(self.s,self.root/'backups').create();path=Path(backup['path']) if isinstance(backup,dict) else Path(backup)
        dest=self.root/('restored-'+uid());restore_to_new(path,dest,True);restored=CaptureStore(dest)
        try:restored.verify();self.assertEqual(restored.asset(c['asset']),b'backup representative evidence');self.assertFalse((dest/'openai-key.dpapi').exists())
        finally:restored.close()

class CostTests(unittest.TestCase):
    def setUp(self):self.path=ROOT/'work'/('phase3-ledger-test-'+uid()+'.sqlite');self.l=Ledger(self.path)
    def tearDown(self):self.l.close()
    def test_concurrent_reservation_ceiling(self):
        def reserve(i):
            l=Ledger(self.path)
            try:l.reserve(str(i),'gpt-5.6-sol',3_000_000,str(i));return True
            except ValueError:return False
            finally:l.close()
        with concurrent.futures.ThreadPoolExecutor(max_workers=8) as pool:results=list(pool.map(reserve,range(12)))
        self.assertEqual(sum(results),6);self.assertEqual(self.l.summary()['reserved_usd'],18);self.assertEqual(self.l.summary()['warning'],90)
    def test_crash_cancellation_and_duplicate_never_release_unknown(self):
        self.l.reserve('a','gpt-5.6-luna',100000,'x');self.l.dispatch('a');self.l.recover()
        self.assertEqual(self.l.summary()['reserved_usd'],.1)
        with self.assertRaises(ValueError):self.l.dispatch('a')
        with self.assertRaises(ValueError):self.l.reserve('a','gpt-5.6-luna',100000,'x')
        self.l.settle('a',12000,'response-test');self.assertEqual(self.l.summary()['spent_usd'],.012);self.assertEqual(self.l.summary()['reserved_usd'],0)
    def test_month_rollover_keeps_uncertain_reservations(self):
        self.l.reserve('a','gpt-5.6-sol',19_000_000,'x');self.l.db.execute("UPDATE calls SET month='2020-01',status='uncertain'")
        self.assertEqual(self.l.summary()['remaining_usd'],1)
        with self.assertRaises(ValueError):self.l.reserve('b','gpt-5.6-sol',2_000_000,'y')
    def test_quotes_bound_all_tiers_audio_and_tools(self):
        clock=patch('budget.pricing_review',return_value=('2000-01-01','2099-01-01'))
        clock.start();self.addCleanup(clock.stop)
        amounts=[quote(m,input_tokens=10000,output_tokens=2048) for m in ['gpt-5.6-luna','gpt-5.6-terra','gpt-5.6-sol','gpt-6-astra']]
        self.assertEqual(amounts,sorted(amounts));self.assertEqual(quote('whisper-1',seconds=180),21600)
        with self.assertRaises(ValueError):quote('gpt-5.6-luna',input_tokens=300000)
    def test_missing_ledger_cannot_reset_budget(self):
        folder=ROOT/'work'/('phase3-lost-ledger-'+uid());folder.mkdir();(folder/'spending-required').touch()
        with patch.object(budget,'PRIVATE',folder):
            l=Ledger()
            try:
                self.assertEqual(l.summary()['remaining_usd'],0)
                with self.assertRaises(ValueError):l.reserve('retry','gpt-5.6-luna',1,'x')
            finally:l.close()

class MediaTests(unittest.TestCase):
    def test_browser_webm_without_duration_recovers(self):
        folder=ROOT/'work'/('phase3-webm-test-'+uid());folder.mkdir();source=folder/'browser.webm'
        p=media.run(['-f','lavfi','-i','testsrc=size=160x120:rate=5','-t','2','-c:v','libvpx','-f','webm','pipe:1']);source.write_bytes(p.stdout)
        result=media.extract(source,folder/'decoded');self.assertGreater(result['duration'],0);self.assertTrue(result['frames'])
    def test_real_decode_and_temporal_alignment(self):
        folder=ROOT/'work'/('phase3-media-test-'+uid());folder.mkdir();source=folder/'test.mp4'
        media.run(['-y','-f','lavfi','-i','testsrc=size=320x240:rate=10','-f','lavfi','-i','sine=frequency=440:sample_rate=16000','-t','2','-c:v','libx264','-pix_fmt','yuv420p','-c:a','aac',str(source)])
        result=media.extract(source,folder/'decoded');self.assertTrue(result['audio'].exists());self.assertEqual(len(result['frames']),1)
        aligned=media.align([{'start':0,'end':1,'text':'SYNTHETIC width 20 millimetres'}],[{'seconds':1,'evidence':'test'}]);self.assertEqual(aligned[0]['frame']['evidence'],'test');self.assertIn('confirm',aligned[0]['association'])
    def test_invalid_media_fails_without_fabricated_geometry(self):
        folder=ROOT/'work'/('phase3-invalid-media-'+uid());folder.mkdir();source=folder/'bad';source.write_bytes(b'not video')
        with self.assertRaises(ValueError):media.extract(source,folder/'decode')

if __name__=='__main__':unittest.main(verbosity=2)
