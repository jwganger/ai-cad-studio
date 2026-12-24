import sys,unittest,tempfile
from unittest.mock import patch
sys.path.insert(0,'outputs/tool-studio')
import tool_references as r
class Tests(unittest.TestCase):
 def test_all_types_and_untrusted_results(self):
  raw=b'<rss><channel><item><title>Bauer 2501C-B drawing</title><link>https://example.org/drawing.pdf</link><description>dimensions</description></item><item><title>Bauer Hockey</title><link>https://example.org/hockey</link></item><item><title>Bad</title><link>javascript:alert(1)</link></item></channel></rss>'
  with patch.object(r,'fetch',return_value=(raw,'')):
   out=r.search_materials({'brand':'Bauer','model':'2501C-B','confirmed':True})
  self.assertEqual(len(out['groups']),7)
  for g in out['groups']:
   self.assertEqual(len(g['results']),1);self.assertFalse(g['results'][0]['dimensions_verified']);self.assertIn('2501C-B',g['search_url']);self.assertIn('verify variant',g['results'][0]['model_match'])
 def test_failure_and_identity(self):
  with self.assertRaises(ValueError):r.search_materials({'model':'x'})
  with patch.object(r,'fetch',side_effect=RuntimeError('offline')):
   out=r.search_materials({'brand':'Bauer','model':'2501C-B','confirmed':True})
  self.assertTrue(all(g['status']=='unavailable' and g['search_url'] for g in out['groups']))
if __name__=='__main__':unittest.main()
