"""Tool workflow snapshots and immutable revisions in the existing backup store."""
import json,math,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'phase5'))
from release_store import ROOT,ReleaseStore,canonical,uid,now,model_for,IntegrityError,Conflict
VIEWS=['front','back','left','right','top','bottom','front-left','front-right','back-left','back-right','underside-angle','detail']

def all_tools(s):
    rows=s.db.execute("SELECT project_id,payload FROM events WHERE kind='tool_state' AND project_id NOT IN (SELECT project_id FROM events WHERE kind='tool_project_removed' AND project_id IS NOT NULL) ORDER BY rowid DESC").fetchall();seen=set();out=[]
    for r in rows:
        if r['project_id'] in seen:continue
        seen.add(r['project_id']);d=json.loads(r['payload']);out.append({'id':d['id'],'name':d['identity']['name'],'status':d['status'],'updated':d['updated'],'revision':d['current'],'library_entry':d.get('library_entry'),'case_templates':d.get('case_templates',[]),'folder':d.get('library_folder'),'kind':d.get('kind','tool'),'target_tool':d.get('target_tool')})
    return out

def read(s,pid):
    if s.db.execute("SELECT 1 FROM events WHERE project_id=? AND kind='tool_project_removed' LIMIT 1",(pid,)).fetchone():
        raise IntegrityError('This tool project was removed')
    row=s.db.execute("SELECT payload FROM events WHERE project_id=? AND kind='tool_state' ORDER BY rowid DESC LIMIT 1",(pid,)).fetchone()
    if not row:raise IntegrityError('Unknown tool project')
    d=json.loads(row[0])
    d.setdefault('components',[{'id':'component-1','name':'Component 1','visible':True}])
    d.setdefault('active_component',d['components'][0]['id'])
    return d

def save(s,d,expected):
    if expected is not None:
        old=read(s,d['id'])
        if old['serial']!=expected:raise Conflict('Project changed. Refresh before making this change.')
        from tool_reliability import track
        track(old,d)
        candidate=(d.get('proposal') or {}).get('revision') or {}
        prior=(old.get('proposal') or {}).get('revision') or {}
        if candidate.get('id') and candidate['id'] != prior.get('id'):
            from design_review import refresh_report
            refresh_report(s, d, current(old), candidate)
    d['serial']=(expected or 0)+1;d['updated']=now()
    s.event(d['id'],'tool_state',None,d)
    return d

def create(s,data):
    name=str(data.get('name','')).strip()[:120]
    if not name:raise IntegrityError('Name this tool')
    pid=s.create_project(name);s.checkpoint(pid,None,model_for(s.put(b'Tool workspace: geometry not built')),'Create tool workspace')
    return save(s,{'id':pid,'serial':0,'identity':{'name':name,'brand':'','model':'','confirmed':False},'orientation':'Front not established','sources':[],'measurements':[],'revisions':[],'current':None,'proposal':None,'locks':[],'corrections':[],'status':'draft','scale':None,'physical_verified':False,'work':None},None)

def current(d):
    return next((r for r in d['revisions'] if r['id']==d['current']),None)

def readiness(d):
    missing=[]
    if not d['identity'].get('confirmed'):missing.append('Confirm the exact tool identity.')
    if d['orientation']=='Front not established':missing.append('Choose which end is the front.')
    if not current(d):missing.append('Build or import editable geometry.')
    if not d.get('shape_approved'):missing.append('Approve the shape and proportions.')
    if not d.get('scale'):missing.append('Apply and review measurements after shape approval.')
    if d['proposal']:missing.append('Keep or reject the pending proposal.')
    if d.get('work') and d['work']['status'] in ['queued','running']:missing.append('Wait for processing to finish.')
    rev=current(d)
    if rev and rev.get('unknowns') and not d.get('details_reviewed'):missing.append('Review unresolved details before completing the tool.')
    return missing

def source_for(d,ident):
    r=next((r for r in d['sources'] if r['id']==ident),None)
    if not r:raise IntegrityError('Source is not attached to this tool')
    return r

def finite(v,low=0,high=10000):
    if type(v) not in (int,float) or not math.isfinite(v) or not low<v<=high:raise IntegrityError('Invalid positive dimension')
    return v

