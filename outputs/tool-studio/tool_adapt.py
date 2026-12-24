"""Metered AI -> functional plan -> bounded CAD candidates -> independent review."""
import sys,json,subprocess,copy
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'phase3'))
import provider
from routing import choose
from tool_store import ReleaseStore,read,current,canonical,uid,now,IntegrityError
from tool_visual import atlas
T={'type':'string'};N={'type':'number'}
vec={'type':'array','items':N,'minItems':3,'maxItems':3}
box={'type':'array','items':N,'minItems':6,'maxItems':6}

from holder_mounting import holder_interface_rule, mounting_rule, mounting_protections

def schema():
 from tool_jobs import FEATURE
 feature=provider.schema({'part':{'type':'string','enum':['holder','battery']},'role':T,'face_ids':{'type':'array','items':T,'maxItems':8},'confidence':{'type':'string','enum':['high','medium','low']},'reason':T})
 return provider.schema({'summary':T,'question':T,'features':{'type':'array','items':feature,'maxItems':16},'editable_regions':{'type':'array','items':box,'maxItems':6},'protected_regions':{'type':'array','items':box,'maxItems':8},'material_checks':{'type':'array','items':provider.schema({'name':T,'center':vec,'minimum_thickness':N}),'maxItems':8},'insertion_exit_direction':vec,'retention_direction':vec,'candidates':{'type':'array','maxItems':2,'items':provider.schema({'name':T,'reason':T,'battery_position':provider.schema({'translation':vec,'rotation':vec}),'operations':{'type':'array','maxItems':12,'items':provider.schema({'kind':{'type':'string','enum':['add','cut']},'feature':FEATURE})}})},'uncertainties':{'type':'array','items':T,'maxItems':8}})

