"""Manual feature-history jobs share Studio's immutable revisions and recovery."""
import json,subprocess,sys,threading,copy,time
from pathlib import Path
from tool_store import *

def queue(s,d,a,selection=None):
 if d.get('proposal'):raise Conflict('Keep or reject the current preview first')
 ops=a.get('operations')
 if not isinstance(ops,list) or not 0<=len(ops)<=100 or len(canonical(ops))>100000:raise IntegrityError('Use 1–100 bounded history operations')
 if not ops and not (current(d) or {}).get('manual',{}).get('base_asset'):raise IntegrityError('Remove the final body to clear this design')
 if d.get('locks'):raise IntegrityError('This model has locked features. Remove only the locks you intend to edit before using manual history.')
 from command_preview import take_preview
 cached=take_preview(s,d['id'],d['current'],ops)
 ident=uid();d['work']={'id':ident,'kind':'tool_manual','status':'queued','created':now(),'phase':'Saving calculated preview' if cached else 'Calculating geometry','reused_preview':bool(cached),'error':None,'base':d['current']}
 if selection:d['work']['selection']=selection
 save(s,d,d['serial'])
 threading.Thread(target=worker,args=(s.root,d['id'],ident,ops,cached),daemon=True).start();return d

def worker(root,pid,ident,ops,cached=None):
 s=None
 try:
  s=ReleaseStore(root);d=read(s,pid);d['work'].update(status='running',started=now());save(s,d,d['serial']);serial=d['serial'];rev=current(d)
  history=rev.get('manual',{}) if rev else {};base=history.get('base_asset') if history else rev['assets']['model.step'] if rev else None
  out=ROOT/'work/manual-jobs'/ident;out.mkdir(parents=True,exist_ok=True);recipe={'operations':ops}
  if base:(out/'base.step').write_bytes(s.asset(base));recipe['base_step']=str(out/'base.step')
  if d['work'].get('selection'):
   # The preview shows the resulting solid directly. A compound-vs-compound
   # cosmetic subtraction can cost more than the actual edit on split inserts.
   recipe['direct_preview']=True
  if rev and not recipe.get('direct_preview'):(out/'before.step').write_bytes(s.asset(rev['assets']['model.step']));recipe['before_step']=str(out/'before.step')
  (out/'recipe.json').write_text(canonical(recipe));s.close();s=None
  command=([sys.executable,str(Path(__file__).with_name('command_preview.py')),'--export',cached.name,str(out)] if cached else [sys.executable,str(Path(__file__).with_name('manual_geometry.py')),str(out/'recipe.json'),str(out)])
  with (out/'worker.log').open('wb') as log:
   proc=subprocess.Popen(command,stdout=log,stderr=subprocess.STDOUT,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
   started=time.monotonic();published=False;last_output=started;outputs_seen=set()
   try:
    while proc.poll() is None:
     files={p.name for p in out.glob('*') if p.suffix in ('.stl','.step','.json')}
     if files!=outputs_seen:last_output=time.monotonic();outputs_seen=files
     if time.monotonic()-last_output>180 or time.monotonic()-started>600:
      raise TimeoutError('CAD calculation timed out while building or validating exports')
     if not published and (out/'progress_view.json').exists():
      s=ReleaseStore(root);fresh=read(s,pid)
      if fresh['serial']!=serial or fresh['work']['id']!=ident:raise Conflict('Project changed while calculating')
      fresh['work'].update(visual_preview=s.put((out/'progress_view.json').read_bytes()),phase='Geometry ready; preparing and checking exports')
      save(s,fresh,serial);d=fresh;serial=d['serial'];s.close();s=None;published=True
     time.sleep(.05)
   finally:
    if proc.poll() is None:proc.kill();proc.wait()
  if proc.returncode:
   error=(out/'worker.log').read_text(errors='replace').strip().splitlines()
   raise IntegrityError(error[-1][:900] if error else 'CAD worker failed')
  s=ReleaseStore(root);fresh=read(s,pid)
  if fresh['serial']!=serial:raise Conflict('Project changed while rebuilding; result retained but not applied')
  assets={n:s.put((out/n).read_bytes()) for n in ['model.step','model.stl','view.json','report.json','recipe.json']};report=json.loads((out/'report.json').read_text())
  revision={'id':uid(),'created':now(),'assets':assets,'base_asset':assets['model.step'],'features':[],'bounds':report['bounds'],'scaled':bool(not base or rev.get('scaled')),'unknowns':['Physical fit and load capacity are untested.'],'note':str(len(ops))+' manual CAD history steps; '+str(report['bodies'])+' bodies.','manual':{'version':1,'base_asset':base,'operations':copy.deepcopy(ops)}}
  proposal={'kind':'manual','base':d['current'],'revision':revision,'scale':d.get('scale') or ({'factor':1,'units':'mm','origin':'Dimensioned manual CAD'} if not base else None)}
  view=json.loads((out/'view.json').read_text());revision['body_assets']={body['id']:{name:s.put((out/file).read_bytes()) for name,file in body['files'].items()} for body in view['bodies']}
  from design_review import changes, measure_checks
  from manual_geometry import check_protected, read_step
  previous=json.loads(s.asset(rev['assets']['view.json'])) if rev and rev['assets'].get('view.json') else {}
  summary=changes(previous,view)
  checks=d.get('design_checks',{})
  bodies={b['id']:read_step(out/b['files']['model.step']) for b in view['bodies'] if any(c.get('body')==b['id'] for c in checks.values())}
  def reference(asset):
   path=out/'check-reference.step';path.write_bytes(s.asset(asset));return read_step(path)
  summary['checks']=measure_checks(checks,view,bodies,reference)
  summary.update(revision_id=revision['id'], base_id=d['current'])
  revision['edit_report']=summary
  check_protected(s,d,proposal);d['proposal']=proposal;d['work'].pop('visual_preview',None);d['work'].update(status='ready',finished=now(),phase='Preview ready',outcome='Manual CAD preview ready',error=None);save(s,d,serial)
 except Exception as exc:
  if s is None:s=ReleaseStore(root)
  fresh=read(s,pid)
  if (fresh.get('work') or {}).get('id')==ident:
   fresh['work'].pop('visual_preview',None)
   fresh['work'].update(status='failed',finished=now(),error=str(exc)[:1200]);save(s,fresh,fresh['serial'])
 finally:
  if cached:cached.cleanup()
  if s:s.close()
