"""Functional evidence -> versioned holder recipe -> compared CAD strategies -> preview."""
import json,copy,subprocess,sys,hashlib,math
from pathlib import Path
from tool_store import ReleaseStore,current,uid,now,canonical,IntegrityError
from tool_adapt import request,phase,run_cad,T,N,vec,box
from tool_visual import atlas
import provider

DIMENSIONS=['inner_width','rail_length','wall_thickness','rail_height','lip_depth','lip_thickness','stop_thickness','back_thickness','center_x','start_y','base_z']
ROLES=['mounting_back','left_guide','right_guide','seating_stop','battery_interface','release_access']

from holder_mounting import holder_interface_rule, mounting_rule, mounting_protections

def schema():
 feature=provider.schema({'role':{'type':'string','enum':ROLES},'part':{'type':'string','enum':['holder','battery']},'face_ids':{'type':'array','items':T,'maxItems':8},'confidence':{'type':'string','enum':['high','medium','low']},'explanation':T})
 return provider.schema({'summary':T,'question':T,'connection_type':{'type':'string','enum':['parallel_sliding_rails','unsupported_or_uncertain']},'operation_explanation':T,'release_explanation':T,'evidence_source_ids':{'type':'array','items':T,'maxItems':12},
  'features':{'type':'array','items':feature,'maxItems':12},'uncertainties':{'type':'array','items':T,'maxItems':8},
  'parameters':provider.schema({k:N for k in DIMENSIONS}),
  'parameter_reasons':provider.schema({k:T for k in DIMENSIONS}),
  'frame':provider.schema({'translation':vec,'rotation':vec}),
  'battery_position':provider.schema({'translation':vec,'rotation':vec}),
  'edit_regions':{'type':'array','items':box,'minItems':1,'maxItems':4}})

def fingerprint(d,base):
 from tool_demo import latest
 demo=latest(d)
 data={'holder':base['assets']['model.step'],'battery':d['target_tool']['assets']['model.step'],
       'demo':demo.get('asset') if demo else None,'scale':d['target_tool'].get('scale_confirmed',False),
       'protections':d.get('protections',[]),'corrections':d.get('accepted_corrections',[]),'locks':d.get('locks',[])}
 return hashlib.sha256(canonical(data).encode()).hexdigest()

def validate_spec(spec,analysis):
 if spec.get('question'):return
 if spec.get('connection_type')!='parallel_sliding_rails':raise ValueError('This connection needs a different design family; the parallel-rail template cannot represent it.')
 if not set(ROLES)<=set(f['role'] for f in spec['features']):raise ValueError('Identify backing, both guides, stop, battery contact and release access')
 for f in spec['features']:
  faces={x['id']:x for x in analysis[f['part']]['faces']}
  if not f['face_ids'] or not set(f['face_ids'])<=set(faces):raise ValueError('Functional feature references unknown faces')
  if f['confidence']!='high':raise ValueError('Uncertain '+f['role'].replace('_',' ')+': '+f['explanation'])
  b=[faces[i]['bounds'] for i in f['face_ids']]
  f['bounds']=[min(x[i] for x in b) for i in range(3)]+[max(x[i+3] for x in b) for i in range(3)]
 if not any(f['part']=='battery' and f['role']=='battery_interface' for f in spec['features']):raise ValueError('Battery contact surfaces are missing')
 if any(f['part']!='holder' for f in spec['features'] if f['role'] in ['mounting_back','left_guide','right_guide','seating_stop']):raise ValueError('Holder features must reference the holder')
 from tool_accessory import position
 position(spec['frame']);position(spec['battery_position'])
 def rotate(v):
  x,y,z=v
  for axis,degrees in enumerate(spec['frame']['rotation']):
   c=math.cos(math.radians(degrees));s=math.sin(math.radians(degrees))
   if axis==0:y,z=c*y-s*z,s*y+c*z
   elif axis==1:x,z=c*x+s*z,-s*x+c*z
   else:x,y=c*x-s*y,s*x+c*y
  return [x,y,z]
 roles={f['role']:f for f in spec['features']};faces={f['id']:f for f in analysis['holder']['faces']}
 for role,axis in [('mounting_back',[0,0,1]),('left_guide',[1,0,0]),('right_guide',[1,0,0]),('seating_stop',[0,1,0])]:
  direction=rotate(axis)
  if not any(faces[i]['type']=='PLANE' and abs(sum(x*y for x,y in zip(faces[i]['normal'],direction)))>.95 for i in roles[role]['face_ids']):raise ValueError('The '+role.replace('_',' ')+' faces do not agree with the proposed rail directions')
 left=roles['left_guide']['bounds'];right=roles['right_guide']['bounds'];axis=rotate([1,0,0])
 if sum(((left[i]+left[i+3])-(right[i]+right[i+3]))*axis[i] for i in range(3))>=0:raise ValueError('Left and right guides must identify distinct, correctly ordered surfaces')
 z_axis=rotate([0,0,1]);origin=spec['frame']['translation'];base_z=spec['parameters']['base_z']
 # The template must land on an existing inward-facing backing surface.
 if not any(f['type']=='PLANE' and sum(x*y for x,y in zip(f['normal'],z_axis))>.95 and abs(sum((f['center'][i]-origin[i])*z_axis[i] for i in range(3))-base_z)<.05 for f in analysis['holder']['faces']):raise ValueError('The rail base does not coincide with the existing mounting back')
 if not spec['operation_explanation'].strip() or not spec['release_explanation'].strip():raise ValueError('Explain insertion and release before building')
 # Numeric bounds are checked without importing the native CAD stack in the server.
 for k in DIMENSIONS:
  v=spec['parameters'][k]
  if type(v) not in (int,float) or not math.isfinite(v):raise ValueError('Invalid dimension '+k)

