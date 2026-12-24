"""Owner-only local setup. Secret is DPAPI encrypted and excluded from snapshots."""
import sys, os, json, secrets
from pathlib import Path
from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'outputs/phase1'))
from design_system.connection import protected
PRIVATE=ROOT/'work/phase3-private'
KEY=PRIVATE/'openai-key.dpapi'
TOKEN=secrets.token_urlsafe(32)
PORT=8768

def get_key():
    if not KEY.exists():raise ValueError('Connect AI in the desktop setup screen first.')
    return protected(KEY.read_bytes(),True).decode()

def save_key(key):
    if not isinstance(key,str) or not key.startswith('sk-') or not 30<len(key)<512 or any(c.isspace() for c in key):raise ValueError('Paste the complete secret API key from OpenAI.')
    PRIVATE.mkdir(parents=True,exist_ok=True)
    temp=KEY.with_suffix('.tmp');temp.write_bytes(protected(key.encode()));os.replace(temp,KEY)

PAGE='''<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Connect AI — Design Studio</title>
<style>body{font:18px system-ui;background:#eef3f7;color:#142b39;max-width:720px;margin:6vh auto;padding:24px}main{background:white;padding:32px;border-radius:18px}h1{margin-top:0}li{margin:14px 0}a{color:#006b82}input{box-sizing:border-box;width:100%;font:inherit;padding:14px;margin:12px 0}button{font:inherit;background:#006c75;color:white;border:0;padding:14px 22px;border-radius:8px}#status{white-space:pre-wrap}small{display:block;margin-top:18px}</style>
<main><h1>Connect AI</h1><p>One setup step on this PC. The app chooses models and manages its $20 monthly usage limit.</p>
<ol><li>Open <a href="https://platform.openai.com/settings/organization/billing/overview" target="_blank" rel="noopener">OpenAI API billing</a> and sign in. API billing is separate from ChatGPT. If needed, purchase the minimum $5 of credit and turn off automatic reload.</li>
<li>Open <a href="https://platform.openai.com/api-keys" target="_blank" rel="noopener">API keys</a>, choose <b>Create new secret key</b>, name it <b>3D Design System</b>, and copy the key.</li>
<li>Paste it below and choose <b>Save protected key</b>. Do not put it in chat.</li></ol>
<form id="form"><label for="key">Secret API key</label><input id="key" type="password" autocomplete="off" required spellcheck="false"><button>Save protected key</button></form>
<p id="status" role="status">__STATUS__</p><small>Encrypted for your Windows account. Excluded from design files and OneDrive backups. This screen does not buy credits or make paid AI requests.</small></main>
<script>document.getElementById('form').onsubmit=async e=>{e.preventDefault();const field=document.getElementById('key'),key=field.value;field.value='';try{const r=await fetch('/key',{method:'POST',headers:{'Content-Type':'application/json','X-Setup-Token':'__TOKEN__'},body:JSON.stringify({key})});const d=await r.json();document.getElementById('status').textContent=d.message||d.error;}catch{document.getElementById('status').textContent='Could not reach setup. Try again.'}};</script></html>'''

class Handler(BaseHTTPRequestHandler):
    def log_message(self,*args):pass
    def send(self,data,status=200,kind='application/json'):
        raw=data.encode() if isinstance(data,str) else json.dumps(data).encode();self.send_response(status)
        for k,v in {'Content-Type':kind,'Content-Length':str(len(raw)),'Cache-Control':'no-store','X-Frame-Options':'DENY','X-Content-Type-Options':'nosniff','Referrer-Policy':'no-referrer'}.items():self.send_header(k,v)
        self.end_headers();self.wfile.write(raw)
    def valid_host(self):return self.headers.get('Host') in (f'127.0.0.1:{PORT}',f'localhost:{PORT}')
    def do_GET(self):
        if not self.valid_host() or self.path!='/':self.send({'error':'Not found'},404);return
        self.send(PAGE.replace('__TOKEN__',TOKEN).replace('__STATUS__','Protected key saved. You can return to Design Studio.' if KEY.exists() else 'No key saved yet.'),kind='text/html; charset=utf-8')
    def do_POST(self):
        if not self.valid_host() or self.path!='/key' or self.headers.get('Origin') not in (f'http://127.0.0.1:{PORT}',f'http://localhost:{PORT}') or self.headers.get('X-Setup-Token')!=TOKEN:self.send({'error':'Local setup verification failed'},403);return
        try:
            n=int(self.headers.get('Content-Length','0'))
            if not 0<n<1024:raise ValueError('Invalid request size')
            save_key(json.loads(self.rfile.read(n))['key']);self.send({'message':'Protected key saved. Return to Design Studio; live verification will check the connection.'})
        except Exception:self.send({'error':'Key was not saved. Paste the complete secret API key and try again.'},400)

if __name__=='__main__':ThreadingHTTPServer(('127.0.0.1',PORT),Handler).serve_forever()
