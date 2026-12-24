"""Isolated fixtures: no owner approvals or physical passes are written to live data."""
import sys,json,unittest,sqlite3
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parent))
from families import FamilyStore,ROOT,uid,canonical,digest,now,IntegrityError,Conflict
import api,geometry
from design_system.backup import Backups,restore_to_new

class Families(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import cadquery as cq
        cls.root=ROOT/'work'/('phase4-tests-'+uid());cls.root.mkdir()
        cls.source=cls.root/'synthetic-two-hole-interface.step'
        shape=cq.Workplane('XY').box(40,60,5).faces('>Z').workplane().pushPoints([(-10,0),(10,0)]).hole(3).val();cq.exporters.export(shape,str(cls.source));cls.hash=digest(cls.source.read_bytes())
        cls.outputs={}
        for t in [0,1,2]:
            out=cls.root/('geometry-'+str(t));geometry.run({'mode':'template','source_path':str(cls.source),'source_hash':cls.hash,'backing_mm':t},out);cls.outputs[t]=out
        geometry.run({'mode':'template','source_path':str(cls.source),'source_hash':cls.hash,'backing_mm':2,'rib_mm':1},cls.root/'reinforced')
        cls.new_dimensions={'width_mm':40,'depth_mm':60,'clearance_mm':.25,'wall_mm':3,'interface_height_mm':6}
        geometry.run({'mode':'new','dimensions':cls.new_dimensions,'backing_mm':0},cls.root/'new-concept')
    def setUp(self):
        self.s=FamilyStore(self.root/('store-'+uid()));r=self.s.import_file(self.source);self.lid=r['id'];self.base=self.s.project(r['project_id'])['head'];m=self.s.ingest_family(self.outputs[0],{'mode':'template','source_hash':self.hash,'backing_mm':0},self.base);self.s.db.execute('INSERT INTO p4_previews VALUES(?,?,?)',(self.base,canonical(m),now()));self.pid=self.s.create_family('SYNTHETIC holder derivative',self.base,confirmed=True)
    def tearDown(self):self.s.close()
    def option(self,t=1,coupon=False):
        head=self.s.project(self.pid)['head'];recipe=self.s.recipe(self.pid,t);m=self.s.ingest_family(self.outputs[t],recipe,head)
        ident=self.s.proposal(self.pid,head,'fit_coupon' if coupon else 'family',m,'SYNTHETIC validated option')
        self.s.db.execute('INSERT INTO p4_options VALUES(?,?,?,?,?,?,?)',(ident,self.pid,canonical(recipe),self.s.context(self.pid),digest(canonical(recipe).encode()),'[]',now()));return ident
    def accept(self,option):return self.s.accept_option(option,'approve',True,True)
    def test_combined_reinforcement_is_real_and_protected(self):
        import cadquery as cq
        reinforced=cq.importers.importStep(str(self.root/'reinforced/model.step')).val();plain=cq.importers.importStep(str(self.outputs[2]/'model.step')).val()
        self.assertGreater(reinforced.Volume(),plain.Volume()+100)
        report=json.loads((self.root/'reinforced/report.json').read_text());self.assertEqual(report['rib_mm'],1);self.assertTrue(report['checks']['mesh']['passed']);self.assertLess(report['checks']['protected_void_intrusion_mm3'],.001)
        recipe={**self.s.recipe(self.pid,2),'rib_mm':1};model=self.s.ingest_family(self.root/'reinforced',recipe,self.s.project(self.pid)['head']);a=self.s.proposal(self.pid,self.s.project(self.pid)['head'],'family',model,'SYNTHETIC reinforced option');self.s.db.execute('INSERT INTO p4_options VALUES(?,?,?,?,?,?,?)',(a,self.pid,canonical(recipe),self.s.context(self.pid),digest(canonical(recipe).encode()),'[]',now()));b=self.option(1)
        j=self.s.combine(self.pid,a,b);r=json.loads(self.s.db.execute('SELECT request FROM p4_jobs WHERE id=?',(j,)).fetchone()[0]);self.assertEqual(r['recipe']['rib_mm'],1);self.assertEqual(r['recipe']['backing_mm'],1)
    def test_geometric_override_is_blocked(self):
        sid=self.standard();definition=json.loads(self.s.db.execute('SELECT definition FROM standards WHERE id=?',(sid,)).fetchone()[0]);definition['parameters']['hole_spacing_mm']=99
        with self.assertRaises(IntegrityError):self.s.bind_interface(self.pid,sid,True,definition,'SYNTHETIC invalid hole spacing')
    def test_reference_preserved_and_branch_linked(self):
        self.assertEqual(self.s.asset(self.hash),self.source.read_bytes());self.assertEqual(self.s.version(self.s.project(self.pid)['head'])['parent_id'],self.base)
        self.accept(self.option());self.assertEqual(self.s.project(self.s.version(self.base)['project_id'])['head'],self.base)
    def test_base_must_be_previewed_before_use(self):
        r=self.s.import_file(self.root/'new-concept/model.step')
        with self.assertRaises(IntegrityError):self.s.create_family('No preview',self.s.project(r['project_id'])['head'],confirmed=True)
    def test_creation_command_is_atomic_and_idempotent(self):
        d={'action':'p4_create','request_id':uid(),'name':'SYNTHETIC idempotent','base':self.base,'confirmed':True}
        first=api.dispatch(self.s,d);self.assertEqual(first,api.dispatch(self.s,d))
        with self.assertRaises(Conflict):api.dispatch(self.s,{**d,'name':'Other'})
        before=self.s.db.execute('SELECT count(*) FROM projects').fetchone()[0]
        with patch.object(self.s,'create_family',side_effect=ValueError('synthetic failure')):
            with self.assertRaises(ValueError):api.dispatch(self.s,{**d,'request_id':uid()})
        self.assertEqual(before,self.s.db.execute('SELECT count(*) FROM projects').fetchone()[0])
    def test_new_concept_requires_real_inputs_and_is_valid_editable_geometry(self):
        with self.assertRaises(IntegrityError):self.s.create_family('Missing inputs',dimensions={},confirmed=True)
        p=self.s.create_family('SYNTHETIC measured concept',dimensions=self.new_dimensions,confirmed=True);head=self.s.project(p)['head'];m=self.s.ingest_family(self.root/'new-concept',self.s.recipe(p,0),head);self.s.validate_model(p,m)
        self.assertTrue(json.loads((self.root/'new-concept/report.json').read_text())['checks']['mesh']['passed'])
        wrong=self.s.recipe(p,0);wrong['dimensions']['width_mm']=99
        with self.assertRaises(IntegrityError):self.s.ingest_family(self.root/'new-concept',wrong,head)
    def test_one_variant_per_command_duplicate_does_not_add(self):
        ident=uid();first=self.s.next_option(self.pid,ident=ident);self.assertEqual(first,self.s.next_option(self.pid,ident=ident));self.assertEqual(self.s.db.execute('SELECT count(*) FROM p4_jobs').fetchone()[0],1)
        self.s.next_option(self.pid);self.assertEqual(self.s.db.execute('SELECT count(*) FROM p4_jobs').fetchone()[0],2)
        with self.assertRaises(IntegrityError):self.s.next_option(self.pid,ident='../escape')
    def test_backing_hardware_review_and_legacy_bypass_blocked(self):
        o=self.option();head=self.s.project(self.pid)['head']
        with self.assertRaises(IntegrityError):self.s.accept_option(o,'approve',True)
        with self.assertRaises(IntegrityError):self.s.decide(o,'approve',True)
        self.assertEqual(self.s.project(self.pid)['head'],head);r=self.accept(o);self.assertEqual(r,self.s.accept_option(o,'approve',True,True))
    def test_rejected_suggestion_not_repeated_until_material_change(self):
        o=self.option();self.s.accept_option(o,'reject',True)
        with self.assertRaises(Conflict):self.s.next_option(self.pid,1)
        self.accept(self.option(2));job=self.s.next_option(self.pid,1);request=json.loads(self.s.db.execute('SELECT request FROM p4_jobs WHERE id=?',(job,)).fetchone()[0]);self.assertTrue(request['revisited'])
    def test_stale_preview_and_measurement_changes_block_approval(self):
        o=self.option();self.s.measure({'project':self.pid,'version':self.s.project(self.pid)['head'],'dimension':'fixture width','region':'fixture','value_mm':42,'confirmed':True})
        with self.assertRaises(Conflict):self.accept(o)
    def test_compatible_combination_retains_both_parents(self):
        a=self.option(1);b=self.option(2);j=self.s.combine(self.pid,a,b);r=json.loads(self.s.db.execute('SELECT request FROM p4_jobs WHERE id=?',(j,)).fetchone()[0]);self.assertEqual(r['parents'],[a,b]);self.assertEqual(r['recipe']['backing_mm'],2)
    def test_approved_option_cannot_be_discarded(self):
        a=self.option();self.accept(a)
        with self.assertRaises(Conflict):self.s.discard(a)
    def test_discarded_option_cannot_be_used_or_approved(self):
        a=self.option();b=self.option(2);self.s.discard(a)
        with self.assertRaises(Conflict):self.s.combine(self.pid,a,b)
        with self.assertRaises(Conflict):self.accept(a)
    def standard(self):
        self.accept(self.option());sid=self.s.standard_candidate('SYNTHETIC interface','mating',self.hash,{'bolt_length_mm':12},'SYNTHETIC test evidence');self.s.confirm_standard(sid,'SYNTHETIC owner confirmation',True);return sid
    def test_project_override_does_not_change_global_or_old_version(self):
        sid=self.standard();before=self.s.project(self.pid)['head'];original=self.s.db.execute('SELECT definition FROM standards WHERE id=?',(sid,)).fetchone()[0];self.s.bind_interface(self.pid,sid,True);override=json.loads(original);override['parameters']['project_bolt_length_mm']=16;self.s.bind_interface(self.pid,sid,True,override,'SYNTHETIC longer stocked fastener exception')
        self.assertEqual(original,self.s.db.execute('SELECT definition FROM standards WHERE id=?',(sid,)).fetchone()[0]);self.assertNotEqual(before,self.s.project(self.pid)['head']);self.s.version(before);self.s.verify()
    def test_locked_interface_survives_regeneration(self):
        sid=self.standard();self.s.bind_interface(self.pid,sid,True);self.accept(self.option(2));bindings=list(self.s.db.execute('SELECT * FROM version_bindings WHERE version_id=?',(self.s.project(self.pid)['head'],)));self.assertEqual(bindings[0]['standard_id'],sid);self.s.verify()
    def test_global_revision_never_auto_migrates_projects(self):
        sid=self.standard();self.s.bind_interface(self.pid,sid,True);before=self.s.project(self.pid)['head'];new=self.s.standard_candidate('SYNTHETIC interface','mating',self.hash,{'bolt_length_mm':16},'SYNTHETIC revision',sid);self.s.confirm_standard(new,'SYNTHETIC',True);self.assertEqual(before,self.s.project(self.pid)['head']);self.assertEqual(len(self.s.migration_impact(new)['affected_products']),1)
    def test_unproven_tolerance_cannot_be_retained(self):
        self.accept(self.option())
        with self.assertRaises(IntegrityError):self.s.tolerance(self.pid,.2,'SYNTHETIC not tested',True)
    def test_proven_tolerance_inherited_only_from_exact_tested_base(self):
        self.accept(self.option(0));coupon=self.option(0,True);self.accept(coupon);self.s.stage_feedback(self.pid,coupon,'pass','SYNTHETIC fixture outcome, not owner physical test',True);self.s.tolerance(self.pid,.25,'SYNTHETIC measured clearance',True)
        head=self.s.project(self.pid)['head'];model=self.s.version(head)['model'];self.s.db.execute('INSERT INTO p4_previews VALUES(?,?,?)',(head,canonical(model),now()));p=self.s.create_family('SYNTHETIC reused tolerance',head,confirmed=True);self.assertEqual(self.s.state(p)['inherited_tolerances'][0]['value_mm'],.25)
    def test_review_keeps_catalog_source_and_intent_is_optional(self):
        self.assertEqual(self.s.state(self.pid)['intent'],[]);self.s.add_intent(self.pid,'SYNTHETIC easy removal');self.s.analyze_library(self.lid);self.s.review(self.lid,'SYNTHETIC catalog review',True);self.assertEqual(self.s.asset(self.hash),self.source.read_bytes())
    def test_backup_restores_variants_rejections_and_standards(self):
        sid=self.standard();self.s.bind_interface(self.pid,sid,True);self.s.accept_option(self.option(2),'reject',True);self.s.add_intent(self.pid,'SYNTHETIC retained note');head=self.s.project(self.pid)['head'];snapshot=Backups(self.s,self.root/('backups-'+uid())).create();dest=self.root/('restored-'+uid());restore_to_new(snapshot,dest,True);r=FamilyStore(dest)
        try:r.verify();self.assertEqual(r.project(self.pid)['head'],head);self.assertEqual(len(r.state(self.pid)['options']),2);self.assertEqual(len(r.state(self.pid)['intent']),1)
        finally:r.close()

    def test_backing_does_not_close_two_through_holes(self):
        import cadquery as cq
        model=cq.importers.importStep(str(self.outputs[2]/'model.step')).val();b=model.BoundingBox()
        for x in [-10,10]:
            for z in [b.zmin+.1,(b.zmin+b.zmax)/2,b.zmax-.1]:self.assertFalse(model.isInside(cq.Vector(x,0,z)))
    def test_worker_result_cannot_claim_another_recipe(self):
        with self.assertRaises(IntegrityError):self.s.ingest_family(self.outputs[2],self.s.recipe(self.pid,1),self.s.project(self.pid)['head'])
    def test_changed_whole_interface_standard_is_blocked(self):
        self.accept(self.option());other=self.s.put((self.root/'new-concept/core.step').read_bytes());sid=self.s.standard_candidate('Other','mating',other,{},'SYNTHETIC');self.s.confirm_standard(sid,'SYNTHETIC',True)
        with self.assertRaises(IntegrityError):self.s.bind_interface(self.pid,sid,True)
    def test_cancelled_and_interrupted_jobs_are_not_replayed(self):
        import families
        j=self.s.next_option(self.pid);self.s.db.execute("UPDATE p4_jobs SET status='cancelled' WHERE id=?",(j,));root=self.s.root;self.s.close()
        try:
            with patch.object(families.subprocess,'run') as run:families.worker(root,j);run.assert_not_called()
        finally:self.s=FamilyStore(root)
        self.s.db.execute("UPDATE p4_jobs SET status='interrupted' WHERE id=?",(j,));self.s.close()
        try:
            with patch.object(families.subprocess,'run') as run:families.worker(root,j);run.assert_not_called()
        finally:self.s=FamilyStore(root)
    def test_oversized_concept_is_rejected_before_certification(self):
        with self.assertRaises(ValueError):geometry.run({'mode':'new','dimensions':{**self.new_dimensions,'width_mm':220,'wall_mm':10},'backing_mm':0},self.root/('oversize-'+uid()))
    def test_approved_interface_test_stl_possible_but_production_stays_blocked(self):
        import server
        self.accept(self.option(0));coupon=self.option(0,True);self.accept(coupon);head=self.s.project(self.pid)['head']
        with patch.object(server,'EXPORTS',self.root/('test-exports-'+uid())):
            r=server.export_stl(self.s,{'project':self.pid,'version':head,'stage':coupon,'purpose':'test','confirmed':True,'request_id':uid()});self.assertTrue(r['filename'].endswith('.stl'))
            with self.assertRaises(IntegrityError):server.export_stl(self.s,{'project':self.pid,'version':head,'purpose':'production','confirmed':True,'request_id':uid()})
        with self.assertRaises(IntegrityError):self.s.promote(self.pid,head,'SYNTHETIC no physical tests',True)

if __name__=='__main__':unittest.main(verbosity=2)
