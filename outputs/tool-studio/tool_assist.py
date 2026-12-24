"""Studio edit planning and bounded build/check/correct orchestration."""
import json,sys,subprocess
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"phase3"))
import provider
from tool_store import ReleaseStore,canonical,uid,now,IntegrityError,current
from routing import choose
from tool_visual import atlas,pair,VIEWS
N={'type':'number'};T={'type':'string'}
vec={'type':'array','items':N,'minItems':3,'maxItems':3}
bounds={'type':'array','items':N,'minItems':6,'maxItems':6}
def schemas():
 from tool_jobs import FEATURE
 op=provider.schema({'kind':{'type':'string','enum':['add','cut','transform_region','round']},'feature':FEATURE,'bounds':bounds,'translation':vec,'scale':vec,'rotation':vec,'edges':{'type':'array','items':T,'maxItems':24},'radius':N})
 plan=provider.schema({'description':T,'question':T,'target_bounds':bounds,'operations':{'type':'array','items':op,'maxItems':12},'source_ids':{'type':'array','items':T},'uncertainties':{'type':'array','items':T}})
 review=provider.schema({'summary':T,'status':{'type':'string','enum':['no_visible_issue','needs_changes','insufficient_evidence']},'issues':{'type':'array','items':T,'maxItems':12},'matches':{'type':'array','items':provider.schema({'source_id':T,'view':{'type':'string','enum':list(VIEWS)},'confidence':{'type':'string','enum':['low','medium','high']},'note':T}),'maxItems':5}})
 return plan,review

def request(ident,prompt,schema,images):
 model=choose('design',provider.available())['model']
 return provider.response(ident,model,canonical(prompt),schema,images[:6],max_output_tokens=4096,reasoning_effort='medium')

def facts(d,view):
 faces=view['faces'];by_area=sorted(faces,key=lambda f:f.get('descriptor',{}).get('area',0),reverse=True)
 by_height=sorted((f for f in faces if f.get('descriptor',{}).get('area',0)>2),key=lambda f:f.get('descriptor',{}).get('center',[0,0,0])[2],reverse=True)
 selected={f['id']:f for f in by_area[:55]+by_height[:110]}
 boxes=[[f['id'][:8],f['descriptor'].get('kind'),[round(v,2) for v in f['descriptor']['bounds']]] for f in selected.values() if 'bounds' in f.get('descriptor',{})]
 return {'accessory_target':{k:v for k,v in d.get('target_tool',{}).items() if k!='assets'},'identity':d['identity'],'orientation':d['orientation'],'bounds':view['bounds'],'face_box_columns':['reference label (not edge ID)','surface type','xmin,ymin,zmin,xmax,ymax,zmax'],'face_boxes':boxes,'protected':[{'text':m['text'],'bounds':m['bounds']} for m in d.get('accepted_corrections',[])]}

def plan(d,view,images,sources,text,ident,selection=None,feedback=None):
 prompt={'task':'Plan a bounded editable CAD correction to the existing model. First image is a labeled model view atlas; remaining images are reference evidence in sources order. Interpret user instruction and identify the target without requiring manual selection. Use the face bounding boxes to locate small raised details, including sloped and curved surfaces. Do not ask the user for CAD coordinates. If the target or geometry is uncertain ask the user to click or describe the feature in one question and return no operations. Preserve all remembered corrections. Use model coordinates, X left/right, +Y front, +Z up. target_bounds must contain ALL changed material and be tightly limited to intended features. add/cut uses feature solid geometry (box,cylinder,cone,sphere,XY profile extrusion then rotation); transform_region extracts material inside a box, translates/resizes/rotates it about that box center, and fuses it back. For a recess move: restore old void using a supported fill shape, cut new void; do not transform empty space. Slopes can be polygon profile cuts or rotated features. Profiles are XY polygons extruded along +Z, then rotations X,Y,Z in that order about local origin, then translated. To extrude a YZ profile along +X use rotation [90,0,90], where polygon x becomes world Y and polygon y becomes world Z. Rotation [0,90,0] sends polygon x toward NEGATIVE Z; do not use it for an upward YZ ramp. round uses current CAD edge IDs supplied by selection. Never invent edge IDs. Unused fields: zero vectors/bounds, scale [1,1,1], edges [], radius 0, valid dummy feature. Cite actual source IDs. Never guess hidden fit details. Never execute code.','model':facts(d,view),'sources':sources[:5],'instruction':text,'selection':selection,'review_feedback':feedback,'previous_question':{k:d.get('edit_plan',{}).get('plan',{}).get(k) for k in ['description','question']}}
 evidence=[atlas(view)]+images[:5]
 result,receipt=request(ident,prompt,schemas()[0],evidence)
 try:validate_plan(result,sources,view['bounds'])
 except ValueError as error:
  prompt['invalid_plan']=result;prompt['validation_error']=str(error)
  result,second=request(ident+'-repair-plan',prompt,schemas()[0],evidence)
  receipt={'attempts':[receipt,second]};validate_plan(result,sources,view['bounds'])
 return result,receipt

