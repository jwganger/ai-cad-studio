import unittest
from test_tools import Tools,feature
from tool_store import *
from tool_geometry import build
class Accessory(Tools):
 def test_link_import_cut(self):
  parent=self.geometry();self.action('save_library');pid=self.d['id'];original=read(self.s,pid)
  a={'action':'tool_create_accessory','tool':pid,'request_id':'same'};self.d=dispatch(self.s,a);self.assertEqual(dispatch(self.s,a)['id'],self.d['id'])
  self.assertEqual(self.d['target_tool']['revision'],parent['id'])
  out=self.folder/'hanger';build({'features':[feature(size=[30,50,15])]},out)
  cap=self.attach(mime='model/stl',raw=(out/'model.stl').read_bytes());self.action('source',capture=cap,view='detail')
  self.job('import',source=cap);self.assertEqual(self.d['work']['status'],'ready',self.d['work']);self.assertIsNotNone(self.d['proposal']);self.job('accessory_check');self.assertEqual(self.d['work']['status'],'ready',self.d['work']);self.assertTrue(self.d['clearance_check']['view']['faces']);self.action('decide',decision='keep')
  prior=self.d['current'];self.job('accessory_check');self.assertEqual(self.d['work']['status'],'ready',self.d['work']);self.assertGreater(self.d['clearance_check']['overlap'],1)
  self.job('accessory_cut',clearance=.3);self.assertEqual(self.d['work']['status'],'ready',self.d['work']);self.assertEqual(self.d['current'],prior);self.assertIsNotNone(self.d['proposal']);self.action('decide',decision='reject');self.assertEqual(read(self.s,pid),original)
if __name__=='__main__':unittest.main()
