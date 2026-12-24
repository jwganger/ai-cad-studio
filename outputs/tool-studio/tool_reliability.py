"""Durable workspace recovery and inexpensive preflight checks. No AI calls."""
import copy,json,math

FIELDS=('current','proposal','holder_position','target_tool','mate','scale','locks',
        'accepted_corrections','protections','shape_approved','details_reviewed',
        'physical_verified','status','viewer_settings','measurements','starting_design','holder_design','tray_design','accessory_mode')

def snapshot(d):
    return {k:copy.deepcopy(d[k]) for k in FIELDS if k in d}

def track(old,d):
    if d.pop('_history_navigation',False):return
    if snapshot(old)==snapshot(d):return
    d['undo_states']=(old.get('undo_states',[])+[{'serial':old['serial'],'created':old['updated'],'state':snapshot(old)}])[-25:]
    d['redo_states']=[]

def navigate(d,direction):
    from tool_store import Conflict,now
    src='undo_states' if direction=='undo' else 'redo_states'
    dst='redo_states' if direction=='undo' else 'undo_states'
    if not d.get(src):raise Conflict('No saved workspace change to '+direction)
    entry=d[src].pop()
    d.setdefault(dst,[]).append({'serial':d['serial'],'created':now(),'state':snapshot(d)})
    for k in FIELDS:d.pop(k,None)
    d.update(copy.deepcopy(entry['state']))
    d.pop('clearance_check',None);d.pop('edit_plan',None)
    d['_history_navigation']=True

def settings(value):
    from tool_store import IntegrityError
    if not isinstance(value,dict) or len(json.dumps(value))>8000:raise IntegrityError('Invalid viewer settings')
    allowed={'view-angle','target-visible','hanger-visible','holder-gizmo-space','holder-lock-view','holder-gizmo-snap','holder-gizmo-step','holder-gizmo-angle','selection-mode'}
    clean={}
    for k,v in value.items():
        if k not in allowed:continue
        if not isinstance(v,(str,bool,int,float)) or (isinstance(v,float) and not math.isfinite(v)):raise IntegrityError('Invalid viewer setting')
        if isinstance(v,str) and len(v)>80:raise IntegrityError('Invalid viewer setting')
        clean[k]=v
    return clean

def ai_configured():
    from tool_store import ROOT
    return (ROOT/'work/phase3-private/openai-key.dpapi').is_file()

def preflight(s,d):
    missing=[];assets={}
    for src in d.get('sources',[]):assets[src.get('asset')]='Source: '+src.get('name','unnamed')
    rev=next((r for r in d.get('revisions',[]) if r['id']==d.get('current')),None)
    for label,r in [('Current model',rev),('Proposal',(d.get('proposal') or {}).get('revision')),('Linked tool',d.get('target_tool'))]:
        for name,h in (r or {}).get('assets',{}).items():assets[h]=label+' / '+name
    for p in d.get('protections',[])+d.get('accepted_corrections',[]):assets[p.get('asset')]='Protected geometry'
    for h,label in assets.items():
        try:
            if not h or not s.asset_path(h).is_file():missing.append(label)
        except Exception:missing.append(label)
    scale=bool((d.get('target_tool') or {}).get('scale_confirmed')) if d.get('target_tool') else bool(d.get('scale'))
    return {'missing_files':missing,'ai_configured':ai_configured(),'scale_confirmed':scale,
            'warnings':([] if scale else ['Scale is unconfirmed; shape work can continue, but fit dimensions are provisional.']),
            'protected_regions':len(d.get('protections',[]))+len(d.get('accepted_corrections',[]))}

def jobs(s,d):
    result=[];seen=set()
    for row in s.db.execute("SELECT payload FROM events WHERE project_id=? AND kind='tool_state' ORDER BY rowid DESC LIMIT 150",(d['id'],)):
        w=json.loads(row[0]).get('work')
        if not w or w['id'] in seen:continue
        seen.add(w['id']);result.append({k:w[k] for k in ['id','kind','status','phase','created','started','finished','error','outcome'] if k in w})
        if len(result)==8:break
    return result

def recovery_points(s,d):
    result=[];last=json.dumps(snapshot(d),sort_keys=True)
    for row in s.db.execute("SELECT payload FROM events WHERE project_id=? AND kind='tool_state' ORDER BY rowid DESC LIMIT 300",(d['id'],)):
        old=json.loads(row[0]);key=json.dumps(snapshot(old),sort_keys=True)
        if key==last:continue
        last=key;result.append({'serial':old['serial'],'created':old['updated'],'model':old.get('current') or 'import preview' if old.get('proposal') else old.get('current') or 'no model'})
        if len(result)==20:break
    return result
