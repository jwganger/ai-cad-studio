"""Durable evidence processing. Completed paid steps are reused, never replayed."""
import json,threading,math,re
from pathlib import Path
from phase3_store import CaptureStore,ROOT,canonical,uid,Conflict
from credentials import KEY
import provider,media,visual_measurements
from routing import choose
DATA=ROOT/'work/phase1-live';WORK=ROOT/'work/phase3-jobs'
def store():return CaptureStore(DATA)
def update(ident,status,result=None,error=None):
    s=store()
    try:s.db.execute("UPDATE p3_work SET status=?,result=?,error=? WHERE id=? AND status!='cancelled'",(status,canonical(result) if result else None,error,ident))
    finally:s.close()
def active(ident):
    s=store()
    try:
        r=s.db.execute('SELECT * FROM p3_work WHERE id=?',(ident,)).fetchone()
        if not r or r['status']=='cancelled':raise Conflict('Processing cancelled; recording stays saved')
        return dict(r)
    finally:s.close()
def start(ident):threading.Thread(target=worker,args=(ident,),daemon=True).start()
def worker(ident):
    import diagnostics,time
    started=time.monotonic()
    try:
        row=active(ident);s=store()
        try:
            if s.db.execute("UPDATE p3_work SET status='running' WHERE id=? AND status='queued'",(ident,)).rowcount!=1:return
        finally:s.close()
        d=json.loads(row['input']);pid=row['project_id'];vid=row['version_id']
        if row['kind']=='capture':
            cid=d['capture'];s=store()
            try:
                capture=s.db.execute('SELECT * FROM p3_captures WHERE id=?',(cid,)).fetchone()
                if not capture or capture['project_id']!=pid or capture['version_id']!=vid:raise ValueError('Capture association changed')
                raw=s.asset(capture['asset']);upload=s.upload(cid)
                old_measurements=[r[0] for r in s.db.execute('SELECT id FROM p3_measurements WHERE capture_id=?',(cid,))]
                previous=[dict(r) for r in s.db.execute('SELECT * FROM p3_evidence WHERE capture_id=? ORDER BY created',(cid,))]
            finally:s.close()
            folder=WORK/ident;folder.mkdir(parents=True,exist_ok=True);source=folder/'recording';source.write_bytes(raw)
            if upload['mime'].startswith('image/'):
                from safe_images import decode
                frame=folder/'photo.jpg'
                frame.write_bytes(decode(raw,mime=upload['mime'],operation='capture')[0])
                decoded={'frames':[{'seconds':0,'path':frame}],'audio':None,'duration':0}
            else:decoded=media.extract(source,folder)
            s=store();frames=[]
            try:
                for frame in decoded['frames']:
                    eid=s.evidence(cid,'frame',frame['path'].read_bytes(),frame['seconds']);frames.append({'seconds':frame['seconds'],'evidence':eid})
                if decoded['audio']:s.evidence(cid,'audio',decoded['audio'].read_bytes())
            finally:s.close()
            if not KEY.exists():update(ident,'needs_key',{'capture':cid,'frames':frames,'message':'Recording and frames are safely saved. Connect AI, then choose Process recording.'});return
            active(ident);transcript={'segments':[],'text':''}
            old=next((e for e in previous if e['kind']=='transcript'),None)
            if old:
                s=store()
                try:transcript=json.loads(s.asset(old['asset']))
                finally:s.close()
            elif decoded['audio']:
                choose('transcription',provider.available())
                transcript=provider.transcribe(ident+'-transcript',decoded['audio'],decoded['duration']);s=store()
                try:s.evidence(cid,'transcript',canonical(transcript).encode())
                finally:s.close()
            active(ident)
            targeted=media.measurement_frames(source,folder,transcript.get('segments',[]),decoded['duration']) if decoded['frames'] else []
            if targeted:
                decoded['frames']=targeted;frames=[];s=store()
                try:
                    for frame in targeted:
                        eid=s.evidence(cid,'frame',frame['path'].read_bytes(),frame['seconds']);frames.append({'seconds':frame['seconds'],'evidence':eid})
                finally:s.close()
            aligned=media.align(transcript.get('segments',[]),frames)
            prompt=canonical(visual_measurements.prompt(transcript,frames,upload['kind']))
            route=choose('measurement_vision' if targeted else 'evidence',provider.available())
            answer,receipt=provider.response(ident+'-extract',route['model'],prompt,visual_measurements.SCHEMA,[f['path'].read_bytes() for f in decoded['frames']]);active(ident)
            visual_measurements.check(answer,transcript,frames,decoded['duration'])
            s=store()
            try:
                if s.db.execute('SELECT status FROM p3_work WHERE id=?',(ident,)).fetchone()[0]=='cancelled':raise Conflict('Processing was cancelled')
                s.evidence(cid,'alignment',canonical(aligned).encode());s.evidence(cid,'analysis',canonical(answer).encode());s.evidence(cid,'provider_receipt',canonical(receipt).encode())
                with s.transaction():
                    for m in answer.get('measurements',[]):
                        seconds=m['seconds']
                        if not 0<=seconds<=decoded['duration']:raise ValueError('AI returned an out-of-range measurement timestamp')
                        if m['source']=='spoken' and not any(m['quotation'].strip() and m['quotation'].strip().lower() in seg['text'].lower() and seg['start']-2<=seconds<=seg['end']+2 for seg in transcript.get('segments',[])):raise ValueError('Spoken measurement has no matching transcript evidence')
                        s.measure({'project':pid,'version':vid,'capture':cid,'dimension':m['dimension'],'region':m['region'] or 'unassigned','value_mm':m['value_mm'],'source':m['source'],'seconds':seconds,'note':m['quotation']+' | AI proposed '+m['certainty']+' association at '+str(m['frame_seconds'])+'s: '+m['contacts'],'confirmed':False})
                    s.supersede_unreviewed(cid,ident,old_measurements)
            finally:s.close()
            update(ident,'ready',{'capture':cid,**answer,'frames':frames,'route':route})
        elif row['kind']=='design':
            s=store()
            try:
                s.guard(pid,vid)
                if s.project(pid)['head']!=vid:raise Conflict('Design changed; describe the current version')
                measurements=s.measurements(pid,vid);fingerprint=s.fingerprint(pid,vid)
                state=s.project_state(pid)
                if not state['adopted']:raise Conflict('Accept the disclosed working base before AI design')
                standards=[dict(r) for r in s.db.execute('SELECT b.slot,b.standard_id,b.override_definition,b.override_reason,t.definition FROM version_bindings b JOIN standards t ON t.id=b.standard_id WHERE b.version_id=?',(vid,))]
                failures=[dict(r) for r in s.db.execute("SELECT id,error FROM p2_jobs WHERE project_id=? AND status='failed' AND json_extract(request,'$.base_version')=? ORDER BY created DESC LIMIT 2",(pid,vid))]
                advanced_used=bool(s.db.execute("SELECT 1 FROM events WHERE project_id=? AND version_id=? AND kind='ai_route' AND json_extract(payload,'$.model')='gpt-6-astra'",(pid,vid)).fetchone())
            finally:s.close()
            route=choose('design',provider.available(),len(failures),advanced_used)
            s=store()
            try:s.event(pid,'ai_route',vid,{'work':ident,**route})
            finally:s.close()
            answer,receipt=provider.response(ident+'-design',route['model'],canonical({'request':d['text'],'selection':d.get('selection'),'measurements':measurements,'locked_standards':standards,'existing_operation':state['version']['model']['operations'][0],'previous_failures':failures,'supported_operation':'Positive outward thickening of the entire two upper DCB115 retaining sections, cumulative maximum 4 mm. No protected interface edits. Clarify everything else.'}),provider.DESIGN_SCHEMA)
            active(ident)
            provider.validate(answer,provider.DESIGN_SCHEMA)
            if answer['action']=='clarify':update(ident,'question',answer);return
            from constants import REGION
            if answer['region']!=REGION or not isinstance(answer['delta_mm'],(int,float)) or not math.isfinite(answer['delta_mm']) or answer['delta_mm']<=0:raise ValueError('AI proposed an unsupported geometry operation')
            import server as p2
            s=store()
            try:
                if s.db.execute('SELECT status FROM p3_work WHERE id=?',(ident,)).fetchone()[0]=='cancelled':raise Conflict('Processing was cancelled')
                if fingerprint!=s.fingerprint(pid,vid):raise Conflict('Measurements changed while AI was working')
                request=s.parse_intent(pid,vid,d.get('selection'),f"Make this {answer['delta_mm']} mm thicker outward")
                result=p2.queue_job(s,pid,request);s.db.execute('INSERT INTO p3_guards VALUES(?,?,?,?)',(result['job'],pid,vid,fingerprint))
                s.event(pid,'ai_design_proposed',vid,{'work':ident,'explanation':answer['explanation'],'receipt_asset':s.put(canonical(receipt).encode())})
            finally:s.close()
            update(ident,'ready',{**answer,**result,'route':route})
        else:raise ValueError('Unknown processing operation')
    except Exception as exc:
        diagnostics.event(DATA.parent/'diagnostics','ai',500,started)
        update(ident,'interrupted' if 'reservation' in str(exc).lower() else 'failed',error=str(exc)[:1000])
