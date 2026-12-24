"""Durable bounded workers; paid requests use the existing budget gate."""
import sys,json,threading,subprocess,io,math
from pathlib import Path
from tool_store import *
import provider,media
from routing import choose
N={'type':'number'};T={'type':'string'};B={'type':'boolean'}
vec={'type':'array','items':N,'minItems':3,'maxItems':3}
FEATURE=provider.schema({'id':T,'name':T,'operation':{'type':'string','enum':['add','cut']},'kind':{'type':'string','enum':['box','cylinder','cone','sphere','profile']},'origin':vec,'size':vec,'rotation':vec,'profile':{'type':'array','items':{'type':'array','items':N,'minItems':2,'maxItems':2},'maxItems':40},'rounding':N,'color':T,'source_ids':{'type':'array','items':T}})
DESIGN=provider.schema({'summary':T,'features':{'type':'array','items':FEATURE,'maxItems':18},'unknowns':{'type':'array','items':T},'question':T})
ANALYSIS=provider.schema({'view':{'type':'string','enum':VIEWS},'identity_match':{'type':'string','enum':['match','mismatch','uncertain']},'quality':{'type':'string','enum':['usable','blurry','obscured','uncertain']},'note':T,'measurements':{'type':'array','maxItems':8,'items':provider.schema({'value_mm':N,'feature':T,'axis':{'type':'string','enum':['x','y','z','selected']},'contacts':T,'readable':B})}})
TARGET=provider.schema({'description':T,'feature_ids':{'type':'array','items':T},'question':T})

def normalize(raw):
    from safe_images import decode,ImageRejected
    try:return decode(raw,operation='tool')
    except ImageRejected as exc:raise IntegrityError(str(exc)) from exc

def queue(s,d,a):
    if d.get('work') and d['work']['status'] in ['queued','running']:raise Conflict('A tool operation is already running')
    from tool_reliability import preflight
    checks=preflight(s,d)
    if checks['missing_files'] and a['action']!='tool_health':raise IntegrityError('Missing project files: '+', '.join(checks['missing_files']))
    if a['action']=='tool_chat':
        from chat_block import dimensions
        message=str(a.get('text','')).strip()
        size=dimensions(message) if len(message)<=4000 else None
        if size:
            from manual_cad import queue as preview
            x,y,z=size
            if any(not 0.01<=value<=1000 for value in size):
                raise IntegrityError('Use block dimensions between 0.01 and 1000 mm.')
            history=list((current(d) or {}).get('manual',{}).get('operations',[]))
            label=f'Block {x:g} x {y:g} x {z:g} mm'
            history.append({'id':uid(),'name':label,'type':'extrude','profile':'rectangle','width':x,'height':y,'length':z,'mode':'new','component_id':d['active_component']})
            d.setdefault('chat',[]).extend([{'role':'user','text':message,'created':now()},
                {'role':'assistant','text':f'Preparing {label}. Click Keep change when the preview is ready.','created':now()}])
            return preview(s,d,{'operations':history})
    if a['action'] in ['tool_build','tool_correct','tool_chat','tool_adapt','tool_demo','tool_analyze','tool_interpret','tool_voice','tool_assist_plan','tool_assist_run','tool_compare','tool_holder_design'] and not checks['ai_configured']:raise IntegrityError('AI is not configured. Open Studio connection settings before starting this action.')
    if a['action'] in ['tool_adapt','tool_holder_design']:
        if not d.get('target_tool') or not (current(d) or d.get('proposal')):raise IntegrityError('Import a holder and link a battery first')
        if d.get('proposal') and d['proposal']['kind']!='import' and not (a['action']=='tool_holder_design' and a.get('reuse') and d['proposal']['kind']=='holder_design'):raise Conflict('Keep or reject the current preview before adapting again')
        gap=a.get('clearance',.3)
        if type(gap) not in (int,float) or not math.isfinite(gap) or not .05<=gap<=2:raise IntegrityError('Clearance must be 0.05 to 2 model units')
    if d['proposal'] and a['action'] in ['tool_build','tool_correct','tool_scale','tool_import','tool_retry_geometry','tool_fillet','tool_assist_plan','tool_assist_run','tool_accessory_cut']:raise Conflict('Keep or reject the existing preview first')
    if a['action']=='tool_tray':
        from tool_tray import parameters
        parameters(a)
        if d.get('proposal'):raise Conflict('Keep or reject the existing preview first')
        if d.get('accessory_mode')!='scratch' or not d.get('target_tool',{}).get('scale_confirmed'):raise IntegrityError('Use a scaled tool and Create accessory from scratch')
    if a['action']=='tool_retry_geometry':
        previous=d.get('work') or {}
        if previous.get('status')!='failed' or not previous.get('answer_asset') or previous.get('base')!=d['current']:raise IntegrityError('No reusable CAD analysis matches this revision')
        a={**previous['request'],'action':previous['kind'],'cached_answer':previous['answer_asset'],'cached_receipt':previous['receipt_asset']}
    if a['action']=='tool_chat':
        text=str(a.get('text','')).strip()
        if not text or len(text)>4000:raise IntegrityError('Enter a message of up to 4,000 characters')
        d.setdefault('chat',[]).append({'role':'user','text':text,'created':now()})
    ident=uid();d['work']={'id':ident,'kind':a['action'],'status':'queued','created':now(),'phase':'Waiting for worker','error':None,'base':d['current'],'request':a};save(s,d,d['serial'])
    threading.Thread(target=worker,args=(s.root,d['id'],ident,a),daemon=True).start();return d

