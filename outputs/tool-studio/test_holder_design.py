import copy,json,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
from tool_holder_template import cq,local_parts,verify,coupon,validate
from tool_adapt_geometry import analyze
from tool_design import validate_spec,ROLES,execute,fingerprint
from tool_store import ReleaseStore,create,save,read,dispatch,uid,now
from tool_geometry import mesh_view
import tool_jobs,tool_api

def fixture():
 spec={'summary':'Resize the guides while retaining the mounting plate','question':'','connection_type':'parallel_sliding_rails','operation_explanation':'Slide the plate along the rails to the rear stop','release_explanation':'Slide it back out through the open end; no elastic latch','evidence_source_ids':['holder','battery'],'features':[], 'uncertainties':['Physical fit untested'],
 'parameters':{'inner_width':16,'rail_length':25,'wall_thickness':2,'rail_height':8,'lip_depth':2,'lip_thickness':2,'stop_thickness':2,'back_thickness':2,'center_x':15,'start_y':2,'base_z':2},
 'frame':{'rotation':[0,0,0],'translation':[0,0,0]},'battery_position':{'rotation':[0,0,0],'translation':[0,0,0]},
 'edit_regions':[[5,2,2,9,27,10],[21,2,2,25,27,10],[5,27,2,25,29,10]]}
 spec['parameter_reasons']={k:'Synthetic known dimension' for k in spec['parameters']}
 h=cq.Solid.makeBox(30,35,2)
 for p in local_parts(spec):h=h.fuse(p)
 h=h.fuse(cq.Solid.makeBox(2,5,3,cq.Vector(7,5,2)))
 for x,y in [(3,3),(27,3),(3,32),(27,32)]:h=h.cut(cq.Solid.makeCylinder(1,2,cq.Vector(x,y,0)))
 h=h.clean();b=cq.Solid.makeBox(14,19,3,cq.Vector(8,7,3))
 faces=analyze(h)['faces']
 def face(axis,value,normal):return next(f['id'] for f in faces if abs(f['center'][axis]-value)<.01 and abs(f['normal'][axis]-normal)<.01)
 ids={'mounting_back':face(2,0,-1),'left_guide':face(0,7,1),'right_guide':face(0,23,-1),'seating_stop':face(1,27,-1),'release_access':face(1,2,-1),'battery_interface':'f0'}
 for role in ROLES:spec['features'].append({'role':role,'part':'battery' if role=='battery_interface' else 'holder','face_ids':[ids[role]],'confidence':'high','explanation':'Known synthetic fixture'})
 return h,b,spec

