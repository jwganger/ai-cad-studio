import sys,json,copy,unittest
from pathlib import Path
from unittest.mock import patch
ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT/'outputs/tool-studio'));sys.path.insert(0,str(ROOT/'outputs/tool-studio'))
from test_adapt import AdaptTests
from tool_store import ReleaseStore,create,save,read,dispatch,uid,now
from tool_adapt import execute
from tool_adapt_geometry import cq,analyze
from tool_geometry import mesh_view
import tool_jobs,tool_api

class Flow(unittest.TestCase):
 @patch('tool_reliability.ai_configured',new=lambda:True)
 def test_worker_preview_decisions_and_failure(self):
  AdaptTests.setUpClass();f=AdaptTests
  root=ROOT/'work'/('adapt-flow-'+uid());root.mkdir();data=root/'data';s=ReleaseStore(data);d=create(s,{'name':'Adapt integration fixture'})
  def assets(shape,name):
   path=root/(name+'.step');cq.exporters.export(shape,str(path));return {'model.step':s.put(path.read_bytes()),'view.json':s.put(json.dumps(mesh_view(shape,name)).encode())}
  rev={'id':uid(),'assets':assets(f.h,'holder'),'features':[],'created':now(),'note':'fixture','unknowns':[],'scaled':False}
  d.update(kind='accessory',target_tool={'assets':assets(f.b,'battery'),'name':'fixture battery','revision':'fixture','position':{'rotation':[0,0,0],'translation':[0,0,0]},'scale_confirmed':True},holder_position={'rotation':[0,0,0],'translation':[9,8,7]})
  d['proposal']={'kind':'import','base':None,'revision':rev,'starting_position':{'rotation':[0,0,0],'translation':[0,0,0]},'starting_candidate':'fixture'};save(s,d,d['serial']);original=copy.deepcopy(d)
  plan={**copy.deepcopy(f.plan),'question':'','summary':'Local relief with unchanged mounting support','features':[{'part':part,'role':'guide','face_ids':['f0'],'confidence':'high','reason':'fixture'} for part in ['holder','battery']],'candidates':[{**copy.deepcopy(f.c),'name':'Local relief','reason':'test local fit'}],'uncertainties':[]}
  def response(ident,*args):return ({'acceptable':True,'summary':'Fixture accepted','issues':[]} if '-review-' in ident else plan),{'fixture':True}
  with patch('tool_jobs.threading.Thread') as thread:
   d=dispatch(s,{'action':'tool_adapt','project':d['id'],'serial':d['serial'],'clearance':.3})
  args=thread.call_args.kwargs['args'];s.close()
  with patch('tool_adapt.request',side_effect=response):tool_jobs.worker(*args)
  s=ReleaseStore(data);d=read(s,d['id']);self.assertEqual(d['work']['status'],'ready',d['work']);self.assertEqual(d['proposal']['kind'],'adapt');self.assertEqual(d['current'],rev['id']);self.assertEqual(d['holder_position'],original['holder_position']);self.assertTrue(d['adaptation']['attempts'][0]['passed'])
  # API progress is independent of serial and does not break worker conflict checks.
  api,_=tool_api.get(s,'/api/tool',{'project':[d['id']]});self.assertIn('phase',api['work'])
  ready=copy.deepcopy(d)
  d=dispatch(s,{'action':'tool_decide','project':d['id'],'serial':d['serial'],'decision':'reject'});self.assertEqual(d['current'],rev['id']);self.assertEqual(d['holder_position'],original['holder_position']);self.assertIsNone(d['proposal'])
  d['proposal']=ready['proposal'];d['adaptation']=ready['adaptation'];save(s,d,d['serial'])
  d=dispatch(s,{'action':'tool_decide','project':d['id'],'serial':d['serial'],'decision':'keep'});self.assertEqual(d['holder_position']['translation'],[0,0,0]);self.assertNotEqual(d['current'],rev['id']);self.assertEqual(d['adapt_memory'][-1]['decision'],'keep')
  before=copy.deepcopy(d)
  with patch('tool_jobs.threading.Thread') as thread:d=dispatch(s,{'action':'tool_adapt','project':d['id'],'serial':d['serial'],'clearance':.3})
  args=thread.call_args.kwargs['args'];s.close()
  with patch('tool_adapt.request',side_effect=RuntimeError('AI service timed out')):tool_jobs.worker(*args)
  s=ReleaseStore(data);d=read(s,d['id']);self.assertEqual(d['work']['status'],'failed');self.assertEqual(d['current'],before['current']);self.assertIsNone(d['proposal']);s.close()

if __name__=='__main__':unittest.main(verbosity=2)
