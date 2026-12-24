import sys,tempfile,copy,unittest
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parent))
from tool_store import ReleaseStore,create,dispatch,read
from manual_cad import worker
from manual_geometry import build_bodies,volume,export,read_step,bounds
import tool_api
class ManualCADTests(unittest.TestCase):
 def test_saved_history_lifecycle(self):
  with tempfile.TemporaryDirectory() as folder:
   s=ReleaseStore(Path(folder)/'data');d=create(s,{'name':'Manual test'})
   ops=[{'id':'plate','type':'extrude','name':'Plate','width':60,'height':40,'length':4},{'id':'hole','type':'extrude','name':'Hole','profile':'circle','width':5,'length':6,'origin':[10,10,-1],'mode':'cut','target':'plate'}]
   with patch('manual_cad.threading.Thread') as thread:d=dispatch(s,{'action':'tool_manual','project':d['id'],'serial':d['serial'],'operations':ops})
   args=thread.call_args.kwargs['args'];s.close();worker(*args);s=ReleaseStore(Path(folder)/'data');d=read(s,d['id']);self.assertEqual(d['work']['status'],'ready',d['work']);ready=copy.deepcopy(d)
   data,mime=tool_api.get(s,'/api/tool_export',{'project':[d['id']],'revision':['preview'],'body':['plate'],'file':['model.step']});self.assertTrue(data)
   view,_=tool_api.get(s,'/api/tool_view',{'project':[d['id']],'revision':['preview']});self.assertTrue(view['bodies']);self.assertTrue(view['edges'])
   d=dispatch(s,{'action':'tool_decide','project':d['id'],'serial':d['serial'],'decision':'keep'});self.assertTrue(d['scale']);self.assertEqual(d['revisions'][-1]['manual']['operations'],ops)
   kept=d['current']
   d=dispatch(s,{'action':'tool_manual_history','project':d['id'],'serial':d['serial'],'direction':'undo'});self.assertIsNone(d['current']);self.assertIsNone(d['scale'])
   d=dispatch(s,{'action':'tool_manual_history','project':d['id'],'serial':d['serial'],'direction':'redo'});self.assertEqual(d['current'],kept);self.assertTrue(d['scale'])
   ops[0]['width']=70
   with patch('manual_cad.threading.Thread') as thread:d=dispatch(s,{'action':'tool_manual','project':d['id'],'serial':d['serial'],'operations':ops})
   args=thread.call_args.kwargs['args'];s.close();worker(*args);s=ReleaseStore(Path(folder)/'data');d=read(s,d['id']);self.assertEqual(d['work']['status'],'ready',d['work']);self.assertAlmostEqual(d['proposal']['revision']['bounds'][3],70)
   d=dispatch(s,{'action':'tool_decide','project':d['id'],'serial':d['serial'],'decision':'reject'});self.assertEqual(d['current'],kept)
   with self.assertRaises(Exception):dispatch(s,{'action':'tool_manual','project':d['id'],'serial':0,'operations':ops})
   s.close()
 def test_source_copy_import(self):
  source=Path(__file__).resolve().parents[1]/'phase0/source-evidence/components/Milwaukee_Packout_Cleat_0_Cleat_body_0.step'
  original=source.read_bytes();b,n=build_bodies([{'id':'move','type':'move','target':'import-1','translation':[10,0,0]}],source)
  before=bounds(read_step(source));after=bounds(b['import-1']);self.assertAlmostEqual(after[0]-before[0],10);self.assertEqual(source.read_bytes(),original)
 def test_invalid_edits(self):
  base={'id':'base','type':'extrude','width':40,'height':20,'length':4}
  backward,_=build_bodies([dict(base,length=-2)])
  self.assertAlmostEqual(bounds(backward['base'])[2],-2,places=5)
  self.assertAlmostEqual(bounds(backward['base'])[5],0,places=5)
  for op in [dict(base,width=float('nan')),dict(base,length=0),dict(base,length=-.005),dict(base,length=-1001)]:
   with self.assertRaises(ValueError):build_bodies([op])
  with self.assertRaises(ValueError):build_bodies([base,{'id':'hole','type':'extrude','profile':'circle','width':5,'length':10,'mode':'cut','target':'base','origin':[500,0,0]}])
if __name__=='__main__':unittest.main(verbosity=2)