def dispatch(s,a):
    action=a['action'][5:]
    if action=='create_accessory':
        from tool_accessory import create_accessory
        return create_accessory(s,a)
    if action=='create':
        request=a.get('request_id')
        if request:
            old=s.db.execute("SELECT payload FROM events WHERE kind='tool_created_request' AND json_extract(payload,'$.request')=?",(request,)).fetchone()
            if old:return read(s,json.loads(old[0])['project'])
        d=create(s,a)
        if request:s.event(d['id'],'tool_created_request',None,{'request':request,'project':d['id']})
        return d
    d=read(s,a['project']);expected=a.get('serial')
    if expected!=d['serial']:raise Conflict('Project changed. Refresh and try again.')
    if (d.get('work') or {}).get('status') in ['running','queued']:raise Conflict('Wait for the current operation to finish before changing this workspace.')
    if action=='save_case_template':
        rev=current(d)
        name=str(a.get('name','')).strip()[:100]
        body=a.get('body')
        if not name or not rev or d.get('proposal'):raise IntegrityError('Choose a saved body and name the template.')
        if body not in rev.get('body_assets',{}):raise IntegrityError('Select an exported solid body.')
        entries=d.setdefault('case_templates',[])
        if any(item['name'].casefold()==name.casefold() for item in entries):raise IntegrityError('Choose a different template name.')
        entries.append({'id':uid(),'name':name,'project':d['id'],'revision':rev['id'],'body':body})
        return save(s,d,expected)
    if action=='reducer_setup':
        from parametric_reducer import infer,evaluate,DERIVED
        ops=(current(d) or {}).get('manual',{}).get('operations',[])
        existing=next((o for o in ops if o['type']=='reducer'),None)
        op=existing or infer(ops)
        return {'operation':op,'values':evaluate(op['parameters']),'derived':DERIVED,'converting':existing is None}
    if action=='components':
        components=a.get('components');active=a.get('active_component')
        if not isinstance(components,list) or not 1<=len(components)<=200:raise IntegrityError('Use between 1 and 200 components')
        cleaned=[];seen=set()
        for item in components:
            ident=item.get('id');name=str(item.get('name','')).strip()[:100]
            if not isinstance(ident,str) or not ident or len(ident)>100 or ident in seen or not name:raise IntegrityError('Each component needs a unique ID and a name')
            seen.add(ident);cleaned.append({'id':ident,'name':name,'visible':item.get('visible',True) is not False})
        if active not in seen:raise IntegrityError('Choose an active component')
        if not {c['id'] for c in d['components']}.issubset(seen):raise IntegrityError('Existing components cannot be removed here')
        d['components']=cleaned;d['active_component']=active
        return save(s,d,expected)
    if action=='manual_history':
        if d.get('proposal'):raise Conflict('Keep or reject the preview before undo or redo')
        direction=a.get('direction')
        if direction not in ['undo','redo']:raise IntegrityError('Choose undo or redo')
        src='manual_'+direction;dst='manual_'+('redo' if direction=='undo' else 'undo')
        if not d.get(src):raise Conflict('No manual CAD change to '+direction)
        previous=d[src].pop();d.setdefault(dst,[]).append({k:d.get(k) for k in ['current','scale','shape_approved','details_reviewed']})
        d.update(previous)
        return save(s,d,expected)
    if action=='delete_body':
        if d.get('proposal'):raise Conflict('Keep or reject the preview before deleting a body')
        if d.get('locks'):raise IntegrityError('Remove the intended feature locks before deleting a body')
        rev=current(d)
        if not rev:raise IntegrityError('No body to delete')
        bodies=json.loads(s.asset(rev['assets']['view.json'])).get('bodies',[])
        target=a.get('body')
        if not any(b['id']==target for b in bodies):raise IntegrityError('Body no longer exists')
        if len(bodies)==1:
            if d.get('accepted_corrections') or d.get('protections'):raise IntegrityError('Remove protected geometry constraints before deleting the last body')
            d.setdefault('manual_undo',[]).append({k:d.get(k) for k in ['current','scale','shape_approved','details_reviewed']})
            d['manual_undo']=d['manual_undo'][-50:];d['manual_redo']=[]
            d.update(current=None,shape_approved=False,details_reviewed=False)
            return save(s,d,expected)
        from manual_cad import queue
        operations=list(rev.get('manual',{}).get('operations',[]))
        operations.append({'id':uid(),'type':'delete_body','name':'Delete body','target':target})
        return queue(s,d,{'operations':operations})
    if action=='manual':
        from manual_cad import queue
        return queue(s,d,a)
    if action in ['undo_workspace','redo_workspace']:
        from tool_reliability import navigate
        navigate(d,'undo' if action=='undo_workspace' else 'redo')
    elif action=='restore_workspace':
        from tool_reliability import FIELDS,snapshot,preflight
        row=s.db.execute("SELECT payload FROM events WHERE project_id=? AND kind='tool_state' AND json_extract(payload,'$.serial')=? ORDER BY rowid DESC LIMIT 1",(d['id'],a.get('checkpoint'))).fetchone()
        if not row:raise IntegrityError('Saved workspace not found in this project')
        prior=json.loads(row[0])
        if preflight(s,prior)['missing_files']:raise IntegrityError('The saved workspace has missing files; restore from a backup first')
        for revision in prior.get('revisions',[]):
            if not any(r['id']==revision['id'] for r in d['revisions']):d['revisions'].append(revision)
        for k in FIELDS:d.pop(k,None)
        d.update(snapshot(prior));d.pop('clearance_check',None);d.pop('edit_plan',None)
    elif action=='viewer_settings':
        from tool_reliability import settings
        d['viewer_settings']=settings(a.get('settings',{}))
    elif action=='remove_protection':
        if not any(p['id']==a.get('protection') for p in d.get('protections',[])):raise IntegrityError('Unknown protection')
        d['protections']=[p for p in d['protections'] if p['id']!=a['protection']]
    elif action=='choose_starting_design':
        if d.get('proposal'):raise Conflict('Keep or reject the existing preview first')
        if (d.get('work') or {}).get('status') in ['running','queued']:raise Conflict('Wait for the current operation')
        ranked=d.get('starting_designs',{})
        if ranked.get('target_revision')!=d.get('target_tool',{}).get('revision'):raise Conflict('Run the comparison again for this battery revision')
        candidate=next((r for r in ranked.get('results',[]) if r['id']==a.get('candidate')),None)
        if not candidate or not candidate['editable']:raise IntegrityError('Choose an editable candidate from the current comparison')
        ident=uid();d['sources'].append({'id':ident,'asset':candidate['asset'],'name':candidate['name'],'mime':'model/stl' if candidate['format']=='stl' else 'application/step','view':'detail','identity_confirmed':False,'quality':'imported','note':'Starting design selected from saved comparison','kind':'accessory'})
        # Recommended placement belongs to the preview until the owner keeps it.
        import tool_jobs
        return tool_jobs.queue(s,d,{**a,'action':'tool_import','source':ident,'starting_position':candidate['position'],'starting_candidate':candidate['id']})
    elif action=='restore_holder':
        if not d.get('target_tool'):raise IntegrityError('Open an accessory project first')
        if d.get('current') or d.get('proposal'):raise Conflict('A holder is already open')
        if (d.get('work') or {}).get('status') in ['running','queued']:raise Conflict('Wait for processing to finish')
        for row in s.db.execute("SELECT payload FROM events WHERE kind='tool_state' AND project_id=? ORDER BY rowid DESC",(d['id'],)):
            old=json.loads(row[0]);p=old.get('proposal')
            if p and p.get('kind')=='import':
                d['proposal']=p;break
        else:raise IntegrityError('No previous holder import found. Import a hanger first.')
    elif action=='holder_position':
        if not d.get('target_tool'):raise IntegrityError('Open an accessory project first')
        if (d.get('work') or {}).get('status') in ['running','queued']:raise Conflict('Wait for processing to finish')
        if d.get('proposal') and d['proposal']['kind']!='import':raise Conflict('Keep or reject the geometry preview before moving the holder')
        from tool_accessory import position
        d['holder_position']=position(a);d.pop('clearance_check',None)
        from tool_accessory import validate_mate
        d['mate']=validate_mate(a.get('mate'))
        if 'settings' in a:
            from tool_reliability import settings
            d['viewer_settings']=settings(a['settings'])
    elif action=='accessory_position':
        if not d.get('target_tool'):raise IntegrityError('This is not an accessory project')
        if d.get('proposal') or (d.get('work') or {}).get('status') in ['running','queued']:raise Conflict('Finish the current operation first')
        from tool_accessory import position
        d['target_tool']['position']=position(a)
        d.pop('clearance_check',None)
    elif action=='identity':
        prior_identity=d['identity'].copy();prior_orientation=d['orientation']
        d['identity']={k:str(a.get(k,'')).strip()[:120] for k in ['name','brand','model']};d['identity']['confirmed']=a.get('confirmed') is True
        d['orientation']=str(a.get('orientation','Front not established'))[:300]
        changed=any(d['identity'][k]!=prior_identity[k] for k in ['brand','model'])
        if changed or prior_orientation!=d['orientation']:
            d['shape_approved']=False;d['scale']=None;d['details_reviewed']=False
            for m in d['measurements']:m['confirmed']=False
        if changed:
            for src in d['sources']:src['identity_confirmed']=False
        d['status']='draft'
    elif action=='source':
        cap=s.db.execute('SELECT * FROM p3_captures WHERE id=?',(a['capture'],)).fetchone()
        if not cap or cap['project_id']!=d['id']:raise IntegrityError('Upload belongs to another project')
        if a.get('view') not in VIEWS:raise IntegrityError('Choose a source angle')
        upload=s.upload(a['capture'])
        if not any(x['id']==cap['id'] for x in d['sources']):
            d['sources'].append({'id':cap['id'],'asset':cap['asset'],'name':upload['name'],'mime':upload['mime'],'view':a['view'],'identity_confirmed':False,'quality':'unchecked','note':'','kind':a.get('purpose','reference')})
        d['status']='draft'
    elif action=='review_source':
        src=source_for(d,a['source']);src['identity_confirmed']=a.get('confirmed') is True;src['view']=a['view'] if a.get('view') in VIEWS else src['view'];src['note']=str(a.get('note',''))[:600]
    elif action=='pdf_page':
        src=source_for(d,a['source'])
        if src['mime']!='application/pdf':raise IntegrityError('Choose a PDF reference')
        from tool_documents import pages
        pages(s.asset(src['asset']),a['page'])
        src['pdf_page']=int(a['page'])
    elif action=='measurement':
        src=source_for(d,a['source'])
        d['measurements'].append({'id':uid(),'source':src['id'],'value_mm':finite(a['value_mm']),'feature':str(a['feature'])[:200],'axis':a['axis'] if a['axis'] in ['x','y','z','selected'] else 'selected','model_span':finite(a['model_span']) if a.get('model_span') else None,'confirmed':a.get('confirmed') is True,'origin':'owner confirmation','points':a.get('points',[])})
        d['status']='draft'
    elif action=='confirm_measurement':
        m=next((x for x in d['measurements'] if x['id']==a['measurement']),None)
        if not m:raise IntegrityError('Unknown measurement')
        m.update(value_mm=finite(a['value_mm']),axis=a['axis'] if a['axis'] in ['x','y','z','selected'] else 'selected',model_span=finite(a['model_span']) if a.get('model_span') else None,confirmed=a.get('confirmed') is True)
        d['status']='draft';d['scale']=None
    elif action=='mark':
        points=a.get('points',[])
        if not 1<=len(points)<=200 or any(len(p)!=2 or any(type(v) not in (float,int) or not math.isfinite(v) or not 0<=v<=1 for v in p) for p in points):raise IntegrityError('Mark the feature on a source image')
        source_for(d,a['source'])
        selection=a.get('model_selection')
        if selection:
            rev=current(d)
            if not rev or selection.get('revision')!=rev['id']:raise Conflict('Selection belongs to a previous model')
            view=json.loads(s.asset(rev['assets']['view.json']))
            face=next((f for f in view['faces'] if f['id']==selection.get('face')),None)
            if not face:raise IntegrityError('Unknown model face')
            selection={**selection,'descriptor':face['descriptor']};a['model_selection']=selection
        d['corrections'].append({'id':uid(),'source':a['source'],'points':points,'text':str(a.get('text',''))[:2000],'interpretation':None,'confirmed':False,'model_selection':a.get('model_selection')})
    elif action=='confirm_target':
        correction=next(x for x in d['corrections'] if x['id']==a['correction'])
        if not correction['interpretation']:raise IntegrityError('Identify the intended feature first')
        correction['confirmed']=True
    elif action=='lock':
        rev=current(d)
        if not rev:raise IntegrityError('Select a model feature')
        key=a['feature']
        if key.startswith('face:'):
            view=json.loads(s.asset(rev['assets']['view.json']))
            if key[5:] not in [f['id'] for f in view['faces']]:raise IntegrityError('Face does not belong to current geometry')
        elif key not in [f['id'] for f in rev.get('features',[])]:raise IntegrityError('Select a model feature')
        if a['feature'] not in d['locks']:d['locks'].append(a['feature'])
    elif action=='unlock':d['locks']=[x for x in d['locks'] if x!=a['feature']]
    elif action=='forget_correction':
        memories=d.get('accepted_corrections',[])
        if not any(m['id']==a.get('memory') for m in memories):raise IntegrityError('Unknown accepted correction')
        d['accepted_corrections']=[m for m in memories if m['id']!=a['memory']]
    elif action=='decide':
        prop=d['proposal']
        if not prop or prop['base']!=d['current']:raise Conflict('Proposal no longer matches the current revision')
        if a['decision']=='keep':
            if prop['kind']=='manual':
                from manual_geometry import check_protected
                check_protected(s,d,prop)
            else:
                from tool_memory import check,remember
                check(s,d,prop)
            if prop.get('starting_position'):
                d['target_tool']['position']=prop['starting_position'];d['starting_design']=prop['starting_candidate'];d.pop('clearance_check',None)
            if prop.get('holder_position'):
                d['holder_position']=prop['holder_position'];d['mate']=None
            if prop['kind']!='manual':remember(s,d,prop)
            else:
                d.setdefault('manual_undo',[]).append({k:d.get(k) for k in ['current','scale','shape_approved','details_reviewed']});d['manual_undo']=d['manual_undo'][-50:];d['manual_redo']=[]
            d['revisions'].append(prop['revision']);d['current']=prop['revision']['id'];d['shape_approved']=False;d['details_reviewed']=False;d['status']='draft'
            if prop['kind'] in ['scale','tray','manual']:
                d['scale']=prop['scale'];d['shape_approved']=True
                d['locks']=[prop['revision'].get('face_map',{}).get(k,k) for k in d['locks']]
                for m in d['measurements']:
                    if prop['kind']=='scale' and m.get('model_span'):m['model_span']*=prop['scale']['factor']
            else:d['scale']=None
        elif a['decision']!='reject':raise IntegrityError('Choose keep or reject')
        if prop['kind']=='adapt':
            d.setdefault('adapt_memory',[]).append({'decision':a['decision'],'summary':prop['revision']['note'],'clearance':prop['adaptation']['clearance'],'created':now()})
            d['adaptation']={**d.get('adaptation',{}),'status':'kept' if a['decision']=='keep' else 'rejected'}
        if prop['kind']=='holder_design':
            d['holder_design']={**prop['holder_design'],'status':'kept' if a['decision']=='keep' else 'rejected'}
            d.setdefault('design_decisions',[]).append({'design':prop['holder_design']['id'],'decision':a['decision'],'created':now()})
        d['proposal']=None
        d.pop('edit_plan',None)
    elif action=='save_library':
        rev=current(d)
        if 'folder' in a:
            from product_library import catalog
            path=a['folder']
            choices=[['Studio projects'],['3d Printing']]+catalog(s)['folders']
            if path not in choices:raise IntegrityError('Choose an existing library folder')
            name=str(a.get('name','')).strip()
            if not name or len(name)>120:raise IntegrityError('Enter a design name of up to 120 characters')
            d['identity']['name']=name
            d['library_folder']=path
        if d.get('proposal'):raise IntegrityError('Keep or reject the pending change before saving this version')
        d['library_entry']={'revision':rev['id'] if rev else None,'name':d['identity']['name'],'saved':now(),'scale_confirmed':bool(d.get('scale')),'physical_verified':bool(d.get('physical_verified'))}
    elif action=='shape_approve':
        if not current(d) or d['proposal']:raise IntegrityError('Keep a model revision before approving its shape')
        d['shape_approved']=True
    elif action=='complete':
        d['details_reviewed']=a.get('details_reviewed') is True
        missing=readiness(d)
        if missing:raise IntegrityError(' '.join(missing))
        d['status']='completed';d['physical_verified']=False
    elif action=='restore':
        rev=next((x for x in d['revisions'] if x['id']==a['revision']),None)
        if not rev:raise IntegrityError('Unknown revision')
        restored={**rev,'id':uid(),'created':now(),'note':'Restore '+rev['id']}
        d['proposal']={'base':d['current'],'kind':'restore','revision':restored}
    elif action in ['build','interpret','correct','analyze','scale','import','references','voice','retry_geometry','fillet','assist_plan','assist_run','chat','compare','fetch_reference','accessory_check','accessory_cut','find_starting_design','tray','adapt','demo','health','protect_mounts','holder_design']:
        import tool_jobs
        return tool_jobs.queue(s,d,a)
    else:raise IntegrityError('Unknown tool action')
    return save(s,d,expected)
