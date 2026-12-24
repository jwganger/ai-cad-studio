import unittest,tempfile,json
from pathlib import Path
from unittest.mock import patch
from tool_store import ReleaseStore,create,uid,save,read,dispatch
import tool_demo,media,tool_jobs,tool_api,httpx

class DemoTests(unittest.TestCase):
 def setUp(self):
  self.tmp=tempfile.TemporaryDirectory();self.root=Path(self.tmp.name);self.data=self.root/'data'
  file=self.root/'test.mp4'
  media.run(['-y','-f','lavfi','-i','testsrc=size=160x120:rate=5','-f','lavfi','-i','sine=frequency=440:sample_rate=16000','-t','2','-c:v','libx264','-pix_fmt','yuv420p','-c:a','aac',str(file)])
  s=ReleaseStore(self.data);self.d=create(s,{'name':'Video test'})
  self.d['sources']=[{'id':'demo','name':'working.mp4','asset':s.put(file.read_bytes()),'kind':'working_demo','mime':'video/mp4','identity_confirmed':False,'view':'detail'}];save(s,self.d,self.d['serial']);s.close()
  self.speech={'text':'This lip holds the battery. Slide it out this way.','segments':[{'start':0,'end':1,'text':'This lip holds the battery.'},{'start':1,'end':2,'text':'Slide it out this way.'}]}
  self.answer={'summary':'Original working pair','spoken_explanation':'Lip retains battery','visible_evidence':'Synthetic fixture only','uncertainties':'No physical fit established'}
 def tearDown(self):self.tmp.cleanup()
 def test_decode_speech_cache_and_adaptation_evidence(self):
  with patch('tool_demo.provider.transcribe',return_value=self.speech) as trans,patch('tool_demo.provider.available',return_value=[]),patch('tool_demo.choose',return_value={'model':'test'}),patch('tool_demo.provider.response',return_value=(self.answer,{'fixture':True})) as ai:
   record=tool_demo.prepare(self.data,self.d,self.root/'out','first')
   self.assertTrue(record['has_audio']);self.assertEqual(len(record['frames']),3);self.assertEqual(record['transcript'],self.speech['text'])
   self.assertIn('ORIGINAL',json.loads(ai.call_args.args[2])['task']);self.assertEqual(len(ai.call_args.args[4]),1)
   second=tool_demo.prepare(self.data,self.d,self.root/'again','second');self.assertEqual(record,second);self.assertEqual(trans.call_count,1);self.assertEqual(ai.call_count,1)
  evidence,images=tool_demo.evidence(self.data,self.d);self.assertIn('not the target',evidence['role']);self.assertEqual(len(images),1);self.assertLess(len(images[0]),500000)
 def test_visual_failure_reuses_successful_transcription(self):
  with patch('tool_demo.provider.transcribe',return_value=self.speech) as trans,patch('tool_demo.provider.available',return_value=[]),patch('tool_demo.choose',return_value={'model':'test'}),patch('tool_demo.provider.response',side_effect=[RuntimeError('network failure'),(self.answer,{})]):
   with self.assertRaisesRegex(RuntimeError,'network failure'):tool_demo.prepare(self.data,self.d,self.root/'out','first')
   tool_demo.prepare(self.data,self.d,self.root/'retry','second');self.assertEqual(trans.call_count,1)
 def test_silent_video_skips_transcription(self):
  silent=self.root/'silent.mp4';media.run(['-y','-i',str(self.root/'test.mp4'),'-an','-c:v','copy',str(silent)])
  s=ReleaseStore(self.data)
  try:self.d['sources'][0]['asset']=s.put(silent.read_bytes())
  finally:s.close()
  with patch('tool_demo.provider.transcribe') as trans,patch('tool_demo.provider.available',return_value=[]),patch('tool_demo.choose',return_value={'model':'test'}),patch('tool_demo.provider.response',return_value=(self.answer,{})):
   record=tool_demo.prepare(self.data,self.d,self.root/'silent-out','silent');self.assertFalse(record['has_audio']);self.assertEqual(record['transcript'],'');trans.assert_not_called()
 def test_same_video_uploaded_again_reuses_analysis_with_new_source(self):
  with patch('tool_demo.provider.transcribe',return_value=self.speech),patch('tool_demo.provider.available',return_value=[]),patch('tool_demo.choose',return_value={'model':'test'}),patch('tool_demo.provider.response',return_value=(self.answer,{})) as ai:
   tool_demo.prepare(self.data,self.d,self.root/'out','first')
   self.d['sources'].append({**self.d['sources'][0],'id':'reupload','name':'renamed.mp4'})
   result=tool_demo.prepare(self.data,self.d,self.root/'again','again');self.assertEqual(result['source'],'reupload');self.assertEqual(result['name'],'renamed.mp4');self.assertEqual(ai.call_count,1)
 def test_timeout_preserves_transcript_and_does_not_auto_retry(self):
  with patch('tool_demo.provider.transcribe',return_value=self.speech) as trans,patch('tool_demo.provider.available',return_value=[]),patch('tool_demo.choose',return_value={'model':'test'}),patch('tool_demo.provider.response',side_effect=httpx.ReadTimeout('test')) as ai:
   with self.assertRaisesRegex(Exception,'video and transcript are saved'):tool_demo.prepare(self.data,self.d,self.root/'out','first')
   self.assertEqual(trans.call_count,1);self.assertEqual(ai.call_count,1)
  s=ReleaseStore(self.data)
  try:self.assertIsNotNone(s.db.execute("SELECT payload FROM events WHERE kind='demo_transcript'").fetchone())
  finally:s.close()
 def test_bad_timestamps_keep_valid_speech(self):
  transcript={'segments':[{'start':-1,'end':3,'text':'useful'},{'start':float('nan'),'end':1,'text':'bad'},{'start':2,'end':1},{'start':'bad','end':1}]}
  self.assertEqual(tool_demo.speech_segments(transcript,2),[{'start':0,'end':2,'text':'useful'}])
 @patch('tool_reliability.ai_configured',new=lambda:True)
 def test_worker_saves_understanding_without_geometry_change(self):
  s=ReleaseStore(self.data)
  with patch('tool_jobs.threading.Thread') as thread:dispatch(s,{'action':'tool_demo','project':self.d['id'],'serial':self.d['serial']})
  args=thread.call_args.kwargs['args'];s.close()
  with patch('tool_demo.provider.transcribe',return_value=self.speech),patch('tool_demo.provider.available',return_value=[]),patch('tool_demo.choose',return_value={'model':'test'}),patch('tool_demo.provider.response',return_value=(self.answer,{})):tool_jobs.worker(*args)
  s=ReleaseStore(self.data)
  try:
   d=read(s,self.d['id']);self.assertEqual(d['work']['status'],'ready',d['work']);self.assertIsNone(d['proposal']);self.assertIsNone(d['current']);self.assertIn('demonstration',d)
   image,mime=tool_api.get(s,'/api/tool_source',{'project':[d['id']],'source':['demo'],'format':['demo']});self.assertEqual(mime,'image/jpeg');self.assertTrue(image)
  finally:s.close()
if __name__=='__main__':unittest.main()
