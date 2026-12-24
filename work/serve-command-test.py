import os,sys,json,uuid
from pathlib import Path
root=Path.cwd();data=root/'work'/('qa-command-session-'+uuid.uuid4().hex)
os.environ['DESIGN_DATA']=str(data);os.environ['DESIGN_PORT']='8879';os.environ['DESIGN_DISABLE_DAILY']='1'
sys.path.insert(0,str(root/'outputs/phase3'))
import app
from tool_store import create
s=app.store();d=create(s,{'name':'Isolated command workflow test'});s.close()
(root/'work/command-session-test.json').write_text(json.dumps({'project':d['id'],'url':'http://127.0.0.1:8879/tool?project='+d['id']+'&editor=manual','data':str(data),'pid':os.getpid()}))
print('Isolated command test server ready',flush=True)
app.ThreadingHTTPServer(('127.0.0.1',8879),app.Handler).serve_forever()