def validate_plan(p,sources,b):
 import math
 if p['question']:return
 if not p['operations']:raise ValueError('No supported edit was identified')
 if not p['source_ids'] or not set(p['source_ids'])<={s['id'] for s in sources}:raise ValueError('Edit does not cite supplied references')
 box=p['target_bounds']
 if any(not math.isfinite(x) for x in box) or any(box[i+3]<=box[i] for i in range(3)):raise ValueError('Invalid correction target')
 margin=max(b[i+3]-b[i] for i in range(3))*.5
 if any(box[i]<b[i]-margin or box[i+3]>b[i+3]+margin for i in range(3)):raise ValueError('Correction target exceeds supported tool envelope')
 from tool_geometry import component
 for op in p['operations']:
  if op['kind'] in ['add','cut']:
   part=component(op['feature']);bb=part.BoundingBox();actual=[bb.xmin,bb.ymin,bb.zmin,bb.xmax,bb.ymax,bb.zmax]
   if any(actual[i]<box[i]-.001 or actual[i+3]>box[i+3]+.001 for i in range(3)):
    raise ValueError('Operation '+op['feature']['name']+' has actual transformed bounds '+str(actual)+' outside target '+str(box)+'. Correct the profile rotation/origin; do not enlarge the target to include unrelated geometry.')


def review(d,view,images,sources,ident):
 if len(images)>5:
  results=[];receipts=[]
  for start in range(0,len(images),5):
   checked,receipt=review(d,view,images[start:start+5],sources[start:start+5],ident+'-batch-'+str(start//5));results.append(checked);receipts.append(receipt)
  status='needs_changes' if any(r['status']=='needs_changes' for r in results) else 'insufficient_evidence' if any(r['status']=='insufficient_evidence' for r in results) else 'no_visible_issue'
  return {'summary':' '.join(r['summary'] for r in results),'status':status,'issues':[i for r in results for i in r['issues']],'matches':[m for r in results for m in r['matches']],'created':now(),'physical_fit_verified':False,'reference_count':len(images)}, {'batches':receipts}
 result,receipt=request(ident,{'task':'Compare this CAD model (first image, labeled orthographic/angled atlas) with reference photos/drawings in sources order. Choose the nearest model view for each source. Check silhouette, proportions, recesses, ribs, slopes and placement. Model views intentionally use neutral shading: ignore missing colors, labels or textures and judge solid geometry only. Account for perspective; uncertain views must not be called a match. Report concrete visible discrepancies; never infer dimensional accuracy or physical fit. no_visible_issue requires no supported visible discrepancy, not merely valid CAD. Hidden/unseen details remain uncertain.','model':facts(d,view),'sources':sources[:5]},schemas()[1],[atlas(view)]+images[:5])
 ids={s['id'] for s in sources}
 if any(m['source_id'] not in ids for m in result['matches']):raise ValueError('Review cites unknown source')
 result['created']=now();result['physical_fit_verified']=False;return result,receipt

def execute(root,d,plan_data,images,sources,out,ident):
 from tool_memory import check
 base=current(d);plan_record=d['edit_plan']
 if plan_record['base']!=d['current'] or plan_data['question']:raise ValueError('Review a current, unambiguous edit plan first')
 receipts=[];history=[];best=None;original_bounds=plan_data['target_bounds'];pending=plan_data
 for attempt in range(2):
  step=out/('pass-'+str(attempt));step.mkdir(exist_ok=True)
  s=ReleaseStore(root)
  try:(step/'base.step').write_bytes(s.asset(base['assets']['model.step']))
  finally:s.close()
  recipe={'base_step':str(step/'base.step'),'operations':pending['operations'],'target_bounds':original_bounds,'protected_faces':[k[5:] for k in d['locks'] if k.startswith('face:')]}
  if any(not k.startswith('face:') for k in d['locks']):raise ValueError('Edit would rebase procedural features. Unprotect only the features you intend to revise first.')
  (step/'recipe.json').write_text(canonical(recipe),encoding='utf-8')
  proc=subprocess.run([sys.executable,str(Path(__file__).with_name('tool_edit.py')),str(step/'recipe.json'),str(step)],capture_output=True,timeout=600,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
  if proc.returncode:raise ValueError(proc.stderr.decode(errors='replace').strip().splitlines()[-1][:400])
  s=ReleaseStore(root)
  try:
   assets={n:s.put((step/n).read_bytes()) for n in ['model.step','model.stl','view.json','report.json','recipe.json']}
   report=json.loads((step/'report.json').read_text());revision={'id':uid(),'created':now(),'assets':assets,'base_asset':assets['model.step'],'features':[],'bounds':report['bounds'],'unknowns':base.get('unknowns',[])+pending['uncertainties'],'note':plan_data['description'],'scaled':False}
   proposal={'kind':'correct','base':d['current'],'revision':revision};check(s,d,proposal)
  finally:s.close()
  view=json.loads((step/'view.json').read_text());checked,receipt=review(d,view,images,sources,ident+'-review-'+str(attempt));receipts.append(receipt);history.append(checked)
  best=(proposal,checked,view)
  if checked['status']!='needs_changes' or attempt==1:break
  pending,receipt=plan(d,view,images,sources,plan_data['description'],ident+'-refine',feedback=checked);receipts.append(receipt)
  if pending['question']:checked['issues'].append(pending['question']);break
  if any(pending['target_bounds'][i]<original_bounds[i] or pending['target_bounds'][i+3]>original_bounds[i+3] for i in range(3)):
   checked['issues'].append('Further changes would exceed the confirmed target. A new plan is required.');break
  base=revision
 proposal,checked,view=best;checked['passes']=history.copy();checked['passes']=[{k:v for k,v in h.items() if k!='passes'} for h in history];checked['revision']=proposal['revision']['id'];proposal['revision']['visual_review']=checked
 return proposal,checked,view,receipts

def save_pairs(root,review_data,view,images,sources):
 s=ReleaseStore(root)
 try:
  review_data['pairs']=[]
  for match in review_data['matches']:
   idx=next(i for i,x in enumerate(sources) if x['id']==match['source_id'])
   review_data['pairs'].append({**match,'asset':s.put(pair(view,images[idx],match['view']))})
 finally:s.close()
