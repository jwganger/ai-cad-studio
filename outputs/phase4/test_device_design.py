"""Complete holder and different-device adaptation acceptance, isolated data only."""
import sys,json,unittest
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parent))
from families import FamilyStore,ROOT,uid,canonical,now,digest,Conflict,IntegrityError,worker
import geometry,api
from device_design import validate
from design_system.backup import Backups,restore_to_new

class CompleteHolders(unittest.TestCase):
 @classmethod
 def setUpClass(cls):
  cls.root=ROOT/'work'/('complete-holders-tests-'+uid());cls.root.mkdir()
  cls.device={'kind':'holder','shape':'rectangular','width_mm':50,'depth_mm':35,'height_mm':80,'clearance_mm':.3,'wall_mm':3,'evidence':'SYNTHETIC physical input fixture','access_confirmed':True,'keep_clear':[],'mount':{'hole_diameter_mm':4,'hole_spacing_mm':40}}
  cls.recipe={'mode':'new','dimensions':cls.device,'device':cls.device,'backing_mm':0,'rib_mm':0}
  cls.report=geometry.run(cls.recipe,cls.root/'initial');cls.core=digest((cls.root/'initial/core.step').read_bytes())
  cls.second={**cls.device,'width_mm':65,'depth_mm':42,'height_mm':90,'evidence':'SYNTHETIC second device'}
  cls.adapted={'mode':'template','source_hash':cls.core,'device':cls.second,'backing_mm':1,'rib_mm':0}
  geometry.run({**cls.adapted,'source_path':str(cls.root/'initial/core.step')},cls.root/'adapted')
 def setUp(self):self.s=FamilyStore(self.root/('store-'+uid()));self.pid=self.s.create_family('SYNTHETIC complete holder',dimensions=self.device,confirmed=True)
 def tearDown(self):self.s.close()
 def option(self,recipe=None,folder=None,kind='family'):
  recipe=recipe or self.recipe;folder=folder or self.root/'initial';head=self.s.project(self.pid)['head'];m=self.s.ingest_family(folder,recipe,head);o=self.s.proposal(self.pid,head,kind,m,'SYNTHETIC complete holder');self.s.db.execute('INSERT INTO p4_options VALUES(?,?,?,?,?,?,?)',(o,self.pid,canonical(recipe),self.s.context(self.pid),digest(canonical(recipe).encode()),'[]',now()));return o
 def approve(self,o):return self.s.accept_option(o,'approve',True,True)
 def test_complete_body_is_editable_and_device_can_be_removed(self):
  r=self.report;self.assertTrue(r['checks']['mesh']['passed']);self.assertEqual(r['checks']['device']['device_collision_mm3'],0);self.assertEqual(r['checks']['device']['removal_collision_mm3'],0)
  self.assertIn('device',json.loads((self.root/'initial/view.json').read_text()))
  import cadquery as cq
  body=cq.importers.importStep(str(self.root/'initial/model.step')).val();core=cq.importers.importStep(str(self.root/'initial/core.step')).val();self.assertGreater(body.Volume(),core.Volume()*2)
 def test_different_device_preserves_exact_mount_and_historical_standard(self):
  self.approve(self.option());old=self.s.project(self.pid)['head'];asset=self.s.version(old)['model']['operations'][0]['core_asset'];raw=self.s.asset(asset)
  sid=self.s.standard_candidate('SYNTHETIC proven fixture mount','mating',asset,{'hole_spacing_mm':40,'hole_diameter_mm':4},'SYNTHETIC');self.s.confirm_standard(sid,'SYNTHETIC',True);self.s.bind_interface(self.pid,sid,True)
  self.approve(self.option(self.adapted,self.root/'adapted'));head=self.s.project(self.pid)['head'];self.assertNotEqual(old,head);self.assertEqual(self.s.asset(asset),raw);self.assertEqual(self.s.version(head)['model']['operations'][0]['core_asset'],asset);self.assertEqual(self.s.version(old)['model']['operations'][0]['recipe']['device']['width_mm'],50);self.s.verify()
 def test_branch_preserves_parent_and_adapts_other_device(self):
  self.approve(self.option());old=self.s.project(self.pid)['head'];self.s.db.execute('INSERT INTO p4_previews VALUES(?,?,?)',(old,canonical(self.s.version(old)['model']),now()));derived=self.s.create_family('SYNTHETIC larger battery',old,confirmed=True)
  j=self.s.adapt_device(derived,{k:v for k,v in self.second.items() if k!='mount'});r=json.loads(self.s.db.execute('SELECT request FROM p4_jobs WHERE id=?',(j,)).fetchone()[0]);self.assertEqual(r['recipe']['source_hash'],self.core);self.assertEqual(r['recipe']['device']['width_mm'],65);self.assertEqual(self.s.project(self.pid)['head'],old)
 def test_missing_or_conflicting_physical_input_is_not_invented(self):
  for key in ['width_mm','height_mm','wall_mm','clearance_mm','evidence']:
   bad=dict(self.device);bad.pop(key)
   with self.assertRaises(ValueError):validate(bad)
  with self.assertRaises(ValueError):validate({**self.device,'access_confirmed':False})
 def test_worker_cannot_substitute_other_device(self):
  wrong={**self.recipe,'device':self.second}
  with self.assertRaises(IntegrityError):self.s.ingest_family(self.root/'initial',wrong,self.s.project(self.pid)['head'])
 def test_new_holes_need_real_dimensions_and_edge_clearance(self):
  from device_design import mount
  with self.assertRaises(ValueError):mount({**self.device,'mount':{}})
  with self.assertRaises(ValueError):mount({**self.device,'mount':{'hole_diameter_mm':4,'hole_spacing_mm':79}})
 def test_round_device_full_generation(self):
  d={**self.device,'shape':'round','depth_mm':50};r=geometry.run({'mode':'new','dimensions':d,'device':d,'backing_mm':0},self.root/('round-'+uid()));self.assertTrue(r['checks']['mesh']['passed']);self.assertEqual(r['checks']['device']['removal_collision_mm3'],0)
 def test_connector_keep_clear_is_geometry_not_only_a_note(self):
  d={**self.device,'keep_clear':[{'label':'front connector','min':[-8,30,8],'max':[8,70,25]}]};r=geometry.run({'mode':'new','dimensions':d,'device':d,'backing_mm':0},self.root/('access-'+uid()));self.assertEqual(r['checks']['device']['keep_clear_mm3']['front connector'],0);self.assertTrue(r['checks']['mesh']['passed'])
 def test_keep_clear_conflicting_with_preserved_mount_is_blocked(self):
  d={**self.device,'keep_clear':[{'label':'impossible back control','min':[-5,-30,25],'max':[5,0,35]}]}
  with self.assertRaises(ValueError):geometry.run({'mode':'new','dimensions':d,'device':d,'backing_mm':0},self.root/('collision-'+uid()))
 def test_confirmed_capture_values_only(self):
  h=self.s.project(self.pid)['head'];self.s.measure({'project':self.pid,'version':h,'dimension':'width','region':'device','value_mm':50,'source':'typed','confirmed':True});self.assertEqual(self.s.device_measurements(self.pid)['values']['width_mm'],50)
  self.s.measure({'project':self.pid,'version':h,'dimension':'width','region':'device','value_mm':60,'source':'typed','confirmed':True})
  with self.assertRaises(Conflict):self.s.device_measurements(self.pid)
 def test_rejected_adaptation_does_not_repeat(self):
  self.approve(self.option());o=self.option(self.adapted,self.root/'adapted');self.s.accept_option(o,'reject',True)
  with self.assertRaises(Conflict):self.s.queue_recipe(self.pid,self.adapted)
 def test_no_guessed_physical_pass_and_full_test_path_can_promote(self):
  self.approve(self.option());head=self.s.project(self.pid)['head']
  with self.assertRaises(IntegrityError):self.s.promote(self.pid,head,'SYNTHETIC',True)
  o=self.option(kind='fit_coupon');self.approve(o);self.s.stage_feedback(self.pid,o,'pass','SYNTHETIC physical result fixture only',True);self.s.advance(self.pid,True)
  for k in ['fit','latch','strength','visual','actual_device_access']:self.s.feedback(self.pid,head,k,'pass','SYNTHETIC test record only',True)
  self.s.promote(self.pid,head,'SYNTHETIC approval only',True);self.assertTrue(next(x for x in self.s.bases() if x['version']==head)['proven'])
 def test_different_devices_cannot_be_blended_even_with_same_mount(self):
  self.approve(self.option());a=self.option();b=self.option(self.adapted,self.root/'adapted')
  with self.assertRaises(Conflict):self.s.combine(self.pid,a,b)
 def test_coupon_preserves_mount_and_is_smaller_than_full_holder(self):
  import cadquery as cq
  d={**self.device,'fit_coupon':True};out=self.root/('coupon-'+uid());r=geometry.run({'mode':'new','dimensions':d,'device':d,'backing_mm':0},out)
  self.assertTrue(r['checks']['mesh']['passed']);self.assertEqual(r['checks']['protected_removed_mm3'],0);self.assertLess(cq.importers.importStep(str(out/'model.step')).val().Volume(),cq.importers.importStep(str(self.root/'initial/model.step')).val().Volume())
 def test_tolerance_cannot_claim_value_not_in_tested_model(self):
  self.approve(self.option());o=self.option(kind='fit_coupon');self.approve(o);self.s.stage_feedback(self.pid,o,'pass','SYNTHETIC only',True)
  with self.assertRaises(IntegrityError):self.s.tolerance(self.pid,.8,'SYNTHETIC wrong value',True)
  self.s.tolerance(self.pid,.3,'SYNTHETIC actual fixture clearance',True)
 def test_recovery_retains_device_recipe(self):
  self.approve(self.option());self.approve(self.option(self.adapted,self.root/'adapted'));snap=Backups(self.s,self.root/('backups-'+uid())).create();dest=self.root/('restore-'+uid());restore_to_new(snap,dest,True);r=FamilyStore(dest)
  try:r.verify();self.assertEqual(r.recipe(self.pid)['device']['width_mm'],65);self.assertEqual(r.recipe(self.pid)['source_hash'],self.core)
  finally:r.close()

if __name__=='__main__':unittest.main(verbosity=2)
