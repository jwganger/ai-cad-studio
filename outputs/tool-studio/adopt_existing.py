"""Attach the existing Bauer lineage to its original project without changing geometry."""
import sys,json
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'outputs/phase3'))
from tool_store import *
from project_groups import group_jobs

def adopt(s,root_job):
    jobs=[dict(r) for r in s.db.execute("SELECT * FROM p5_jobs WHERE json_extract(request,'$.kind')='video_shape'")]
    attempts=group_jobs(jobs)[root_job];ready=[j for j in attempts if j['status']=='ready' and j['result']]
    pid=json.loads(ready[-1]['result'])['project']
    try:return read(s,pid)
    except IntegrityError:pass
    revisions=[]
    for j in reversed(ready):
        result=json.loads(j['result']);prop=s.get_proposal(result['proposal']);op=prop['model']['operations'][0];assets=op['assets'];v=json.loads(s.asset(assets['view.json']))
        revisions.append({'id':j['id'],'created':j['created'],'assets':assets,'features':[],'base_asset':assets['model.step'],'unknowns':result['recipe'].get('unknowns',[]),'bounds':v['bounds'],'note':result['recipe'].get('summary','Saved battery revision'),'scaled':False,'legacy_project':result['project']})
    result=json.loads(ready[0]['result']);sources=[];seen=set()
    for i,r in enumerate(result['recipe'].get('reference_images',[])):
        asset=r['image_asset']
        if asset in seen:continue
        seen.add(asset);sources.append({'id':uid(),'asset':asset,'name':'Saved battery reference '+str(i+1),'mime':'image/jpeg','view':['front-left','front','left','back-right','front','right'][i] if i<6 else 'detail','identity_confirmed':r.get('identity',{}).get('owner_confirmed',False),'quality':'previously reviewed','note':'Preserved source; check angle assignment','kind':'reference','page':r.get('source_url',''),'url':r.get('url','')})
    for cid in ['8d8eb7bd9ea849049c941ed7f9c8f032','8a095c3fe5fc4f81a5c49e107f54d949']:
        row=s.db.execute('SELECT c.*,u.mime,u.name FROM p3_captures c JOIN p3_uploads u ON u.id=c.id WHERE c.id=?',(cid,)).fetchone()
        if row:sources.append({'id':uid(),'asset':row['asset'],'name':row['name'],'mime':row['mime'],'view':'detail','identity_confirmed':True,'quality':'saved recording','kind':'reference','note':'Preserved recording; original project ownership retained','original_capture':cid})
    d={'id':pid,'serial':0,'identity':{'name':'Bauer 20V 2Ah battery','brand':'BAUER','model':'2501C-B','confirmed':True},'orientation':'Release button is the front (+Y). Terminals and rear groove are at the back.','sources':sources,'measurements':[],'revisions':revisions,'current':revisions[-1]['id'],'proposal':None,'locks':[],'corrections':[],'status':'draft','scale':None,'physical_verified':False,'work':None,'legacy_root':root_job}
    # Existing readings remain evidence, not a new shape/scale approval.
    capture=next((x for x in sources if x.get('original_capture')=='8a095c3fe5fc4f81a5c49e107f54d949'),None)
    if capture:d['measurements'].append({'id':uid(),'source':capture['id'],'value_mm':121.28,'feature':'Overall front-to-back length','axis':'y','model_span':None,'confirmed':True,'origin':'Previously confirmed by owner at video 24 seconds'})
    return save(s,d,None)

if __name__=='__main__':
    s=ReleaseStore(ROOT/'work/phase1-live')
    try:
        d=adopt(s,'46d2f9bc94a84183ae340d3f2c567afe');print(json.dumps({'project':d['id'],'sources':len(d['sources']),'revisions':len(d['revisions']),'current':d['current']}))
    finally:s.close()
