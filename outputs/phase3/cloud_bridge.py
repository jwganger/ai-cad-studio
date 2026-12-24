"""Outbound hosted-dashboard bridge. No incoming Internet connection to the PC."""
import base64,json,re,secrets,sqlite3,time,sys,gzip
from pathlib import Path
import httpx
from credentials import protected,ROOT
CONFIG=ROOT/'work/cloud-private/bridge.dpapi'
LOCAL='http://127.0.0.1:8767'
READ={'/api/tools','/api/tool','/api/tool_source','/api/tool_view','/api/tool_export','/api/tool_fit_test','/api/home','/api/device_evidence','/api/device_reference_image','/api/video_design','/api/video_view','/api/video_frame','/api/release','/api/release_view','/api/release_job','/api/families','/api/family_job','/api/family_view','/api/family_impact','/api/projects','/api/phase3','/api/upload','/api/state','/api/proposal','/api/job','/api/library','/api/evidence','/api/recording','/api/reference'}

def config():return json.loads(protected(CONFIG.read_bytes(),True))
def bridge_authorized(token):
    try:return secrets.compare_digest(token,config()['BRIDGE_TOKEN'])
    except Exception:return False

def validate(job):
    from urllib.parse import urlsplit
    path=job.get('path','');url=urlsplit(path)
    if url.scheme or url.netloc or url.fragment or not path.startswith('/') or len(path)>2048:raise ValueError('Unsupported path')
    method=job.get('method');body=base64.b64decode(job.get('body',''),validate=True)
    if len(body)>1048576:raise ValueError('Chunk too large')
    if method=='GET':
        if url.path not in READ and not re.fullmatch(r'/download/[a-f0-9]{32}',url.path):raise ValueError('Unsupported read')
    elif method=='POST':
        if url.path not in ['/api/chunk','/api/action']:raise ValueError('Unsupported write')
        if url.path=='/api/action':
            d=json.loads(body)
            if d.get('action') in ['pairing','enable_phone','forget_phones']:raise ValueError('Desktop-only setup')
    else:raise ValueError('Unsupported method')
    return body

def execute(client,job,token):
    body=validate(job)
    page=client.get(LOCAL+'/phone',headers={'X-Design-Bridge':token})
    page.raise_for_status();match=re.search(r'name="design-session" content="([^"]+)"',page.text)
    if not match:raise ValueError('Home service authorization failed')
    headers={'Origin':LOCAL,'X-Design-Bridge':token,'X-Design-Session':match.group(1),'Content-Type':'application/octet-stream'}
    if job.get('headers',{}).get('Range'):headers['Range']=job['headers']['Range']
    r=client.request(job['method'],LOCAL+job['path'],headers=headers,content=body)
    content=r.content;result_headers={k:v for k,v in r.headers.items() if k in ['content-type','content-range','accept-ranges','content-disposition']}
    if len(content)>500000 and 'application/json' in r.headers.get('content-type',''):
        content=gzip.compress(content);result_headers['content-encoding']='gzip'
    if len(content)>2750000:raise ValueError('Response too large; use a bounded media range')
    return {'status':r.status_code,'headers':result_headers,'body':base64.b64encode(content).decode()}

def failure(message):return {'status':503,'headers':{'content-type':'application/json'},'body':base64.b64encode(json.dumps({'error':message}).encode()).decode()}

def main():
    conf=config();endpoint=conf['NEXTAUTH_URL']+'/api/bridge'
    db=sqlite3.connect(CONFIG.parent/'bridge-jobs.sqlite');db.execute('PRAGMA journal_mode=WAL');db.execute('CREATE TABLE IF NOT EXISTS seen(id TEXT PRIMARY KEY,status TEXT NOT NULL)');db.commit()
    status_file=CONFIG.parent/'bridge-status.json';pending=None;active_until=0
    with httpx.Client(timeout=30,trust_env=False,follow_redirects=False) as cloud,httpx.Client(timeout=20,trust_env=False,follow_redirects=False) as local:
        while True:
            try:
                # Report offline if the home service is unavailable; do not claim commands.
                local.get(LOCAL+'/phone').raise_for_status()
                r=cloud.post(endpoint,headers={'Authorization':'Bearer '+conf['BRIDGE_TOKEN']},json={'result':pending} if pending else {})
                r.raise_for_status();data=r.json();pending=None
                status_file.write_text(json.dumps({'connected':True,'checked':time.time()}))
                job=data.get('job')
                if job:
                    active_until=time.time()+60
                    if db.execute('SELECT 1 FROM seen WHERE id=?',(job['id'],)).fetchone():response=failure('This request was already handled or interrupted. Check saved work; it was not replayed.')
                    else:
                        db.execute("INSERT INTO seen VALUES(?,'started')",(job['id'],));db.commit()
                        try:response=execute(local,job,conf['BRIDGE_TOKEN'])
                        except Exception:response=failure('The request was interrupted. Check saved work before submitting a change again.')
                        db.execute("UPDATE seen SET status='finished' WHERE id=?",(job['id'],));db.commit()
                    pending={'id':job['id'],'response':response}
                else:time.sleep(.7 if time.time()<active_until else 10)
            except Exception:
                status_file.write_text(json.dumps({'connected':False,'checked':time.time(),'message':'Connection interrupted; commands are not automatically replayed.'}))
                time.sleep(10)

if __name__=='__main__':main()