def cad(recipe,out):
 out.mkdir(parents=True,exist_ok=True);(out/'recipe.json').write_text(canonical(recipe))
 p=subprocess.run([sys.executable,str(Path(__file__).with_name('tool_design_geometry.py')),str(out/'recipe.json'),str(out)],capture_output=True,timeout=600,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
 if p.returncode:
  error=p.stderr.decode(errors='replace');(out/'error.log').write_text(error)
  raise ValueError(error.strip().splitlines()[-1][:500] if error.strip() else 'CAD worker stopped')

def execute(root,d,a,out,ident):
 out.mkdir(parents=True,exist_ok=True)
 base=(d.get('proposal') or {}).get('revision') if (d.get('proposal') or {}).get('kind')=='import' else current(d)
 if a.get('reuse'):
  base=next((r for r in d.get('revisions',[]) if r['id']==(d.get('holder_design') or {}).get('base_revision')),base)
 if not base or not d.get('target_tool'):raise IntegrityError('Link a battery and import its starting holder first')
 if d.get('proposal') and d['proposal']['kind']!='import' and not (a.get('reuse') and d['proposal']['kind']=='holder_design'):raise IntegrityError('Keep or reject the pending preview first')
 gap=a.get('clearance',.3)
 if type(gap) not in (int,float) or not math.isfinite(gap) or not .05<=gap<=2:raise IntegrityError('Clearance must be 0.05–2 model units')
 from tool_demo import evidence
 demonstration,demo_images=evidence(root,d);s=ReleaseStore(root)
 try:
  for label,assets in [('holder',base['assets']),('battery',d['target_tool']['assets'])]:
   (out/(label+'.step')).write_bytes(s.asset(assets['model.step']));(out/(label+'.json')).write_bytes(s.asset(assets['view.json']))
 finally:s.close()
 paths={'holder_step':str(out/'holder.step'),'battery_step':str(out/'battery.step')}
 phase(root,d,ident,'Reading functional surfaces and mounting features')
 run_cad({**paths,'mode':'analyze'},out);analysis=json.loads((out/'analysis.json').read_text())
 images=[atlas(json.loads((out/(label+'.json')).read_text())) for label in ['holder','battery']]
 digest=fingerprint(d,base);receipts=[];prior=d.get('holder_design') or {};spec=None;evidence_analysis=analysis
 if a.get('reuse'):
  if prior.get('fingerprint')!=digest or not prior.get('spec') or prior.get('status')=='needs_information':raise IntegrityError('The holder, battery or evidence changed. Analyze the connection again.')
  spec=copy.deepcopy(prior['spec'])
  overrides=a.get('parameters',{})
  if set(overrides)-set(DIMENSIONS):raise IntegrityError('Unknown holder dimension')
  spec['parameters'].update(overrides)
 else:
  compact={k:{'bounds':v['bounds'],'mounts':v['mounts'],'faces':v['faces'][:65]} for k,v in analysis.items()}
  prompt={'task':'''Design a sliding battery holder using the supplied geometry and original working-pair demonstration. Identify function before dimensions. The first image is the original holder; second is the TARGET battery. Their coordinates are independent. The demonstration explains the original working pair, never proves target fit. Cite holder/battery and the demonstration source ID when used. Recover a right-handed TEMPLATE frame in holder coordinates: X across two rails, +Y toward seating stop, +Z away from backing, insertion exit -Y. Frame rotates XYZ then translates. Template parameters in that frame: center_x and start_y locate two straight rails; base_z is existing back's inside surface; inner_width is between upright inner faces; wall_thickness, rail_height, lip_depth inward overhang, lip_thickness, rail_length; stop_thickness beyond rail end; back_thickness describes EXISTING back. The engine preserves the existing mounting back and holes, builds two walls, inward lips and an end stop, and compares local rail replacement versus replacing the full fitting section. It never creates a generic replacement back. edit_regions are 1–4 TEMPLATE-coordinate boxes enclosing the old guide/stop material to replace, entirely at or above base_z. Use separate tight boxes for local edits; engine also tests their bounding box for a fitting-section rebuild. battery_position maps the original TARGET battery to HOLDER coordinates, rotated XYZ then translated. Choose seated clearance as requested, preserving hole seats. Every required functional role must reference supplied face IDs and explain evidence; high confidence only when justified. If the geometry is not a straight parallel-rail holder, the release/latch is uncertain, target interface insufficiently known, or this template cannot represent it, set question to one useful plain-language request and do not invent a fit. Blank question only if sufficiently supported. Unseen elastic latch behavior is not verified. Limits: local change <=20% material, fitting-section rebuild <=60%, either stays within original envelope +0.5 units. Parameters remain provisional if scale unconfirmed. Do not ask the owner to align parts or enter coordinates. Explain each dimension's source and assumption in parameter_reasons.''',
          'holder_interface_rule':holder_interface_rule(),'mounting_hole_rule':mounting_rule(),'geometry':compact,'instruction':str(a.get('text',''))[:2000],'clearance':gap,'scale_confirmed':d['target_tool'].get('scale_confirmed',False),'working_pair_demonstration':demonstration,'protected_regions':d.get('protections',[])}
  if a.get('_repair'):
   prompt['failed_checks']=a.get('feedback',[]);prompt['previous_parameters']=a.get('previous_parameters',{});prompt['repair_instruction']='One repair attempt: correct the dimensions or placement using the failed checks. Do not relax protection, envelope or material limits. Ask a useful question if evidence cannot resolve the failure.'
  while len(canonical(prompt).encode())>22000 and len(compact['holder']['faces'])>15:
   for v in compact.values():v['faces']=v['faces'][:-5]
  evidence_analysis=compact
  phase(root,d,ident,'Identifying how the holder supports, retains and releases the battery')
  spec,receipt=request(ident+'-functional-plan',prompt,schema(),images+demo_images);receipts.append(receipt)
  (out/'functional-plan.json').write_text(canonical(spec))
 record={'id':uid(),'created':now(),'family':'sliding_holder','template_version':'sliding-holder-v1','fingerprint':digest,'base_revision':base['id'],'target_revision':d['target_tool']['revision'],'spec':spec,'status':'analyzed','attempts':[],'scale_confirmed':d['target_tool'].get('scale_confirmed',False),'physical_fit_verified':False,'evidence_source':demonstration['source'] if demonstration else None}
 try:
  validate_spec(spec,evidence_analysis)
  allowed={'holder','battery'}|({demonstration['source']} if demonstration else set())
  if not set(spec['evidence_source_ids'])<=allowed:raise ValueError('The design cites evidence that is not attached to this analysis')
 except (ValueError,KeyError) as error:record.update(status='needs_information',question=str(error));return None,record,{'passes':receipts}
 if spec.get('question'):record.update(status='needs_information',question=spec['question']);return None,record,{'passes':receipts}
 if a.get('analyze_only'):return None,record,{'passes':receipts}
 protected=mounting_protections(base)+[p['bounds'] for p in d.get('protections',[])+d.get('accepted_corrections',[])]
 for key in d.get('locks',[]):
  if not key.startswith('face:'):raise IntegrityError('This holder has a protected procedural feature. Keep that design in the existing feature-edit workflow.')
 best=None
 for strategy in ['local_adjustment','rebuild_interface']:
  folder=out/strategy;phase(root,d,ident,'Building and checking '+strategy.replace('_',' '))
  try:
   cad({**paths,'spec':spec,'strategy':strategy,'clearance':gap,'protected':protected,'locks':d.get('locks',[])},folder)
   checks=json.loads((folder/'checks.json').read_text());record['attempts'].append(checks)
   if not checks['passed']:continue
   rv=json.loads((folder/'view.json').read_text());assembly=json.loads((folder/'assembly.json').read_text())
   review_schema=provider.schema({'acceptable':{'type':'boolean'},'summary':T,'issues':{'type':'array','items':T,'maxItems':8}})
   phase(root,d,ident,'Reviewing the constructed holder against the functional description')
   review,receipt=request(ident+'-review-'+strategy,{'task':'Review original holder, target battery, new holder and assembly. Does the generated parallel-rail holder match the identified support, retention, seating and release behavior? Reject if backing, mounting features, release access, or required guides are compromised. No claim of physical fit. The geometry checks are sampled, not strength or latch certification.','holder_interface_rule':holder_interface_rule(),'functional_description':spec,'checks':checks,'working_pair_demonstration':demonstration},review_schema,images+[atlas(rv),atlas(assembly)]+demo_images);receipts.append(receipt);checks['visual_review']=review
   if not review['acceptable']:checks['passed']=False;checks['issues'].extend(review['issues'] or ['Visual review rejected the design']);continue
   if best is None or checks['metrics']['score']<best[1]['metrics']['score']:best=(folder,checks)
  except (ValueError,subprocess.TimeoutExpired) as error:record['attempts'].append({'strategy':strategy,'passed':False,'issues':[str(error)[:500]]})
 if not best:
  if not a.get('_repair') and not a.get('reuse'):
   phase(root,d,ident,'Correcting the design once using the failed geometry checks')
   feedback=[{'strategy':c['strategy'],'issues':c['issues']} for c in record['attempts']]
   proposal,repaired,receipt=execute(root,d,{**a,'_repair':True,'feedback':feedback,'previous_parameters':spec['parameters']},out/'repair',ident+'-repair')
   repaired['attempts']=record['attempts']+repaired.get('attempts',[]);repaired['repair_attempted']=True
   if proposal:proposal['holder_design']=repaired
   return proposal,repaired,{'passes':receipts+[receipt]}
  record.update(status='no_acceptable_candidate',question='Neither approach passed the checks. The original holder is preserved; the report lists the unresolved fit requirements.');return None,record,{'passes':receipts}
 folder,checks=best;record.update(status='preview',strategy=checks['strategy'],selection_reason='Lowest changed-material fraction among candidates that passed geometry and visual checks.',clearance=gap)
 s=ReleaseStore(root)
 try:
  assets={n:s.put((folder/n).read_bytes()) for n in ['model.step','model.stl','view.json','report.json','recipe.json','checks.json']}
  assets['design.json']=s.put(canonical(record).encode());report=json.loads((folder/'report.json').read_text())
  revision={'id':uid(),'created':now(),'assets':assets,'features':[],'base_asset':assets['model.step'],'bounds':report['bounds'],'note':spec['summary'],'scaled':base.get('scaled',False),'unknowns':spec['uncertainties']+['Insertion and retention checks are sampled. Physical fit, strength and elastic latch behavior require testing.']}
  if (folder/'fit-test/model.step').exists():
   record['fit_test']={'assets':{n:s.put((folder/'fit-test'/n).read_bytes()) for n in ['model.step','model.stl','view.json','report.json']},'revision':revision['id'],'purpose':'Short cross-section for checking rail fit only; not a load-bearing holder.'}
   record['fit_test']['assets']['preview.jpg']=s.put(atlas(json.loads((folder/'fit-test/view.json').read_text())))
  else:record['fit_test_error']=(folder/'coupon-error.txt').read_text() if (folder/'coupon-error.txt').exists() else 'Fit-test section unavailable'
  if not current(d):
   if not any(r['id']==base['id'] for r in d['revisions']):d['revisions'].append(copy.deepcopy(base))
   d['current']=base['id']
   if d['proposal'].get('starting_position'):d['target_tool']['position']=copy.deepcopy(d['proposal']['starting_position'])
  prop={'kind':'holder_design','base':d['current'],'revision':revision,'starting_position':spec['battery_position'],'starting_candidate':'functional-holder-design','holder_position':{'rotation':[0,0,0],'translation':[0,0,0]},'holder_design':record}
  record['preview_revision']=revision['id'];assets['design.json']=s.put(canonical(record).encode());return prop,record,{'passes':receipts}
 finally:s.close()
