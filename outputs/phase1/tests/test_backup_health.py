import unittest
from datetime import datetime,timezone,timedelta
from design_system.backup_health import describe

class BackupHealth(unittest.TestCase):
    def test_pending_ages_without_claiming_failure_or_cloud_success(self):
        at=datetime.now(timezone.utc);row={'status':'sync_pending','started':at.isoformat(),'finished':at.isoformat(),'error':None}
        self.assertIn('pending',describe([row],at))
        message=describe([row],at+timedelta(minutes=16))
        self.assertIn('OVERDUE',message);self.assertIn('paused or stalled',message);self.assertIn('No cloud recovery',message)
        self.assertNotIn('passed cloud',message)
    def test_error_preserves_last_success_in_message(self):
        at=datetime.now(timezone.utc).isoformat()
        rows=[{'status':'sync_error','error':'disk full','started':at,'finished':at},{'status':'remote_verified','error':None,'started':at,'finished':at}]
        message=describe(rows);self.assertIn('disk full',message);self.assertIn('retained',message);self.assertIn('Last cloud recovery verified',message)