class HolderDesign(unittest.TestCase):
 @classmethod
 def setUpClass(cls):cls.h,cls.b,cls.spec=fixture()
 def test_both_strategies_keep_mounts_and_validate_motion(self):
  for strategy in ['local_adjustment','rebuild_interface']:
   r,c=verify(self.h,self.b,self.spec,strategy,.3,[],[])
   self.assertTrue(c['passed'],c['issues']);self.assertEqual(len(analyze(r)['mounts']),4)
   self.assertGreater(max(c['metrics']['stop_probe_overlap']),.1);self.assertEqual(len(coupon(r,self.spec).Solids()),1)
 def test_unknown_and_uncertain_features_are_blocked(self):
  a={'holder':analyze(self.h),'battery':analyze(self.b)}
  bad=copy.deepcopy(self.spec);bad['features'][0]['face_ids']=['not-real']
  with self.assertRaisesRegex(ValueError,'unknown faces'):validate_spec(bad,a)
  bad=copy.deepcopy(self.spec);bad['features'][1]['confidence']='low'
  with self.assertRaisesRegex(ValueError,'Uncertain'):validate_spec(bad,a)
 def test_backing_cut_and_closed_opening_rejected(self):
  bad=copy.deepcopy(self.spec);bad['edit_regions'][0][2]=0
  with self.assertRaisesRegex(ValueError,'mounting back'):validate(bad)
  bad=copy.deepcopy(self.spec);bad['parameters']['lip_depth']=8
  with self.assertRaisesRegex(ValueError,'close'):validate(bad)
 def test_recipe_fingerprint_changes_with_evidence_and_protection(self):
  base={'assets':{'model.step':'holder'}};d={'target_tool':{'assets':{'model.step':'battery'},'scale_confirmed':False},'sources':[]}
  first=fingerprint(d,base);d['protections']=[{'bounds':[0,0,0,1,1,1]}];self.assertNotEqual(first,fingerprint(d,base))
  d['protections']=[];d['sources']=[{'id':'video','asset':'new-video','kind':'working_demo','mime':'video/mp4'}];self.assertNotEqual(first,fingerprint(d,base))
 def test_wrong_feature_directions_and_back_plane_rejected(self):
  a={'holder':analyze(self.h),'battery':analyze(self.b)};bad=copy.deepcopy(self.spec);bad['features'][1]['face_ids']=bad['features'][0]['face_ids']
  with self.assertRaisesRegex(ValueError,'rail directions'):validate_spec(bad,a)
  bad=copy.deepcopy(self.spec);bad['parameters']['base_z']=1
  with self.assertRaisesRegex(ValueError,'mounting back'):validate_spec(bad,a)
 def test_unsupported_connection_is_not_forced_into_template(self):
  bad=copy.deepcopy(self.spec);bad['connection_type']='unsupported_or_uncertain'
  with self.assertRaisesRegex(ValueError,'different design family'):validate_spec(bad,{'holder':analyze(self.h),'battery':analyze(self.b)})
 def test_wrong_pose_and_missing_stop_fail(self):
  bad=copy.deepcopy(self.spec);bad['battery_position']['translation']=[0,0,-2]
  _,c=verify(self.h,self.b,bad,'local_adjustment',.3,[],[]);self.assertFalse(c['passed'])
  bad=copy.deepcopy(self.spec);bad['parameters']['rail_length']=40
  _,c=verify(self.h,self.b,bad,'rebuild_interface',.3,[],[]);self.assertIn('Seating stop',str(c['issues']))
 @patch('tool_reliability.ai_configured',new=lambda:True)
 def test_real_cad_worker_preview_reject_keep_and_coupon_scope(self):
  with tempfile.TemporaryDirectory() as tmp:
   root=Path(tmp);data=root/'data';s=ReleaseStore(data);d=create(s,{'name':'Functional holder fixture'})
   def assets(shape,label):
    path=root/(label+'.step');cq.exporters.export(shape,str(path));return {'model.step':s.put(path.read_bytes()),'view.json':s.put(json.dumps(mesh_view(shape,label)).encode())}
   base={'id':uid(),'created':now(),'assets':assets(self.h,'holder'),'features':[],'unknowns':[],'bounds':analyze(self.h)['bounds'],'scaled':True,'note':'Fixture original'}
   d.update(kind='accessory',target_tool={'revision':'battery-v1','assets':assets(self.b,'battery'),'scale_confirmed':True,'position':{'rotation':[0,0,0],'translation':[0,0,0]}},proposal={'kind':'import','base':None,'revision':base},holder_position={'rotation':[0,0,0],'translation':[2,3,4]});save(s,d,d['serial'])
   def response(ident,*args):return (copy.deepcopy(self.spec) if '-functional-plan' in ident else {'acceptable':True,'summary':'Fixture agrees','issues':[]}),{'test_only':True}
   with patch('tool_jobs.threading.Thread') as thread:d=dispatch(s,{'action':'tool_holder_design','project':d['id'],'serial':d['serial'],'clearance':.3})
   args=thread.call_args.kwargs['args'];s.close()
   with patch('tool_design.request',side_effect=response):tool_jobs.worker(*args)
   s=ReleaseStore(data)
   try:
    d=read(s,d['id']);self.assertEqual(d['work']['status'],'ready',d['work']);self.assertEqual(d['holder_design']['status'],'preview',d.get('holder_design'));self.assertEqual(d['proposal']['kind'],'holder_design');self.assertEqual(d['holder_position']['translation'],[2,3,4]);self.assertEqual(len(d['holder_design']['attempts']),2)
    raw,mime=tool_api.get(s,'/api/tool_fit_test',{'project':[d['id']],'file':['model.stl']});self.assertTrue(raw);self.assertEqual(mime,'model/stl');ready=copy.deepcopy(d)
    d=dispatch(s,{'action':'tool_decide','project':d['id'],'serial':d['serial'],'decision':'reject'});self.assertEqual(d['holder_design']['status'],'rejected');self.assertEqual(d['current'],base['id'])
    with self.assertRaisesRegex(Exception,'No fit-test'):tool_api.get(s,'/api/tool_fit_test',{'project':[d['id']]})
    d['proposal']=ready['proposal'];d['holder_design']=ready['holder_design'];save(s,d,d['serial'])
    d=dispatch(s,{'action':'tool_decide','project':d['id'],'serial':d['serial'],'decision':'keep'});self.assertEqual(d['holder_design']['status'],'kept');self.assertEqual(d['holder_position']['translation'],[0,0,0])
    d['target_tool']['scale_confirmed']=False;save(s,d,d['serial'])
    with self.assertRaisesRegex(Exception,'Confirm the battery scale'):tool_api.get(s,'/api/tool_fit_test',{'project':[d['id']],'file':['model.stl']})
   finally:s.close()

if __name__=='__main__':unittest.main(verbosity=2)
