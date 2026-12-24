"""Desktop PKCE connection and Windows protected token cache, excluded from snapshots."""
import base64,ctypes,hashlib,json,os,secrets,time,webbrowser
from pathlib import Path
from http.server import HTTPServer,BaseHTTPRequestHandler
from urllib.parse import urlencode,urlparse,parse_qs
from urllib.request import Request,urlopen
from .store import IntegrityError

class Blob(ctypes.Structure):_fields_=[('cbData',ctypes.c_ulong),('pbData',ctypes.POINTER(ctypes.c_ubyte))]
def protected(data,decrypt=False):
    if os.name!='nt':raise IntegrityError('Protected token cache requires Windows DPAPI')
    buf=ctypes.create_string_buffer(data);src=Blob(len(data),ctypes.cast(buf,ctypes.POINTER(ctypes.c_ubyte)));dest=Blob()
    fn=ctypes.windll.crypt32.CryptUnprotectData if decrypt else ctypes.windll.crypt32.CryptProtectData
    if not fn(ctypes.byref(src),None,None,None,None,1,ctypes.byref(dest)):raise IntegrityError('Windows credential protection failed')
    try:return ctypes.string_at(dest.pbData,dest.cbData)
    finally:ctypes.windll.kernel32.LocalFree(dest.pbData)

class Connection:
    def __init__(self,config,cache):
        self.config=Path(config);self.cache=Path(cache)
    def settings(self):
        if not self.config.exists():raise IntegrityError('OneDrive setup requires an owner-controlled Microsoft app registration; no connection has been configured')
        c=json.loads(self.config.read_text());client=c.get('client_id','')
        import uuid
        try:uuid.UUID(client)
        except ValueError:raise IntegrityError('A real Microsoft application client ID is required')
        return {'client_id':client}
    def exchange(self,params):
        body=urlencode({'client_id':self.settings()['client_id'],**params}).encode()
        with urlopen(Request('https://login.microsoftonline.com/consumers/oauth2/v2.0/token',body,{'Content-Type':'application/x-www-form-urlencoded'}),timeout=45) as response:r=json.load(response)
        r['expires_at']=time.time()+r['expires_in'];self.cache.parent.mkdir(parents=True,exist_ok=True)
        tmp=self.cache.with_suffix('.tmp');tmp.write_bytes(protected(json.dumps(r).encode()));os.replace(tmp,self.cache)
        return r
    def token(self):
        if not self.cache.exists():raise IntegrityError('OneDrive is not connected. Choose Connect OneDrive.')
        r=json.loads(protected(self.cache.read_bytes(),True))
        if r['expires_at']<time.time()+120:
            if 'refresh_token' not in r:raise IntegrityError('OneDrive sign-in expired; reconnect')
            r=self.exchange({'grant_type':'refresh_token','refresh_token':r['refresh_token'],'scope':'Files.ReadWrite.AppFolder offline_access'})
        return r['access_token']
    def connect(self):
        client=self.settings()['client_id'];state=secrets.token_urlsafe(32);verifier=secrets.token_urlsafe(64);result={}
        class Callback(BaseHTTPRequestHandler):
            def do_GET(self):
                q=parse_qs(urlparse(self.path).query)
                if q.get('state')!=[state]:self.send_error(400);return
                result.update(q);self.send_response(200);self.end_headers();self.wfile.write(b'Connection response received. Return to 3D Design System.')
            def log_message(self,*args):pass # never log authorization codes
        server=HTTPServer(('127.0.0.1',0),Callback);server.timeout=1
        redirect='http://localhost:'+str(server.server_port)
        challenge=base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).decode().rstrip('=')
        url='https://login.microsoftonline.com/consumers/oauth2/v2.0/authorize?'+urlencode({'client_id':client,'response_type':'code','redirect_uri':redirect,'scope':'Files.ReadWrite.AppFolder offline_access','state':state,'code_challenge':challenge,'code_challenge_method':'S256'})
        try:
            webbrowser.open(url);deadline=time.monotonic()+180
            while not result and time.monotonic()<deadline:server.handle_request()
        finally:server.server_close()
        if 'code' not in result:raise IntegrityError('OneDrive sign-in was cancelled, denied or timed out')
        self.exchange({'grant_type':'authorization_code','code':result['code'][0],'redirect_uri':redirect,'code_verifier':verifier})