def worker(root,pid,ident,a):
    out=ROOT/'work/tool-jobs'/ident;out.mkdir(parents=True,exist_ok=True);s=None
    try:
        s=ReleaseStore(root);d=read(s,pid);d['work'].update(status='running',started=now(),phase='Preparing project files');save(s,d,d['serial']);serial=d['serial'];kind=a['action'][5:];rev=current(d)
        images=[];source_records=[];transcripts=[]
        if a.get('correction'):
            a['source']=next(x['source'] for x in d['corrections'] if x['id']==a['correction'])
        sources=[source_for(d,a['source'])] if a.get('source') else [x for x in d['sources'] if x.get('identity_confirmed') and (x['mime'].startswith(('image/','video/')) or x['mime']=='application/pdf' or x.get('mesh_view_asset'))]
        # Prefer distinct views before repeated close-ups.
        sources=sorted(sources,key=lambda x:(x.get('view')=='detail',x.get('view','')))
        unique=[];rest=[];seen=set()
        for item in sources:
            (rest if item.get('view') in seen else unique).append(item);seen.add(item.get('view'))
        sources=unique+rest
        for src in ([] if kind in ['fillet','fetch_reference','chat','adapt','demo','health','protect_mounts','holder_design','tray'] else sources[:12] if kind in ['assist_plan','assist_run','compare','build','correct'] else sources[:6]):
            raw=s.asset(src['asset'])
            if src['mime'].startswith('image/'):
                normalized,size=normalize(raw);images.append(normalized);source_records.append({'id':src['id'],'view':src['view'],'size':size})
            elif src.get('mesh_view_asset'):
                from tool_visual import render,jpeg
                images.append(jpeg(render(json.loads(s.asset(src['mesh_view_asset'])),src.get('view','back-left'))));source_records.append({'id':src['id'],'view':src.get('view'),'kind':'reference mesh; not dimensional proof'})
            elif src['mime']=='application/pdf':
                from tool_documents import pages
                for page in pages(raw,src.get('pdf_page',1)):
                    images.append(page);source_records.append({'id':src['id'],'view':'drawing','page':src.get('pdf_page',1)})
            elif src['mime'].startswith(('video/','audio/')):
                file=out/(src['id']+'.media');file.write_bytes(raw)
                decoded=media.extract(file,out/src['id'])
                for f in decoded['frames'][:min(3,max(0,12-len(images)))]:images.append(f['path'].read_bytes());source_records.append({'id':src['id'],'seconds':f['seconds'],'view':src['view']})
                if kind in ['analyze','voice'] and decoded['audio']:
                    # Close the writer lease before a bounded network operation.
                    s.close();s=None
                    transcript=provider.transcribe(ident+'-audio',decoded['audio'],decoded['duration']);transcripts.append(transcript)
                    s=ReleaseStore(root)
        base_raw=s.asset(rev['assets']['model.step']) if rev else None
        cached_answer=json.loads(s.asset(a['cached_answer'])) if a.get('cached_answer') else None
        cached_receipt=json.loads(s.asset(a['cached_receipt'])) if a.get('cached_receipt') else None
        s.close();s=None
        phases={'health':'Checking AI connection','protect_mounts':'Finding mounting holes and surrounding supports','demo':'Transcribing speech and reviewing video','adapt':'Analyzing holder and battery','import':'Converting and validating CAD','find_starting_design':'Comparing candidate holder geometry','chat':'Requesting AI reply','references':'Searching reference materials','accessory_check':'Checking geometric overlap','accessory_cut':'Building clearance preview','scale':'Scaling geometry','fillet':'Building roundover preview'}
        progress=phases.get(kind,'Analyzing references and preparing the result')
        ps=ReleaseStore(root)
        try:ps.event(pid,'tool_progress',None,{'job':ident,'message':progress,'created':now()})
        finally:ps.close()
        result=None;proposal=None;receipt=None
        if kind=='health':
            from tool_reliability import preflight
            from tool_api import Reader
            rs=Reader(root)
            try:d['health']=preflight(rs,d)
            finally:rs.close()
            try:
                models=provider.available();d['health']['ai_reachable']=bool(models)
                d['health']['message']='AI connection available' if models else 'No available AI models returned'
            except Exception:
                d['health']['ai_reachable']=False;d['health']['message']='AI connection failed. Check the connection settings or network.'
            d['health']['checked']=now()
        if kind=='protect_mounts':
            base=rev or (d.get('proposal') or {}).get('revision')
            if not base:raise IntegrityError('Import a holder first')
            from tool_api import Reader
            rs=Reader(root)
            try:(out/'protected.step').write_bytes(rs.asset(base['assets']['model.step']))
            finally:rs.close()
            task=subprocess.run([sys.executable,str(Path(__file__).with_name('tool_protect.py')),str(out/'protected.step'),str(out/'protections.json')],capture_output=True,text=True,timeout=600)
            if task.returncode:raise IntegrityError('Could not analyze mounting holes. Original geometry is preserved.')
            mounts=json.loads((out/'protections.json').read_text())
            if not mounts:raise IntegrityError('No through mounting holes identified. No protection was added.')
            existing=d.setdefault('protections',[])
            for m in mounts:
                if any(p['asset']==base['assets']['model.step'] and p['bounds']==m['bounds'] for p in existing):continue
                existing.append({'id':uid(),'text':'Mounting hole '+str(len(existing)+1)+' and support','bounds':m['bounds'],'asset':base['assets']['model.step'],'revision':base['id'],'created':now()})
        if kind=='demo':
            from tool_demo import prepare
            d['demonstration']=prepare(root,d,out,ident)
        if kind=='adapt':
            from tool_adapt import execute
            proposal,d['adaptation'],receipt=execute(root,d,a,out,ident)
        if kind=='tray':
            from tool_tray import run
            proposal,d['tray_design']=run(root,d,a,out)
        if kind=='holder_design':
            from tool_design import execute
            proposal,d['holder_design'],receipt=execute(root,d,a,out,ident)
        if kind=='chat':
            from tool_chat import answer
            result,receipt=answer(root,d,a,ident)
            d.setdefault('chat',[]).append({'role':'assistant','text':result['reply'],'suggested_change':result['suggested_change'],'created':now()})
        if kind=='find_starting_design':
            from tool_candidates import search
            d['starting_designs']=search(root,d,out)
        if kind in ['accessory_check','accessory_cut']:
            from tool_accessory import run
            proposal,check=run(root,d,a,out)
            d['clearance_check']=check
        if kind in ['assist_plan','assist_run','compare']:
            import tool_assist
            if not rev:raise IntegrityError('Build or import a tool model first')
            if d.get('target_tool'):
                from tool_visual import atlas
                s=ReleaseStore(root);target_view=json.loads(s.asset(d['target_tool']['assets']['view.json']));s.close();s=None
                images.insert(0,atlas(target_view));source_records.insert(0,{'id':'linked-battery','view':'detail','note':'Saved target battery geometry, not a photograph; use saved position to relate it to hanger'})
            if not images:raise IntegrityError('Confirm at least one reference photo, drawing or recording')
            s=ReleaseStore(root);view=json.loads(s.asset(rev['assets']['view.json']));s.close();s=None
            if kind=='assist_plan':
                text=str(a.get('text','')).strip()
                if not text:raise IntegrityError('Describe the change you want')
                result,receipt=tool_assist.plan(d,view,images,source_records,text,ident+'-plan',a.get('selection'))
                d['edit_plan']={'base':d['current'],'plan':result,'instruction':text,'created':now()}
            elif kind=='assist_run':
                proposal,checked,view,receipts=tool_assist.execute(root,d,d['edit_plan']['plan'],images,source_records,out,ident)
                tool_assist.save_pairs(root,checked,view,images,source_records);d['visual_review']=checked
                receipt={'passes':receipts}
            else:
                checked,receipt=tool_assist.review(d,view,images,source_records,ident+'-compare');checked['revision']=rev['id']
                tool_assist.save_pairs(root,checked,view,images,source_records);d['visual_review']=checked
        if kind=='fetch_reference':
            from tool_references import fetch
            raw,url=fetch(str(a.get('url','')),20*1024*1024)
            if raw.startswith(b'%PDF'):mime='application/pdf'
            elif b'ISO-10303-21' in raw[:100]:mime='application/step'
            elif url.lower().split('?')[0].endswith('.stl'):mime='model/stl'
            else:raw,_=normalize(raw);mime='image/jpeg'
            s=ReleaseStore(root);asset=s.put(raw);s.close();s=None
            if not any(x['asset']==asset for x in d['sources']):d['sources'].append({'id':uid(),'asset':asset,'name':url.rsplit('/',1)[-1][:120],'mime':mime,'view':'detail','identity_confirmed':False,'quality':'unchecked','note':'Check exact model before using this reference.','kind':'reference','url':url,'page':url})
        if kind=='voice':
            if not transcripts:raise IntegrityError('No speech was found in this recording')
            d['voice_text']=transcripts[-1].get('text','')
        if kind in ['analyze','interpret','build','correct']:
            if d.get('target_tool'):
                from tool_visual import atlas
                s=ReleaseStore(root);target_view=json.loads(s.asset(d['target_tool']['assets']['view.json']));s.close();s=None
                images.insert(0,atlas(target_view));source_records.insert(0,{'id':'linked-battery','view':'detail','note':'Saved target battery geometry, not a photograph; use saved position to relate it to hanger'})
            if not images:raise IntegrityError('Add a clear source photo or video; confirm its identity before building')
            route=choose('measurement_vision' if kind=='analyze' else 'design',provider.available()) if cached_answer is None else {'model':'cached'}
            if kind=='analyze':
                prompt={'task':'Review source quality, exact identity and view. Read only visible caliper measurements or supported speech. Identify both contact surfaces, never guess hidden readings. Report unreadable measurements as unreadable. Do not scale geometry.','identity':d['identity'],'orientation':d['orientation'],'current_bounds':rev.get('bounds') if rev else None,'axis_rule':'X is physical left-right, Y is physical front-back, Z is bottom-top. Do not confuse image horizontal with model X. If orientation cannot be determined, use selected.','sources':source_records,'transcripts':transcripts};schema=ANALYSIS
            elif kind=='interpret':
                c=next(x for x in d['corrections'] if x['id']==a['correction'])
                prompt={'task':'Identify the exact marked feature before making any CAD changes. Normalized image coordinates are a user trace. Describe boundaries and propose matching existing feature IDs; ask if ambiguous. Do not build geometry.','mark':c,'sources':source_records,'features':rev.get('features',[]) if rev else []};schema=TARGET
            else:
                if not d['identity']['confirmed'] or d['orientation']=='Front not established':raise IntegrityError('Confirm identity and establish front before building')
                if kind=='correct':
                    c=next(x for x in d['corrections'] if x['id']==a['correction'])
                    if not c['confirmed'] or c['interpretation'].get('question'):raise IntegrityError('Confirm an unambiguous interpretation before previewing changes')
                else:c=None
                prompt={'task':'Create an editable visual tool model from photos, proportions FIRST. No measurement is a scale anchor yet. Use declarative solid features only, no code. Initial main envelope approximately 100 units across. X left-right, +Y chosen front, Z up. Supply full feature list with stable IDs. Profiles are XY polygons extruded along Z before XYZ rotations in degrees. Cylinder size[0] is diameter; size[2] height. Features apply in order as boolean add/cut. Rounding is an ALL-EDGE fillet radius, strictly smaller than half the smallest size value; use zero for thin details. Separate solid components are allowed for real moving parts, but do not invent internal mating geometry. Features must cite source IDs. Use no unobserved mating details; list uncertainty. Prefer simple accurate visible contours over many guessed details. For imported base, supply only additional features; never replace base. Preserve locked feature specifications EXACTLY. For corrections only edit identified feature(s), retain other features unchanged. Return question instead of guessing an ambiguous target.','identity':d['identity'],'orientation':d['orientation'],'sources':source_records,'existing_features':rev.get('features',[]) if rev else [],'current_bounds':rev.get('bounds') if rev else None,'has_imported_base':bool(rev and rev.get('base_asset')),'locked':d['locks'],'accepted_corrections':[{'instruction':m['text'],'protected_bounds':m['bounds']} for m in d.get('accepted_corrections',[])],'correction':c};schema=DESIGN
            if cached_answer is not None:
                provider.validate(cached_answer,schema);result,receipt=cached_answer,cached_receipt
            else:result,receipt=provider.response(ident+'-ai',route['model'],canonical(prompt),schema,images[:6],max_output_tokens=8192 if kind in ['build','correct'] else 4096,reasoning_effort='low')
            (out/'answer.json').write_text(canonical(result));(out/'receipt.json').write_text(canonical(receipt))
        if kind=='import' and source_for(d,a['source'])['mime']=='model/stl' and not d.get('target_tool'):
            import trimesh
            s=ReleaseStore(root);src=source_for(d,a['source']);raw=s.asset(src['asset']);mesh=trimesh.load_mesh(io.BytesIO(raw),file_type='stl',process=True)
            if len(mesh.faces)>200000 or not len(mesh.faces):raise IntegrityError('Reference mesh is empty or exceeds 200,000 triangles')
            if not __import__('numpy').isfinite(mesh.vertices).all():raise IntegrityError('Reference mesh has invalid coordinates')
            view={'bounds':mesh.bounds.reshape(-1).tolist(),'reference_only':True,'faces':[{'id':'reference-mesh','positions':mesh.vertices.tolist(),'triangles':mesh.faces.tolist()}]}
            src['mesh_view_asset']=s.put(canonical(view).encode());s.close();s=None;kind='mesh_reference'
        if kind=='fillet':
            if not rev or a.get('revision')!=rev['id']:raise Conflict('Select edges on the current model revision')
            (out/'base.step').write_bytes(base_raw)
            s=ReleaseStore(root);(out/'appearance.json').write_bytes(s.asset(rev['assets']['view.json']));s.close();s=None
            recipe={'base_step':str(out/'base.step'),'appearance_view':str(out/'appearance.json'),'edges':a.get('edges'),'radius':a.get('radius'),'locks':d['locks'],'features':rev.get('features',[]),'source_revision':rev['id']}
            (out/'recipe.json').write_text(canonical(recipe))
            proc=subprocess.run([sys.executable,str(Path(__file__).with_name('tool_fillet.py')),str(out/'recipe.json'),str(out)],capture_output=True,timeout=600,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
            if proc.returncode:
                error=proc.stderr.decode(errors='replace');(out/'cad-error.log').write_text(error,encoding='utf-8')
                raise IntegrityError(error.strip().splitlines()[-1][:500]+'. Your current model is unchanged.')
            s=ReleaseStore(root);assets={name:s.put((out/name).read_bytes()) for name in ['model.step','model.stl','view.json','report.json','recipe.json']};report=json.loads((out/'report.json').read_text())
            revision={'id':uid(),'created':now(),'assets':assets,'features':[],'base_asset':assets['model.step'],'unknowns':rev.get('unknowns',[]),'bounds':report['bounds'],'note':'Roundover: '+str(a['radius'])+' model units on '+str(len(a['edges']))+' selected edges','scaled':rev.get('scaled',False),'roundover':report['roundover']}
            # Preserve locked procedural-feature metadata for subsequent verification.
            if any(not k.startswith('face:') for k in d['locks']):raise IntegrityError('Roundover preview requires face locks; retain or unlock procedural feature protections first')
            proposal={'base':rev['id'],'kind':'fillet','revision':revision}
        if kind in ['build','correct','import','scale']:
            recipe={'features':[]};features=[];unknowns=[];face_map={}
            if kind=='import':
                s=ReleaseStore(root);src=source_for(d,a['source']);raw=s.asset(src['asset']);s.close();s=None
                if src['mime']=='model/stl' and d.get('target_tool'):
                    from tool_accessory import stl_step
                    raw=stl_step(raw,out)
                    s=ReleaseStore(root);src={**src,'mime':'application/step','asset':s.put(raw)};s.close();s=None
                if src['mime'] not in ['application/step','model/step']:raise IntegrityError('STL is reference mesh only. Import STEP for editable solid geometry.')
                (out/'base.step').write_bytes(raw);recipe['base_step']=str(out/'base.step');base_asset=src['asset'];unknowns=['Imported geometry has not been dimensionally or physically verified.']
            elif kind=='scale':
                if not rev or not d.get('shape_approved'):raise IntegrityError('Approve the shape before applying measurements')
                measures=[m for m in d['measurements'] if m['confirmed']]
                m=next((m for m in measures if m['id']==a['measurement']),None)
                if not m:raise IntegrityError('Confirm the measurement and its contact span')
                b=rev['bounds'];span=m.get('model_span') if m['axis']=='selected' else b['xyz'.index(m['axis'])+3]-b['xyz'.index(m['axis'])]
                factor=m['value_mm']/finite(span)
                conflicts=[]
                for other in measures:
                    os=other.get('model_span') if other['axis']=='selected' else b['xyz'.index(other['axis'])+3]-b['xyz'.index(other['axis'])]
                    if os and abs(os*factor-other['value_mm'])>max(.5,other['value_mm']*.02):conflicts.append(other['feature'])
                if conflicts:raise IntegrityError('Measurements disagree with uniform proportions: '+', '.join(conflicts)+'. Correct shape or measurement association first.')
                features=json.loads(json.dumps(rev.get('features',[])))
                for f in features:
                    for k in ['origin','size']:f[k]=[v*factor for v in f[k]]
                    f['profile']=[[v*factor for v in p] for p in f['profile']];f['rounding']*=factor
                base_asset=rev.get('base_asset');recipe['features']=features;unknowns=rev['unknowns']
                if base_asset:
                    import cadquery as cq
                    s=ReleaseStore(root);(out/'unscaled.step').write_bytes(s.asset(base_asset));s.close();s=None
                    cq.exporters.export(cq.importers.importStep(str(out/'unscaled.step')).val().scale(factor),str(out/'base.step'))
                    s=ReleaseStore(root);base_asset=s.put((out/'base.step').read_bytes());s.close();s=None;recipe['base_step']=str(out/'base.step')
            else:
                if result['question']:raise IntegrityError(result['question'])
                features=result['features'];adjustments=[]
                for f in features:
                    max_radius=min(f['size'])*.45
                    if f['rounding']>max_radius:
                        adjustments.append(f['name']+': proposed edge radius reduced to '+str(round(max_radius,3))+' model units to fit the feature thickness.')
                        f['rounding']=max_radius
                valid_sources={x['id'] for x in source_records}
                valid_sources.update(x['id'] for x in d['sources'] if x.get('identity_confirmed'))
                if any(not f['source_ids'] or not set(f['source_ids'])<=valid_sources for f in features):raise IntegrityError('Geometry contains uncited source evidence')
                old={f['id']:f for f in rev.get('features',[])} if rev else {};new={f['id']:f for f in features}
                for key in d['locks']:
                    if old.get(key)!=new.get(key):raise IntegrityError('Proposal changes protected feature '+key)
                if kind=='correct':
                    target=set(c['interpretation']['feature_ids'])
                    for key,f in old.items():
                        if key not in target and new.get(key)!=f:raise IntegrityError('Proposal changes a feature outside the confirmed target')
                if kind=='correct':
                    import tool_geometry
                    from geometry_worker import bounds
                    scope=[]
                    for key in target:
                        for f in [old.get(key),new.get(key)]:
                            if f:scope.append(bounds(tool_geometry.component(f)))
                    selection=c.get('model_selection')
                    if selection:
                        if selection['revision']!=rev['id']:raise Conflict('Correction selection belongs to an older revision')
                        b=selection['descriptor']['bounds'];margin=max(2,max(rev['bounds'][i+3]-rev['bounds'][i] for i in range(3))*.05)
                        scope.append([v-margin for v in b[:3]]+[v+margin for v in b[3:]])
                    if not scope:raise IntegrityError('Select the corresponding CAD face so this correction has a bounded target')
                    (out/'previous.step').write_bytes(base_raw);recipe.update(previous_step=str(out/'previous.step'),edit_bounds=scope)
                recipe.update(features=features,locks=d['locks'],protected_faces=[x[5:] for x in d['locks'] if x.startswith('face:')]);unknowns=result['unknowns']+adjustments;base_asset=rev.get('base_asset') if rev else None
                if base_asset:
                    s=ReleaseStore(root);(out/'base.step').write_bytes(s.asset(base_asset));s.close();s=None;recipe['base_step']=str(out/'base.step')
                # Protected volumes are checked against the resulting solid too.
                if rev and d['locks']:
                    import tool_geometry,cadquery as cq
                    protected={}
                    for key in d['locks']:
                        if key in old:
                            (out/'previous.step').write_bytes(base_raw)
                            previous=cq.importers.importStep(str(out/'previous.step')).val();region=tool_geometry.component(old[key])
                            solid=previous.intersect(region) if old[key]['operation']=='add' else region.cut(previous)
                            if solid.Solids():
                                path=out/(uid()+'.step');cq.exporters.export(solid,str(path));protected[key]={'path':str(path),'void':old[key]['operation']=='cut'}
                    recipe['protected_steps']=protected
            if kind=='scale' and any(k.startswith('face:') for k in d['locks']):
                import cadquery as cq
                from geometry_worker import face_key
                (out/'previous.step').write_bytes(base_raw);previous=cq.importers.importStep(str(out/'previous.step')).val()
                face_map={'face:'+face_key(f):'face:'+face_key(f.scale(factor)) for f in previous.Faces()}
            (out/'recipe.json').write_text(canonical(recipe))
            proc=subprocess.run([sys.executable,str(Path(__file__).with_name('tool_geometry.py')),str(out/'recipe.json'),str(out)],capture_output=True,timeout=600,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
            if proc.returncode:
                error=proc.stderr.decode(errors='replace');(out/'cad-error.log').write_text(error,encoding='utf-8')
                reason=error.strip().splitlines()[-1].split(': ',1)[-1] if error.strip() else 'The CAD worker stopped unexpectedly'
                raise IntegrityError('Model validation failed: '+reason[:500]+'. Your current model is unchanged.')
            s=ReleaseStore(root);assets={name:s.put((out/name).read_bytes()) for name in ['model.step','model.stl','view.json','report.json','recipe.json']};report=json.loads((out/'report.json').read_text())
            revision={'id':uid(),'created':now(),'assets':assets,'features':features,'base_asset':base_asset,'unknowns':unknowns,'bounds':report['bounds'],'note':result['summary'] if result else kind,'scaled':kind=='scale','face_map':face_map}
            proposal={'base':d['current'],'kind':kind,'revision':revision}
            if kind=='scale':proposal['scale']={'measurement':m['id'],'factor':factor,'verified_fit':False}
        elif kind=='references':
            import tool_references
            d['reference_search']=tool_references.search_materials(d['identity'])
            d['reference_search']['searched_at']=now()
            try:urls,notes=tool_references.find(d['identity'],ROOT)
            except Exception:urls,notes=[],['Photo discovery unavailable']
            added=[]
            for url,page in urls:
                try:
                    raw,resolved=tool_references.fetch(url);normalized,size=normalize(raw)
                    if s is None:s=ReleaseStore(root)
                    asset=s.put(normalized)
                    if not any(x['asset']==asset for x in d['sources']):added.append({'id':uid(),'asset':asset,'name':'Web reference','mime':'image/jpeg','view':'detail','identity_confirmed':False,'quality':'unchecked','note':'Confirm exact model and assign angle','kind':'reference','url':resolved,'page':page})
                    s.close();s=None
                except Exception as e:notes.append(str(e)[:160])
            d['reference_search']['photos_added']=len(added)
            d['reference_search']['photo_notes']=notes
            d['sources'].extend(added)
        if proposal and kind in ['build','correct','fillet'] and images and cached_answer is None:
            # A real render, rather than the feature description, is reviewed.
            import tool_assist,copy
            if s is None:s=ReleaseStore(root)
            view=json.loads(s.asset(proposal['revision']['assets']['view.json']));s.close();s=None
            checked,review_receipt=tool_assist.review(d,view,images,source_records,ident+'-visual')
            if checked['status']=='needs_changes' and kind=='build':
                temp=copy.deepcopy(d);temp['revisions'].append(proposal['revision']);temp['current']=proposal['revision']['id']
                fix,fix_receipt=tool_assist.plan(temp,view,images,source_records,'Correct visible discrepancies in this proposal without inventing unseen features.',ident+'-visual-plan',feedback=checked)
                if not fix['question']:
                    temp['edit_plan']={'base':temp['current'],'plan':fix}
                    try:
                        improved,checked,view,loop_receipts=tool_assist.execute(root,temp,fix,images,source_records,out,ident+'-visual-loop')
                        improved['base']=d['current'];improved['kind']=kind;proposal=improved
                    except Exception as error:
                        checked['issues'].append('Automatic correction stopped: '+str(error)[:300])
                else:checked['issues'].append(fix['question'])
            checked['revision']=proposal['revision']['id'];tool_assist.save_pairs(root,checked,view,images,source_records)
            proposal['revision']['visual_review']=checked;d['visual_review']=checked
        if s is None:s=ReleaseStore(root)
        fresh=read(s,pid)
        if fresh['serial']!=serial:raise Conflict('Project changed during processing; result retained in job archive and not applied')
        if receipt:d['work']['receipt_asset']=s.put(canonical(receipt).encode())
        if proposal:
            if a.get('starting_position'):
                proposal['starting_position']=a['starting_position'];proposal['starting_candidate']=a['starting_candidate']
            from tool_memory import check
            check(s,d,proposal)
            d['proposal']=proposal
        elif kind=='analyze':
            src=source_for(d,a['source']);src.update(quality=result['quality'],note=result['note'],suggested_view=result['view'],identity_result=result['identity_match'])
            if result['identity_match']=='mismatch':src['identity_confirmed']=False
            for m in result['measurements']:
                if m['readable'] and m['value_mm']>0:d['measurements'].append({'id':uid(),'source':src['id'],'value_mm':m['value_mm'],'feature':m['feature'],'axis':m['axis'] if src['view'] not in ['detail','underside-angle'] else 'selected','model_span':None,'confirmed':False,'origin':'AI proposed','contacts':m['contacts']})
        elif kind=='interpret':
            c=next(x for x in d['corrections'] if x['id']==a['correction'])
            allowed={f['id'] for f in rev.get('features',[])} if rev else set()
            if not set(result['feature_ids'])<=allowed:raise IntegrityError('AI target does not map to existing features; refine the mark or select the CAD face')
            if not result['feature_ids'] and not c.get('model_selection'):result['question']='Click the matching face on the current model, then mark the photo again so the correction has a definite target.'
            c['interpretation']=result;c['confirmed']=False
        outcome='Preview ready for review' if proposal else 'Finished; results saved'
        if kind=='adapt' and not proposal:outcome='No model change: '+str(d.get('adaptation',{}).get('status','review adaptation report'))
        if kind=='holder_design':outcome='Holder design: '+d['holder_design']['status'].replace('_',' ')
        if kind=='health':outcome=d['health']['message']
        d['work'].update(status='ready',finished=now(),phase='Finished',outcome=outcome,error=None);save(s,d,serial)
    except Exception as exc:
        if s is None:s=ReleaseStore(root)
        latest=read(s,pid)
        if latest.get('work',{}).get('id')==ident:
            latest['work'].update(status='failed',finished=now(),error=str(exc)[:1200])
            if a['action'] in ['tool_build','tool_correct'] and (out/'answer.json').exists() and (out/'receipt.json').exists():
                latest['work']['answer_asset']=s.put((out/'answer.json').read_bytes());latest['work']['receipt_asset']=s.put((out/'receipt.json').read_bytes())
            save(s,latest,latest['serial'])
    finally:
        if s:s.close()
