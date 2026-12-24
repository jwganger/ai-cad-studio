import unittest,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
import evidence as e
class Tests(unittest.TestCase):
 def obs(self,value,source='owner_manual',reviewed=True,feature='rail_spacing',**kw):return e.observation(feature,value,'mm',source,{'reference':'synthetic-test'},reviewed,**kw)
 def test_owner_overrides_all_estimates(self):
  rows=[self.obs(50)]+[self.obs(70,s) for s in ['video_visual','photo_inferred','published_reference','model_guess']];r=e.choose(rows,'rail_spacing');self.assertEqual(r['value_mm'],50);self.assertEqual(len(r['overridden']),4)
 def test_spoken_conflicts_with_manual(self):
  r=e.choose([self.obs(50),self.obs(51,'owner_spoken')],'rail_spacing');self.assertEqual(r['state'],'conflict');self.assertIsNone(r['value_mm'])
 def test_no_averaging(self):self.assertEqual(e.choose([self.obs(50),self.obs(50.01)],'rail_spacing')['state'],'conflict')
 def test_unreviewed_owner_not_fit_ready(self):self.assertFalse(e.fit_readiness([self.obs(50,reviewed=False)],['rail_spacing'])['ready'])
 def test_inference_never_fit_ready(self):
  for source in ['video_visual','photo_inferred','published_reference','model_guess']:self.assertFalse(e.fit_readiness([self.obs(50,source)],['rail_spacing'])['ready'])
 def test_source_priority_order(self):
  for first,second in [('video_visual','photo_inferred'),('photo_inferred','published_reference'),('published_reference','model_guess')]:self.assertEqual(e.choose([self.obs(50,first),self.obs(51,second)],'rail_spacing')['value_mm'],50)
 def test_correction_retains_original(self):
  a=self.obs(50);b=self.obs(51,supersedes=a['id']);self.assertEqual(e.choose([a,b],'rail_spacing')['value_mm'],51);self.assertEqual(a['value_mm'],50)
 def test_weaker_cannot_correct_owner(self):
  a=self.obs(50);b=self.obs(51,'published_reference',supersedes=a['id'])
  with self.assertRaises(e.IntegrityError):e.choose([a,b],'rail_spacing')
 def test_cycles_rejected(self):
  a=self.obs(50);b=self.obs(50,supersedes=a['id']);a['supersedes']=b['id']
  with self.assertRaises(e.IntegrityError):e.choose([a,b,self.obs(51)],'rail_spacing')
 def test_units(self):self.assertEqual(e.observation('width',2,'in','owner_manual',{'reference':'test'})['value_mm'],50.8)
 def test_missing_feature_requests_measurement(self):self.assertEqual(e.choose([],'rail_depth')['state'],'missing')
 def test_known_dimensions_do_not_imply_physical_verification(self):
  d=e.fit_readiness([self.obs(3,feature=f) for f in e.CRITICAL]);self.assertTrue(d['ready']);self.assertFalse(d['verified']);self.assertTrue(d['physical_fit_required'])
if __name__=='__main__':unittest.main(verbosity=2)
