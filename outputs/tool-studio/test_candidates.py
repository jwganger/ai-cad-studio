import unittest,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'phase3'))
import trimesh
from tool_candidates import compare
from unittest import TestCase
from tool_store import *
from unittest.mock import patch
class RankGeometry(unittest.TestCase):
 def test_enclosing_solid_costs_more_than_open_frame(self):
  target=trimesh.creation.box([20,30,10]);solid=trimesh.creation.box([25,35,15])
  # Four walls with a central opening, built without a boolean engine.
  walls=[]
  for size,at in [([2,35,15],[-11.5,0,0]),([2,35,15],[11.5,0,0]),([21,2,15],[0,-16.5,0]),([21,2,15],[0,16.5,0])]:
   m=trimesh.creation.box(size);m.apply_translation(at);walls.append(m)
  frame=trimesh.util.concatenate(walls)
  a=compare(solid,target,1.5);b=compare(frame,target,1.5)
  self.assertLess(b['cost'],a['cost'])
class RankWorkflow(TestCase):
 def setUp(self):
  self.s=ReleaseStore(Path('work')/('rank-test-'+uid()));self.d=create(self.s,{'name':'Test'})
 def tearDown(self):self.s.close()
 def action(self,kind,**kw):self.d=dispatch(self.s,{'action':'tool_'+kind,'project':self.d['id'],'serial':self.d['serial'],**kw})
 def test_candidate_preview_does_not_reposition_current(self):
  rev={'assets':{'model.step':self.s.put(b'test fixture')}};self.d['target_tool']={'revision':'target','position':{'translation':[0,0,0],'rotation':[0,0,0]}}
  self.d['starting_designs']={'target_revision':'target','results':[{'id':'known','editable':True,'asset':rev['assets']['model.step'],'name':'test','format':'step','position':{'translation':[3,4,5],'rotation':[0,0,90]}}]};save(self.s,self.d,self.d['serial'])
  with patch('tool_jobs.threading.Thread'):
   self.action('choose_starting_design',candidate='known')
  self.assertEqual(self.d['target_tool']['position']['translation'],[0,0,0]);self.assertEqual(self.d['work']['request']['starting_position']['translation'],[3,4,5])
if __name__=='__main__':unittest.main()
