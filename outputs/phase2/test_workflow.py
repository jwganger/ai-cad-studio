"""Real worker artifacts; all approvals/results here are synthetic software-test fixtures."""
import unittest,json,copy,sqlite3
from pathlib import Path
from records import DesignStore,ROOT,REGION,IntegrityError,Conflict,uid,digest,canonical
from design_system.backup import Backups,restore_to_new,inspect_snapshot
import server

class Workflow(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.test_root=ROOT/'work'/('phase2-tests-'+uid());cls.test_root.mkdir()
        cls.s=DesignStore(cls.test_root/'store')
        cls.baseline=ROOT/'work/phase2-trials/baseline-v2'
        cls.thick=cls.s.ingest(ROOT/'work/phase2-trials/thicken-2mm')
        cls.coupon=cls.s.ingest(ROOT/'work/phase2-trials/coupon')
        server.EXPORTS=cls.test_root/'exports'
    @classmethod
    def tearDownClass(cls):cls.s.close()
    def setUp(self):
        self.pid=self.s.bootstrap('SOFTWARE TEST '+self._testMethodName,self.baseline);self.vid=self.s.project(self.pid)['head'];self.s.adopt(self.pid,True)
    def prop(self,model=None,kind='thicken'):
        return self.s.proposal(self.pid,self.s.project(self.pid)['head'],kind,model or self.thick,'Synthetic test proposal')
    def interface(self):
        p=self.prop(self.coupon,'fit_coupon');self.s.decide(p,'approve',True);return p
    def advance(self):
        p=self.interface();self.s.stage_feedback(self.pid,p,'pass','SYNTHETIC TEST ONLY; no physical test performed',True);self.s.advance(self.pid,True)
    def export(self,**kw):
        d={'project':self.pid,'version':self.vid,'request_id':uid(),'confirmed':True};d.update(kw);return server.export_stl(self.s,d)
    def test_selection_and_intent_fail_closed(self):
        sel={'version':self.vid,'region':REGION};r=self.s.parse_intent(self.pid,self.vid,sel,'Make this 2 mm thicker outward');self.assertEqual(r['amount_mm'],2)
        for text in ['make it thicker','2 mm and 3 mm thicker outward','make clasp 2 mm thicker outward','make it -2 mm thicker outward','make it 5 mm thicker outward']:
            with self.subTest(text=text),self.assertRaises(IntegrityError):self.s.parse_intent(self.pid,self.vid,sel,text)
        for selection in [None,{'version':'old','region':REGION},{'version':self.vid,'region':'lower-band'},{**sel,'face':'not-a-face'}]:
            with self.subTest(selection=selection),self.assertRaises(IntegrityError):self.s.parse_intent(self.pid,self.vid,selection,'2 mm thicker outward')
        view=json.loads(self.s.asset(self.s.version(self.vid)['model']['operations'][0]['view_asset']))
        face=next(f for f in view['faces'] if f['region']==REGION)
        self.assertEqual(self.s.parse_intent(self.pid,self.vid,{**sel,'face':face['id']},'2 mm thicker outward')['amount_mm'],2)
    def test_new_failed_coupon_cannot_reuse_old_pass(self):
        self.advance();latest=self.interface()
        self.s.stage_feedback(self.pid,latest,'fail','SYNTHETIC latest coupon fails',True)
        with self.assertRaises(IntegrityError):self.s.advance(self.pid,True)
        self.s.stage_feedback(self.pid,latest,'not_run','SYNTHETIC incomplete retest',True)
        with self.assertRaises(IntegrityError):self.s.advance(self.pid,True)
        self.s.stage_feedback(self.pid,latest,'pass','SYNTHETIC completed retest',True)
        self.s.advance(self.pid,True)
    def test_later_interface_failure_blocks_released_export(self):
        self.advance()
        for name in ['fit','latch','strength','visual','actual_device_access']:self.s.feedback(self.pid,self.vid,name,'pass','SYNTHETIC TEST ONLY',True)
        promotion=self.s.promote(self.pid,self.vid,'SYNTHETIC TEST ONLY',True)
        self.export(purpose='production');latest=self.interface()
        self.s.stage_feedback(self.pid,latest,'fail','SYNTHETIC later failure',True)
        with self.assertRaises(IntegrityError):self.export(purpose='production')
        self.assertEqual(self.s.db.execute('SELECT version_id FROM p2_promotions WHERE id=?',(promotion,)).fetchone()[0],self.vid)
    def test_reject_exact_approval_idempotency_and_stale(self):
        p=self.prop();self.assertEqual(self.s.project(self.pid)['head'],self.vid)
        self.s.decide(p,'reject',True);self.assertEqual(self.s.project(self.pid)['head'],self.vid)
        with self.assertRaises(Conflict):self.s.decide(p,'approve',True)
        p=self.prop();stale=self.prop();v=self.s.decide(p,'approve',True)['version_id']
        self.assertEqual(self.s.decide(p,'approve',True)['version_id'],v)
        self.assertEqual(self.s.version(v)['model'],self.thick)
        with self.assertRaises(Conflict):self.s.decide(stale,'approve',True)
        self.assertEqual(self.s.version(v)['parent_id'],self.vid)
    def test_no_implicit_approval_and_stage_gate(self):
        with self.assertRaises(IntegrityError):self.s.decide(self.prop(),'approve',False)
        with self.assertRaises(IntegrityError):self.s.advance(self.pid,True)
        with self.assertRaises(IntegrityError):self.export()
        stage=self.interface();self.assertEqual(self.s.project(self.pid)['head'],self.vid)
        r=self.export(stage=stage);self.assertEqual(r['filename'],self.s.project(self.pid)['name']+'.stl')
        with self.assertRaises(IntegrityError):self.s.promote(self.pid,self.vid,'test',True)
        self.s.stage_feedback(self.pid,stage,'fail','Synthetic too tight here; no physical evidence',True)
        with self.assertRaises(IntegrityError):self.s.advance(self.pid,True)
    def test_production_gates_and_prior_version_preserved(self):
        self.advance()
        for name in ['fit','latch','strength','visual']:
            self.s.feedback(self.pid,self.vid,name,'pass','SYNTHETIC TEST ONLY',True)
        with self.assertRaises(IntegrityError):self.s.promote(self.pid,self.vid,'test',True)
        self.s.feedback(self.pid,self.vid,'actual_device_access','fail','SYNTHETIC TEST ONLY',True)
        with self.assertRaises(IntegrityError):self.s.promote(self.pid,self.vid,'test',True)
        self.s.feedback(self.pid,self.vid,'actual_device_access','pass','SYNTHETIC TEST ONLY',True)
        with self.assertRaises(IntegrityError):self.s.promote(self.pid,self.vid,'test',False)
        promotion=self.s.promote(self.pid,self.vid,'SYNTHETIC OWNER APPROVAL',True)
        self.export(purpose='production')
        new=self.s.decide(self.prop(),'approve',True)['version_id']
        self.assertFalse(self.s.project_state(self.pid)['release_ready'])
        self.assertEqual(self.s.project_state(self.pid)['stage'],'interface_fit')
        self.assertEqual(self.s.db.execute('SELECT version_id FROM p2_promotions WHERE id=?',(promotion,)).fetchone()[0],self.vid)
        with self.assertRaises(IntegrityError):self.export(purpose='production',version=new)
        self.s.rollback(self.pid,self.vid,True);self.assertEqual(self.s.project(self.pid)['head'],self.vid)
    def test_export_identity_collision_and_approval(self):
        stage=self.interface();ident=uid();r=self.export(stage=stage,request_id=ident)
        self.assertEqual(self.export(stage=stage,request_id=ident)['asset_hash'],r['hash'])
        with self.assertRaises(Conflict):self.export(stage=stage,request_id=ident,filename='another.stl')
        with self.assertRaises(IntegrityError):self.export(stage=stage,confirmed=False)
        for name in ['../bad.stl','bad.txt','bad:part.stl']:
            with self.assertRaises(IntegrityError):self.export(stage=stage,filename=name)
        self.advance()
        with self.assertRaises(Conflict):self.export() # coupon filename cannot silently become full model
    def test_immutable_records_and_certificates(self):
        p=self.prop()
        with self.assertRaises(sqlite3.IntegrityError):self.s.db.execute('DELETE FROM p2_proposals WHERE id=?',(p,))
        broken=copy.deepcopy(self.thick);broken['operations'][0]['amount_mm']=3
        with self.assertRaises(IntegrityError):self.s.proposal(self.pid,self.vid,'thicken',broken,'forged')
        self.assertTrue(self.s.verify())
    def test_milestones_notes_and_pin(self):
        self.s.decide(self.prop(),'approve',True)
        self.assertEqual(self.s.db.execute('SELECT COUNT(*) FROM milestones WHERE project_id=?',(self.pid,)).fetchone()[0],0)
        self.s.milestone(self.pid,'Owner named checkpoint');self.s.pin(self.vid)
        event=self.s.history(self.pid)[-1];self.s.annotate_log(event['id'],'Edited note')
        self.assertEqual(self.s.db.execute('SELECT COUNT(*) FROM milestones WHERE project_id=?',(self.pid,)).fetchone()[0],1)
    def test_backup_restore_all_dependencies_and_pending_proposal(self):
        p=self.prop();stage=self.interface();self.export(stage=stage)
        snapshot=Backups(self.s,self.test_root/'backups').create();inspect_snapshot(snapshot)
        dest=restore_to_new(snapshot,self.test_root/'restored',True);r=DesignStore(dest)
        try:
            self.assertTrue(r.verify());self.assertEqual(r.project(self.pid)['head'],self.vid);self.assertEqual(r.get_proposal(p)['model'],self.thick)
            for key in ['source_original','working_base','view_asset','report_asset']:self.assertTrue(r.asset(self.thick['operations'][0][key]))
            for table in ['p2_proposals','p2_decisions','p2_stages','p2_exports','geometry_certificates']:
                self.assertEqual(r.db.execute('SELECT COUNT(*) FROM '+table).fetchone()[0],self.s.db.execute('SELECT COUNT(*) FROM '+table).fetchone()[0])
            new=r.bootstrap('RESTORED TEMPLATE TEST',self.test_root/'intentionally-missing-folder')
            self.assertTrue(r.project(new)['head'])
        finally:r.close()

if __name__=='__main__':unittest.main(verbosity=2)