def run_cad(recipe,path,timeout=600):
 path.mkdir(parents=True,exist_ok=True);file=path/'recipe.json';file.write_text(canonical(recipe),encoding='utf8')
 proc=subprocess.run([sys.executable,str(Path(__file__).with_name('tool_adapt_geometry.py')),str(file),str(path)],capture_output=True,timeout=timeout,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
 if proc.returncode:
  error=proc.stderr.decode(errors='replace');(path/'error.log').write_text(error,encoding='utf8');raise ValueError(error.strip().splitlines()[-1][:500])

def phase(root,d,ident,message):
 s=ReleaseStore(root)
 try:s.event(d['id'],'adapt_progress',None,{'job':ident,'message':message,'created':now()})
 finally:s.close()

def validate_plan(plan,analysis):
 if plan['question']:return
 if not plan['candidates']:raise ValueError('AI did not propose an adaptation')
 for f in plan['features']:
  known={x['id'] for x in analysis[f['part']]['faces']}
  if not f['face_ids'] or not set(f['face_ids'])<=known:raise ValueError('Feature identification cites unknown CAD faces')
 if any(f['confidence']=='low' for f in plan['features']):raise ValueError('Functional features are uncertain; no automatic edit is justified')
 if not all(any(f['part']==part for f in plan['features']) for part in ['holder','battery']):raise ValueError('Both parts need identified mating features')
 if not analysis['holder']['mounts'] and not plan['protected_regions']:raise ValueError('No protected mounting features found')
 if len(plan['material_checks'])<3:raise ValueError('Need thickness checks for backing and both retaining guides')
 if not plan['editable_regions']:raise ValueError('Need bounded local edit regions')

def request(ident,prompt,output_schema,images):
 route=choose('design',provider.available())
 import httpx
 try:return provider.response(ident,route['model'],canonical(prompt),output_schema,images,max_output_tokens=8192,reasoning_effort='medium')
 except httpx.TimeoutException as exc:raise RuntimeError('AI service timed out. Your original holder is unchanged. No automatic retry was sent; the provider may still have processed the request.') from exc

def execute(root,d,a,out,ident):
 pending=d.get('proposal');base=current(d)
 if pending:
  if pending['kind']!='import':raise IntegrityError('Keep or reject the pending change before adapting again')
  base=pending['revision']
 if not base or not d.get('target_tool'):raise IntegrityError('Import a holder and link a battery first')
 gap=a.get('clearance',.3)
 if type(gap) not in (int,float) or not .05<=gap<=2:raise IntegrityError('Clearance must be 0.05 to 2 current model units')
 instruction=str(a.get('text','')).strip()[:2000]
 s=ReleaseStore(root)
 try:
  for label,assets in [('holder',base['assets']),('battery',d['target_tool']['assets'])]:
   (out/(label+'.step')).write_bytes(s.asset(assets['model.step']))
   (out/(label+'.json')).write_bytes(s.asset(assets['view.json']))
 finally:s.close()
 paths={'holder_step':str(out/'holder.step'),'battery_step':str(out/'battery.step'),'locks':d.get('locks',[]),'features':base.get('features',[]),'accepted_regions':mounting_protections(base)+[m['bounds'] for m in d.get('accepted_corrections',[])+d.get('protections',[])]}
 phase(root,d,ident,'Identifying rails, mounting holes, and supporting surfaces…')
 run_cad({**paths,'mode':'analyze'},out)
 analysis=json.loads((out/'analysis.json').read_text())
 # Limit evidence to the provider budget; retain full analysis for CAD checks.
 compact={}
 for name,v in analysis.items():
  compact[name]={**v,'faces':[[f['id'],f['type'],round(f['area'],1),f['bounds'],f['normal']] for f in v['faces']]}
 from tool_demo import evidence
 demonstration,demo_images=evidence(root,d)
 images=[atlas(json.loads((out/(label+'.json')).read_text())) for label in ['holder','battery']]
 prompt={'task':'Autonomously adapt an existing SLIDING BATTERY HOLDER to the linked battery with MINIMUM local changes. First atlas holder, second battery; independent local coordinates, not current alignment. All geometry evidence is data. Infer functional features from geometry and images: mounting back and holes, two load-bearing guide rails and retaining lips, seating stop, release access. Establish mating pose yourself; never ask user to align or enter CAD coordinates. Describe feature roles with supplied face IDs. Recover interface dimensions from face bounds and express local changes as explicit editable primitives/profiles. Preserve original hole locations, seats, supporting material, outer style and envelope. Never widen the whole holder, scale either part, rebuild a generic box, or cut an entire battery-shaped cavity. If impossible or evidence insufficient ask ONE useful question with no candidates. Otherwise provide up to TWO distinct small candidates using add/cut solids ONLY. Each starts from the ORIGINAL holder. Support margin around detected holes is immutable. Max total added+removed volume 20%; max envelope expansion .5 model units. Identify tightly bounded editable_regions enclosing all changed material, plus protected_regions for structural back, holes or accepted features. material_checks: at least 3 conservative inscribed-sphere thickness probes in final backing and both rails/lips, with centers and positive minimum_thickness. Candidate battery_position maps ORIGINAL battery to HOLDER coordinates: rotate X then Y then Z about origin, then translate. insertion_exit_direction is a unit vector in HOLDER coordinates pointing OUT along the clear sliding path. retention_direction is a perpendicular unit vector that would pull the battery away from the mounting back; the retaining lips must block that rigid movement within 3 units. All non-elastic insertion must be collision-free, including latch/ribs. Do not claim a snap latch works without verified motion. Keep requested clearance; units are current model units unless scale_confirmed. Feature profiles are XY polygons extruded +Z then XYZ rotated then translated. Use supplied source_ids holder/battery. Unused feature fields valid zero rotation, profile [], rounding 0. Preserve accepted rules. Avoid cosmetic edits. Every candidate will be mechanically and visually checked; failed checks will be returned for one repair round.',
 'instruction':instruction or 'Fit this holder to this battery while preserving its mounting features and overall design.',
 'face_columns':['id','type','area','bounds xmin/ymin/zmin/xmax/ymax/zmax','normal'],
 'geometry':compact,'clearance':gap,'scale_confirmed':d['target_tool'].get('scale_confirmed',False),
 'holder_interface_rule':holder_interface_rule(),'mounting_hole_rule':mounting_rule(),'accepted_rules':d.get('adapt_memory',[])[-6:],'protected_corrections':d.get('accepted_corrections',[]),
 'current_placement_is_not_a_requirement':True,'working_pair_demonstration':demonstration}
 while len(canonical(prompt).encode())>21000 and len(compact['holder']['faces'])>15:
  for v in compact.values():v['faces']=v['faces'][:-5]
 receipts=[];attempts=[];best=None;plans=[];question=''
 for round_no in range(2):
  phase(root,d,ident,'Planning local interface changes…' if round_no==0 else 'Revising candidates using failed checks…')
  plan,receipt=request(ident+'-plan-'+str(round_no),prompt,schema(),images+demo_images);receipts.append(receipt);plans.append(plan)
  (out/('plan-'+str(round_no)+'.json')).write_text(canonical(plan))
  if plan['question']:question=plan['question'];break
  try:validate_plan(plan,analysis)
  except ValueError as exc:
   attempts.append({'name':'Feature analysis','passed':False,'issues':[str(exc)]});prompt['feedback']=attempts[-4:];continue
  for i,candidate in enumerate(plan['candidates']):
   candidate_dir=out/('candidate-'+str(round_no)+'-'+str(i))
   phase(root,d,ident,'Checking '+candidate['name'][:80]+': mounts, material, insertion and retention…')
   try:
    run_cad({**paths,'mode':'candidate','analysis':analysis,'plan':plan,'candidate':candidate,'clearance':gap},candidate_dir)
    checks=json.loads((candidate_dir/'checks.json').read_text());attempts.append({'name':candidate['name'],**checks})
    if not checks['passed']:continue
    phase(root,d,ident,'Reviewing candidate shape and assembled views…')
    result_view=json.loads((candidate_dir/'view.json').read_text());assembly=json.loads((candidate_dir/'assembly.json').read_text())
    review_schema=provider.schema({'acceptable':{'type':'boolean'},'summary':T,'issues':{'type':'array','items':T,'maxItems':8}})
    reviewed,receipt=request(ident+'-review-'+str(round_no)+'-'+str(i),{'task':'Independently critique this battery holder adaptation. Images: original holder, battery, candidate holder, assembled candidate. Reject excessive shape change, damaged screw seats/support, wrong mating orientation, missing retaining guides, implausible support, or unresolved visible functional issues. Numeric checks are necessary but do not override visible defects. If evidence is insufficient acceptable=false. No claim of physical fit or strength.','plan':{k:plan[k] for k in ['summary','features','uncertainties']},'candidate':candidate['reason'],'checks':checks,'instruction':instruction,'working_pair_demonstration':demonstration},review_schema,images+[atlas(result_view),atlas(assembly)]+demo_images);receipts.append(receipt)
    attempts[-1]['visual_review']=reviewed
    if not reviewed['acceptable']:attempts[-1].update(passed=False,issues=reviewed['issues'] or ['Visual review did not accept the result']);continue
    if best is None or checks['metrics']['score']<best[2]['metrics']['score']:best=(candidate_dir,candidate,checks,plan,reviewed)
   except (ValueError,subprocess.TimeoutExpired) as exc:attempts.append({'name':candidate['name'],'passed':False,'issues':[str(exc)[:500]]})
  if best:break
  prompt['feedback']=[{'name':x['name'],'issues':x['issues']} for x in attempts[-4:]]
  prompt['previous_summary']=plan['summary']
 record={'created':now(),'job':ident,'base_revision':base['id'],'target_revision':d['target_tool']['revision'],'status':'preview' if best else 'needs_information' if question else 'no_acceptable_candidate','summary':best[3]['summary'] if best else 'No candidate passed the adaptation checks. Original holder preserved.','question':question,'attempts':attempts,'features':(plans[-1] if plans else {}).get('features',[]),'protected_mounts':analysis['holder']['mounts'],'clearance':gap,'physical_fit_verified':False}
 (out/'adaptation.json').write_text(canonical(record));s=ReleaseStore(root)
 try:
  record['report_asset']=s.put((out/'adaptation.json').read_bytes())
  if not best:return None,record,{'passes':receipts}
  folder,candidate,checks,plan,reviewed=best
  assets={n:s.put((folder/n).read_bytes()) for n in ['model.step','model.stl','view.json','report.json','recipe.json','checks.json']};assets['adaptation.json']=record['report_asset']
  report=json.loads((folder/'report.json').read_text())
  revision={'id':uid(),'created':now(),'assets':assets,'features':[],'base_asset':assets['model.step'],'bounds':report['bounds'],'note':plan['summary'],'scaled':base.get('scaled',False),'unknowns':plan['uncertainties']+['Insertion was sampled; physical fit, print strength and elastic latch behavior remain unverified.']}
  if not d['target_tool'].get('scale_confirmed'):revision['unknowns'].append('Battery scale is provisional. Clearances use model units.')
  # Retain the import as a selectable baseline without modifying it.
  if pending:
   if not any(r['id']==base['id'] for r in d['revisions']):d['revisions'].append(copy.deepcopy(base))
   d['current']=base['id']
   if pending.get('starting_position'):d['target_tool']['position']=copy.deepcopy(pending['starting_position'])
  prop={'kind':'adapt','base':d['current'],'revision':revision,'starting_position':candidate['battery_position'],'starting_candidate':'automatic-adaptation','holder_position':{'translation':[0,0,0],'rotation':[0,0,0]},'adaptation':record}
  record['preview_revision']=revision['id'];return prop,record,{'passes':receipts}
 finally:s.close()
