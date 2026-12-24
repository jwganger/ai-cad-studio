"""Synthetic software acceptance. Never writes owner evidence to the live store."""
import sys,json,unittest,sqlite3
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
import geometry as g
from release_store import ReleaseStore,ROOT,uid,canonical,now,IntegrityError,Conflict,worker
import release_api
from design_system.backup import Backups,restore_to_new
class Release(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.root=ROOT/'work'/('phase5-tests-'+uid());cls.root.mkdir();cls.models={}
        for name,w,d,h in [('container',180,120,40),('tool',30,20,25),('large',450,70,14)]:
            out=cls.root/name;g.run({'kind':'master','definition':{'shape':'box','width_mm':w,'depth_mm':d,'height_mm':h}},out);cls.models[name]=out
        cls.req={'kind':'insert','container_path':str(cls.models['container']/'model.step'),'container_hash':g.sha(cls.models['container']/'model.step'),'height_mm':20,'floor_mm':3,'wall_mm':3,'clearance_mm':.5,'tools':[{'master':'synthetic','path':str(cls.models['tool']/'model.step'),'hash':g.sha(cls.models['tool']/'model.step'),'x':12,'y':12,'rotation':0,'clearance_mm':.3,'access_mm':0}]}
        g.run(cls.req,cls.root/'insert');g.run({**cls.req,'stage':'footprint'},cls.root/'footprint')
        cls.split={'joint_type':'pins','diameter_mm':4,'clearance_mm':.2,'engagement_mm':10,'web_mm':2}
        for kind in ['pins','lap']:g.run({'kind':'split','source_path':str(cls.models['large']/'model.step'),'source_hash':g.sha(cls.models['large']/'model.step'),'split':{**cls.split,'joint_type':kind}},cls.root/kind)
    def setUp(self):
        self.s=ReleaseStore(self.root/('store-'+uid()));self.container=self.master('container');self.tool=self.master('tool');self.s.confirm_master(self.container,'SYNTHETIC test fixture only',True);self.s.confirm_master(self.tool,'SYNTHETIC test fixture only',True);self.pid=self.s.create_insert('SYNTHETIC insert',self.container,True)
    def tearDown(self):self.s.close()
    def run_worker(self,j):
        root=self.s.root;self.s.close();worker(root,j);self.s=ReleaseStore(root)
    def master(self,name):
        m=self.s.ingest_release(self.models[name]);ident=uid();self.s.db.execute('INSERT INTO p5_masters VALUES(?,?,?,?,?,?)',(ident,name,'container' if name=='container' else 'tool','{}',canonical(m),now()));return ident
    def option(self,folder='insert',coupon=False):
        head=self.s.project(self.pid)['head'];m=self.s.ingest_release(self.root/folder,head);p=self.s.proposal(self.pid,head,'fit_coupon' if coupon else 'release',m,'SYNTHETIC software fixture');self.s.db.execute('INSERT INTO p5_options VALUES(?,?,?)',(p,self.s.context(self.pid),'{}'));return p
    def approve(self):self.s.decide(self.option(),'approve',True);return self.s.project(self.pid)['head']
    def ready(self):
        vid=self.approve();p=self.option('footprint',True);self.s.decide(p,'approve',True);self.s.stage_feedback(self.pid,p,'pass','SYNTHETIC simulated result; never physical evidence',True);self.s.advance(self.pid,True);return vid,p
    def test_insert_containment_and_mesh(self):
        r=json.loads((self.root/'insert/report.json').read_text());self.assertEqual(r['checks']['outside_container_mm3'],0);self.assertEqual(r['checks']['cavity_collision_mm3'],[0]);self.assertTrue(r['parts'][0]['mesh']['passed'])
    def test_reposition_and_rotation(self):
        d=json.loads(canonical(self.req));d['tools'][0].update(x=60,y=30,rotation=90);s,c,_=g.insert(d);self.assertTrue(s.isValid());self.assertEqual(c['positions'][0]['x'],60)
    def test_auto_layout(self):
        d=json.loads(canonical(self.req));d['tools'][0].update(x=None,y=None);s,c,_=g.insert(d);self.assertEqual(len(c['positions']),1)
    def test_boundary_reject(self):
        d=json.loads(canonical(self.req));d['tools'][0]['x']=170
        with self.assertRaises(ValueError):g.insert(d)
    def test_overlap_reject(self):
        d=json.loads(canonical(self.req));d['tools']*=2
        with self.assertRaises(ValueError):g.insert(d)
    def test_recessed_tool_needs_access(self):
        d=json.loads(canonical(self.req));d['height_mm']=35
        with self.assertRaisesRegex(ValueError,'finger access'):g.insert(d)
        d['tools'][0]['access_mm']=10;s,c,_=g.insert(d);self.assertTrue(s.isValid())
    def test_floor_minimum(self):
        with self.assertRaises(ValueError):g.insert({**self.req,'floor_mm':1})
    def test_lid_reject(self):
        with self.assertRaises(ValueError):g.insert({**self.req,'floor_mm':18})
    def test_source_tamper(self):
        with self.assertRaisesRegex(ValueError,'changed'):g.load(self.models['tool']/'model.step','0'*64)
    def test_nonfinite_reject(self):
        with self.assertRaises(ValueError):g.master({'shape':'box','width_mm':float('nan'),'depth_mm':10,'height_mm':10})
    def test_both_split_types(self):
        for kind,count in [('pins',4),('lap',2)]:
            r=json.loads((self.root/kind/'report.json').read_text());self.assertEqual(len(r['parts']),count);self.assertEqual(r['checks']['splitting']['outside_joint_change_mm3'],0);self.assertTrue(all(x['mesh']['passed'] and x['fits_printer'] for x in r['parts']))
    def test_protected_split_reject(self):
        s=g.load(self.models['large']/'model.step',g.sha(self.models['large']/'model.step'))
        with self.assertRaisesRegex(ValueError,'protected'):g.split(s,self.split,[s])
    def test_too_thin_joint_reject(self):
        import cadquery as cq
        with self.assertRaises(ValueError):g.split(cq.Solid.makeBox(450,70,2),self.split,[])
    def test_unsplit_oversized_not_export_ready(self):
        r=json.loads((self.models['large']/'report.json').read_text());self.assertFalse(r['export_ready']);self.assertEqual(r['parts'],[])
    def test_unverified_master_reject(self):
        mid=self.master('container')
        with self.assertRaises(IntegrityError):self.s.create_insert('Unverified',mid,True)
    def test_master_immutable(self):
        with self.assertRaises(sqlite3.IntegrityError):self.s.db.execute('UPDATE p5_masters SET name=? WHERE id=?',('changed',self.container))
    def test_reused_master_exact_identity(self):
        second=self.s.create_insert('Second',self.container,True);self.assertEqual(self.s.db.execute('SELECT container_id FROM p5_projects WHERE project_id=?',(second,)).fetchone()[0],self.container);self.s.verify()
    def test_approval_confirmation(self):
        with self.assertRaises(IntegrityError):self.s.decide(self.option(),'approve',False)
    def test_stale_approval_reject(self):
        p=self.option();self.approve()
        with self.assertRaises(Conflict):self.s.decide(p,'approve',True)
    def test_versions_preserved(self):
        original=self.s.project(self.pid)['head'];self.approve();self.s.version(original);self.assertNotEqual(original,self.s.project(self.pid)['head']);self.s.verify()
    def test_minimum_stage_gate(self):
        self.approve()
        with self.assertRaises(IntegrityError):self.s.advance(self.pid,True)
    def test_test_export_names_and_idempotency(self):
        vid,stage=self.ready();d={'project':self.pid,'version':vid,'stage':stage,'purpose':'test','filenames':['coupon.stl'],'request_id':uid(),'confirmed':True};r=release_api.exported(self.s,d);self.assertEqual(r,release_api.exported(self.s,d));self.assertEqual(len(r['files']),1)
        with self.assertRaises(Conflict):release_api.exported(self.s,{**d,'filenames':['other.stl']})
    def test_production_without_physical_reject(self):
        vid,_=self.ready()
        with self.assertRaises(IntegrityError):release_api.exported(self.s,{'project':self.pid,'version':vid,'purpose':'production','filenames':['prod.stl'],'request_id':uid(),'confirmed':True})
    def test_filename_escape_reject(self):
        vid,stage=self.ready()
        with self.assertRaises(IntegrityError):release_api.exported(self.s,{'project':self.pid,'version':vid,'stage':stage,'filenames':['../bad.stl'],'request_id':uid(),'confirmed':True})
    def test_backup_restore_all_release_tables(self):
        self.approve();snap=Backups(self.s,self.root/('backup-'+uid())).create();dest=self.root/('restore-'+uid());restore_to_new(snap,dest,True);other=ReleaseStore(dest)
        try:self.assertTrue(other.verify());self.assertEqual(other.project(self.pid)['head'],self.s.project(self.pid)['head']);self.assertEqual(other.master(self.container),self.s.master(self.container))
        finally:other.close()
    def test_worker_master_and_path_injection(self):
        request={'kind':'master','name':'SYNTHETIC round','master_kind':'tool','definition':{'shape':'round','diameter_mm':20,'height_mm':30,'source_path':'C:/nonexistent'}};j=self.s.queue_release(request);self.run_worker(j);row=self.s.db.execute('SELECT * FROM p5_jobs WHERE id=?',(j,)).fetchone();self.assertEqual(row['status'],'ready',row['error'])
    def test_worker_failed_preserves_head(self):
        before=self.s.project(self.pid)['head'];request={'kind':'insert','stage':'full','height_mm':20,'floor_mm':3,'wall_mm':3,'clearance_mm':.5,'tools':[]};j=self.s.queue_release(request,self.pid);self.run_worker(j);self.assertEqual(self.s.db.execute('SELECT status FROM p5_jobs WHERE id=?',(j,)).fetchone()[0],'failed');self.assertEqual(before,self.s.project(self.pid)['head'])
    def test_queue_duplicate_and_conflict(self):
        d={'kind':'master','name':'A','master_kind':'tool','definition':{'shape':'box','width_mm':10,'depth_mm':10,'height_mm':10}};j=self.s.queue_release(d);self.assertEqual(j,self.s.queue_release(d,ident=j))
        with self.assertRaises(Conflict):self.s.queue_release({**d,'name':'B'},ident=j)
    def test_coupon_must_match_approved_clearance(self):
        self.approve();request={'kind':'insert','stage':'footprint','height_mm':20,'floor_mm':3,'wall_mm':3,'clearance_mm':1,'tools':[]}
        with self.assertRaisesRegex(IntegrityError,'match'):self.s.queue_release(request,self.pid)
    def test_split_review_coupon_and_all_stl_exports(self):
        self.s.decide(self.option('large'),'approve',True)
        j=self.s.queue_release({'kind':'split','split':self.split},self.pid);self.run_worker(j);row=self.s.db.execute('SELECT * FROM p5_jobs WHERE id=?',(j,)).fetchone();self.assertEqual(row['status'],'ready',row['error']);p=json.loads(row['result'])['option'];self.s.decide(p,'approve',True);head=self.s.project(self.pid)['head']
        j=self.s.queue_release({'kind':'split','stage':'footprint','split':self.split},self.pid);self.run_worker(j);row=self.s.db.execute('SELECT * FROM p5_jobs WHERE id=?',(j,)).fetchone();self.assertEqual(row['status'],'ready',row['error']);coupon=json.loads(row['result'])['option'];self.s.decide(coupon,'approve',True)
        r=release_api.exported(self.s,{'project':self.pid,'version':head,'stage':coupon,'filenames':['test left.stl','test right.stl','test pin A.stl','test pin B.stl'],'confirmed':True,'request_id':uid()});self.assertEqual(len(r['files']),4)
        self.s.stage_feedback(self.pid,coupon,'pass','SYNTHETIC fixture, not physical evidence',True);self.s.advance(self.pid,True)
        r=release_api.exported(self.s,{'project':self.pid,'version':head,'filenames':['left.stl','right.stl','pin A.stl','pin B.stl'],'confirmed':True,'request_id':uid()});self.assertEqual(len(r['files']),4);self.s.verify()
    def test_later_failure_blocks_previously_promoted_production(self):
        vid,_=self.ready()
        for name in ['fit','latch','strength','visual','actual_device_access']:self.s.feedback(self.pid,vid,name,'pass','SYNTHETIC fixture only',True)
        self.s.promote(self.pid,vid,'SYNTHETIC test promotion',True);self.s.feedback(self.pid,vid,'strength','fail','SYNTHETIC later failure',True)
        with self.assertRaises(IntegrityError):release_api.exported(self.s,{'project':self.pid,'version':vid,'purpose':'production','filenames':['blocked.stl'],'request_id':uid(),'confirmed':True})
    def test_cancelled_job_cannot_commit(self):
        d={'kind':'master','name':'cancelled','master_kind':'tool','definition':{'shape':'box','width_mm':10,'depth_mm':10,'height_mm':10}};j=self.s.queue_release(d);self.s.db.execute("UPDATE p5_jobs SET status='cancelled' WHERE id=?",(j,));self.run_worker(j);self.assertFalse(self.s.db.execute("SELECT 1 FROM p5_masters WHERE name='cancelled'").fetchone())
    def test_historical_restore_requires_current_interface_test(self):
        vid,_=self.ready();self.s.rollback(self.pid,vid,True);self.assertEqual(self.s.project_state(self.pid)['stage'],'interface_fit')
        with self.assertRaises(IntegrityError):release_api.exported(self.s,{'project':self.pid,'version':self.s.project(self.pid)['head'],'filenames':['full.stl'],'request_id':uid(),'confirmed':True})
if __name__=='__main__':unittest.main(verbosity=2)
