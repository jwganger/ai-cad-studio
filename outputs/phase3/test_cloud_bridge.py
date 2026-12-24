import base64,threading,unittest
from unittest.mock import patch
import httpx
import app,cloud_bridge

class BridgeBoundaryTests(unittest.TestCase):
    def job(self,path='/api/projects',method='GET',body=b''):
        return {'path':path,'method':method,'body':base64.b64encode(body).decode()}
    def test_only_supported_routes_and_methods(self):
        for path in ['https://evil.example/','//evil.example/api/projects','/phone','/api/auth/session','/../credentials','/download/not-an-id']:
            with self.assertRaises(ValueError):cloud_bridge.validate(self.job(path))
        with self.assertRaises(ValueError):cloud_bridge.validate(self.job(method='DELETE'))
        self.assertEqual(cloud_bridge.validate(self.job()),b'')
    def test_remote_cannot_manage_local_access(self):
        for action in ['pairing','enable_phone','forget_phones']:
            with self.assertRaises(ValueError):cloud_bridge.validate(self.job('/api/action','POST',('{"action":"'+action+'"}').encode()))
    def test_chunk_bound_and_strict_base64(self):
        with self.assertRaises(ValueError):cloud_bridge.validate(self.job('/api/chunk','POST',b'a'*1048577))
        bad=self.job();bad['body']='!invalid!'
        with self.assertRaises(ValueError):cloud_bridge.validate(bad)
    def test_bridge_identity_is_not_desktop_identity(self):
        handler=object.__new__(app.Handler)
        handler.server=type('Server',(),{'server_address':('127.0.0.1',8767)})()
        handler.headers={'X-Design-Bridge':'test'}
        self.assertFalse(handler.local())
        with patch.object(cloud_bridge,'bridge_authorized',return_value=False):self.assertIsNone(handler.auth())
        with patch.object(cloud_bridge,'bridge_authorized',return_value=True):self.assertEqual(handler.auth()['csrf'],app.TOKEN)
        handler.server.server_address=('<LAN-IP>',8769)
        with patch.object(cloud_bridge,'bridge_authorized',return_value=True):self.assertIsNone(handler.auth())

class RangeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.payload=bytes(range(256))*10000
        class Media(app.Handler):
            def do_GET(self):self.send(RangeTests.payload,'video/mp4')
        cls.server=app.ThreadingHTTPServer(('127.0.0.1',0),Media)
        cls.base='http://127.0.0.1:'+str(cls.server.server_port)
        threading.Thread(target=cls.server.serve_forever,daemon=True).start()
    @classmethod
    def tearDownClass(cls):cls.server.shutdown();cls.server.server_close()
    def test_safari_probe_suffix_and_unsatisfiable_ranges(self):
        with httpx.Client(trust_env=False) as c:
            r=c.get(self.base,headers={'Range':'bytes=0-1'});self.assertEqual(r.status_code,206);self.assertEqual(r.content,self.payload[:2])
            r=c.get(self.base,headers={'Range':'bytes=-15'});self.assertEqual(r.content,self.payload[-15:])
            for value in ['bytes=99999999-','bytes=3-2','bytes=abc','bytes=0-1,3-4']:
                self.assertEqual(c.get(self.base,headers={'Range':value}).status_code,416)
    def test_open_range_is_bounded_and_reassembles_exact_bytes(self):
        parts=[];offset=0
        with httpx.Client(trust_env=False) as c:
            while offset<len(self.payload):
                r=c.get(self.base,headers={'Range':f'bytes={offset}-'});self.assertEqual(r.status_code,206);self.assertLessEqual(len(r.content),1048576);parts.append(r.content);offset+=len(r.content)
        self.assertEqual(b''.join(parts),self.payload)

if __name__=='__main__':unittest.main(verbosity=2)
