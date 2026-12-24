"""Real DPAPI storage, restart recovery, renewal, revocation and failed writes."""
import hashlib,json,subprocess,sys,tempfile,time,unittest
from pathlib import Path
from unittest.mock import patch
import transport

class RememberedPhonesTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.path=Path(self.temp.name)/'phones.dpapi'
        self.storage=patch.object(transport,'SESSION_FILE',self.path);self.storage.start()
        self.fingerprint=patch.object(transport,'certificate_fingerprint',return_value='test');self.fingerprint.start()
    def tearDown(self):
        self.storage.stop();self.fingerprint.stop();self.temp.cleanup()
    def connect(self):
        code=transport.pairing()['code'];token,entry=transport.pair(code)
        return token,entry,'design-device='+token
    def test_real_process_restart_preserves_access_and_csrf(self):
        token,entry,cookie=self.connect()
        script="""import sys,json
from pathlib import Path
import transport
d=json.load(sys.stdin);transport.SESSION_FILE=Path(d['path'])
s=transport.session(d['cookie'])
assert s and s['csrf']==d['csrf']
print('restart verified')
"""
        result=subprocess.run([sys.executable,'-c',script],cwd=Path(transport.__file__).parent,input=json.dumps({'path':str(self.path),'cookie':cookie,'csrf':entry['csrf']}),text=True,capture_output=True)
        self.assertEqual(result.returncode,0,result.stderr);self.assertEqual(result.stdout.strip(),'restart verified')
        self.assertNotIn(token.encode(),self.path.read_bytes());self.assertNotIn(entry['csrf'].encode(),self.path.read_bytes())
    def test_active_browser_renews_beyond_original_expiry(self):
        with patch.object(transport.time,'time',return_value=1000000):token,entry,cookie=self.connect()
        with patch.object(transport.time,'time',return_value=1000000+29*86400):
            renewed=transport.session(cookie);self.assertIsNotNone(renewed)
            self.assertGreater(renewed['expires'],entry['expires'])
        with patch.object(transport.time,'time',return_value=1000000+40*86400):self.assertIsNotNone(transport.session(cookie))
    def test_inactivity_expires_and_cannot_revive(self):
        token,entry,cookie=self.connect()
        with patch.object(transport.time,'time',return_value=entry['expires']+1):self.assertIsNone(transport.session(cookie))
    def test_revocation_survives_reload_and_rejects_unknown_cookie(self):
        token,entry,cookie=self.connect();transport.forget_phones()
        self.assertIsNone(transport.session(cookie));self.assertEqual(transport._load_sessions(),{})
        self.assertIsNone(transport.session('design-device='+'x'*43))
    def test_corrupt_storage_fails_closed(self):
        token,entry,cookie=self.connect();self.path.write_bytes(b'corrupt')
        self.assertIsNone(transport.session(cookie))
        with self.assertRaises(Exception):transport.pair(transport.pairing()['code'])
        transport.forget_phones();self.assertEqual(transport._load_sessions(),{})
    def test_interrupted_write_preserves_previous_pair_and_code(self):
        token,entry,cookie=self.connect();before=self.path.read_bytes();code=transport.pairing()['code']
        with patch.object(transport.os,'replace',side_effect=OSError('simulated disk failure')):
            with self.assertRaises(OSError):transport.pair(code)
        self.assertEqual(self.path.read_bytes(),before);self.assertIsNotNone(transport.session(cookie))
        transport.pair(code)
        with self.assertRaises(ValueError):transport.pair(code)
    def test_cookie_attributes_and_hash_only_identifiers(self):
        token,entry,cookie=self.connect();header=transport.cookie_header(token)
        for attr in ['HttpOnly','Secure','SameSite=Strict','Max-Age=2592000']:self.assertIn(attr,header)
        self.assertEqual(list(transport._load_sessions()),[hashlib.sha256(token.encode()).hexdigest()])

if __name__=='__main__':unittest.main(verbosity=2)
