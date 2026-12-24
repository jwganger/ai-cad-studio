import os,sys,json
from pathlib import Path
root=Path.cwd();cfg=root/'work/command-session-test.json';info=json.loads(cfg.read_text())
os.environ['DESIGN_DATA']=info['data'];os.environ['DESIGN_PORT']='8879';os.environ['DESIGN_DISABLE_DAILY']='1'
sys.path.insert(0,str(root/'outputs/phase3'))
import app
info['pid']=os.getpid();cfg.write_text(json.dumps(info));print('Resumed isolated command server',flush=True)
app.ThreadingHTTPServer(('127.0.0.1',8879),app.Handler).serve_forever()
