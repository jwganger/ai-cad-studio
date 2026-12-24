import tempfile,unittest
from pathlib import Path
from design_system.store import Store,model_for,IntegrityError
from design_system.backup import Backups
from design_system.desktop_sync import stage,verify_download

class DesktopSync(unittest.TestCase):
    def test_unavailable_sync_folder_persists_visible_failure(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);s=Store(root/'live')
            try:
                s.put(b'data');b=Backups(s,root/'backups');snap=b.create()
                invalid=root/'not-a-directory';invalid.write_bytes(b'existing file')
                with self.assertRaises(OSError):stage(b,snap,invalid)
                self.assertEqual(b.status()[0]['status'],'sync_error');self.assertTrue(b.status()[0]['error']);self.assertTrue(snap.exists())
            finally:s.close()
    def test_archive_retention_keeps_newest_verified_copy(self):
        from datetime import datetime,timezone,timedelta
        from design_system.desktop_sync import prune
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);s=Store(root/'live')
            try:
                s.put(b'data');b=Backups(s,root/'backups');old=b.create();stage(b,old,root/'onedrive')
                past=(datetime.now(timezone.utc)-timedelta(days=40)).isoformat()
                s.db.execute("UPDATE backup_runs SET status='remote_verified',finished=? WHERE id=?",(past,old.name))
                latest=b.create();stage(b,latest,root/'onedrive')
                self.assertEqual(prune(b,root/'onedrive'),[])
                s.db.execute("UPDATE backup_runs SET status='remote_verified' WHERE id=?",(latest.name,))
                self.assertEqual(prune(b,root/'onedrive'),[old.name]);self.assertTrue(latest.exists())
                self.assertFalse((root/'onedrive'/(old.name+'.zip')).exists());self.assertTrue((root/'onedrive'/(latest.name+'.zip')).exists())
            finally:s.close()
    def test_archive_restores_exact_records_without_claiming_cloud(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);s=Store(root/'live')
            try:
                h=s.put(b'original');pid=s.create_project('Reference');s.checkpoint(pid,None,model_for(h))
                b=Backups(s,root/'backups');snap=b.create();r=stage(b,snap,root/'onedrive')
                self.assertFalse(r['cloud_verified']);self.assertEqual(b.status()[0]['status'],'sync_pending')
                restored=verify_download(r['archive'],r,root/'extract',root/'restore')
                check=Store(restored)
                try:self.assertEqual(check.asset(h),b'original');self.assertEqual(check.project(pid)['head'],s.project(pid)['head'])
                finally:check.close()
                self.assertEqual(stage(b,snap,root/'onedrive')['sha256'],r['sha256'])
                Path(r['archive']).write_bytes(b'corrupt')
                with self.assertRaises(IntegrityError):stage(b,snap,root/'onedrive')
                self.assertEqual(b.status()[0]['status'],'sync_error')
                with self.assertRaises(IntegrityError):verify_download(r['archive'],r,root/'extract2',root/'restore2')
            finally:s.close()
