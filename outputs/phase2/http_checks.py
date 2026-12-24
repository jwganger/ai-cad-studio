"""Isolated test server only; never owner approvals."""
import urllib.request,urllib.error,re,json,time
from constants import ROOT
url='http://127.0.0.1:8768'
html=urllib.request.urlopen(url).read().decode();token=re.search('name="design-session" content="([^"]+)"',html)[1]
def get(path):return json.load(urllib.request.urlopen(url+path))
def post(d,authorized=True):
    headers={'Content-Type':'application/json','Origin':url,'X-Design-Session':token if authorized else 'bad'}
    try:
        with urllib.request.urlopen(urllib.request.Request(url+'/api/action',data=json.dumps(d).encode(),headers=headers)) as r:return r.status,json.load(r)
    except urllib.error.HTTPError as e:return e.code,json.load(e)
assert post({'action':'create','name':'should not exist'},False)[0]==403
status,r=post({'action':'create','name':'SOFTWARE HTTP TEST'});assert status==200;pid=r['project']
post({'action':'adopt','project':pid,'confirmed':True});before=get('/api/state?id='+pid)['head']
status,r=post({'action':'coupon','project':pid,'version':before});assert status==200;jid=r['job']
assert post({'action':'cancel','job':jid})[0]==200
job=get('/api/job?id='+jid);assert job['status']=='cancelled'
assert get('/api/state?id='+pid)['head']==before
assert post({'action':'promote','project':pid,'version':before,'note':'SYNTHETIC','confirmed':True})[0]==400
result={'passed':True,'session_token_enforced':True,'cancelled_job':jid,'cancel_preserves_accepted_head':before,'missing_physical_results_blocked':True,'test_project':pid}
(ROOT/'outputs/phase2/http-evidence.json').write_text(json.dumps(result,indent=2));print(json.dumps(result))
