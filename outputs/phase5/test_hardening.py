import sys,json,unittest,zipfile,time
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parent))
from release_store import ReleaseStore,FamilyStore,ROOT,uid,IntegrityError
from design_system.backup import Backups,inspect_snapshot
import maintenance,portable
class Hardening(unittest.TestCase):
    def setUp(self):
        self.root=ROOT/'work'/('phase5-hardening-'+uid());self.s=ReleaseStore(self.root/'store');self.pid=self.s.create_project('SYNTHETIC maintenance test')
    def tearDown(self):self.s.close()
    def task(self,kind,**kw):
        with patch.object(maintenance.threading,'Thread'):
            return maintenance.dispatch(self.s,{'action':'p5_maintenance_start','kind':kind,**kw})['job']
    def work(self,j):
        root=self.s.root;self.s.close()
        with patch.object(maintenance,'BACKUPS',self.root/'backups'),patch.object(maintenance.time,'sleep'):maintenance.worker(root,j)
        self.s=ReleaseStore(root);r=dict(self.s.db.execute('SELECT * FROM p5_jobs WHERE id=?',(j,)).fetchone());self.assertEqual(r['status'],'ready',r['error']);return json.loads(r['result'])
    def test_portable_roundtrip(self):
        j=self.task('portable');r=self.work(j);dest=self.root/'imported';portable.restore(r['package'],dest,True);other=ReleaseStore(dest)
        try:self.assertEqual(other.project(self.pid)['name'],'SYNTHETIC maintenance test');self.assertTrue(other.verify())
        finally:other.close()
        with self.assertRaises(IntegrityError):portable.restore(r['package'],dest,True)
    def test_portable_requires_confirmation(self):
        with self.assertRaises(IntegrityError):portable.restore('unused.zip',self.root/'imported',False)
    def test_portable_path_traversal(self):
        path=self.root/'bad.zip'
        with zipfile.ZipFile(path,'w') as z:z.writestr('../escape','bad')
        with self.assertRaises(IntegrityError):portable.restore(path,self.root/'imported',True)
        self.assertFalse((self.root/'imported').exists())
    def test_countdown_backup_only_and_cancel(self):
        j=self.task('backup');d=json.loads(self.s.db.execute('SELECT request FROM p5_jobs WHERE id=?',(j,)).fetchone()[0]);self.assertGreater(d['not_before'],time.time()+8);self.assertEqual(d['task'],'backup')
        maintenance.dispatch(self.s,{'action':'p5_maintenance_cancel','job':j});root=self.s.root;self.s.close()
        with patch.object(maintenance.time,'sleep'):maintenance.worker(root,j)
        self.s=ReleaseStore(root);self.assertEqual(self.s.db.execute('SELECT status FROM p5_jobs WHERE id=?',(j,)).fetchone()[0],'cancelled');self.assertEqual(self.s.db.execute('SELECT count(*) FROM backup_runs').fetchone()[0],0)
    def test_recovery_explicit_and_preserves_current(self):
        snap=Backups(self.s,self.root/'backups').create()
        with self.assertRaises(IntegrityError):self.task('recover',snapshot=snap.name,confirmed=False)
        j=self.task('recover',snapshot=snap.name,confirmed=True);r=self.work(j);self.assertTrue(r['live_data_unchanged']);self.assertTrue(Path(r['recovered_copy']).is_dir());self.assertTrue(self.s.verify())
    def test_disk_full_preserves_last_good(self):
        b=Backups(self.s,self.root/'backups');good=b.create()
        def fail(stage):raise OSError(28,'SYNTHETIC no space left')
        with self.assertRaises(OSError):b.create(fault=fail)
        inspect_snapshot(good);self.assertEqual(b.retention_candidates(),[]);self.assertTrue(self.s.verify())
    def test_incomplete_snapshot_reject(self):
        b=Backups(self.s,self.root/'backups');snap=b.create();(snap/'COMPLETE').write_text('bad')
        with self.assertRaises(IntegrityError):inspect_snapshot(snap)
    def test_sync_failure_is_visible_not_cloud_verified(self):
        j=self.task('backup')
        with patch.object(maintenance.desktop_sync,'stage',side_effect=OSError('SYNTHETIC OneDrive conflict')):r=self.work(j)
        self.assertFalse(r['cloud_verified']);self.assertIn('conflict',r['sync_error']);self.assertTrue(r['local_verified'])
    def test_migration_backup_failure_prevents_schema(self):
        root=self.root/'old';old=FamilyStore(root);old.create_project('old');old.close()
        with patch('design_system.backup.Backups.create',side_effect=OSError('SYNTHETIC disk full')):
            with self.assertRaises(OSError):ReleaseStore(root)
        import gc,sqlite3;gc.collect();con=sqlite3.connect(root/'record.sqlite');self.assertFalse(con.execute("SELECT 1 FROM sqlite_master WHERE name='p5_masters'").fetchone());con.close()
    def test_migration_backed_up(self):
        root=self.root/'old';old=FamilyStore(root);pid=old.create_project('old');old.close();new=ReleaseStore(root)
        try:self.assertEqual(new.project(pid)['name'],'old');self.assertEqual(new.db.execute('SELECT count(*) FROM backup_runs').fetchone()[0],1)
        finally:new.close()
if __name__=='__main__':unittest.main(verbosity=2)
