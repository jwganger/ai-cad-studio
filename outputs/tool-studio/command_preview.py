"""Disposable exact CAD previews. Never writes revisions, assets, or history."""
import json,subprocess,sys,tempfile,threading,hashlib,time,copy
from pathlib import Path

_slots=threading.BoundedSemaphore(2)

_cache={}
_cache_lock=threading.Lock()
def cache_key(store,project,revision,operations):
 # These operations modify an existing body; their feature ID is not geometry.
 # New-body previews keep exact IDs and therefore cannot be accidentally reused.
 ops=copy.deepcopy(operations)
 for op in ops:op.pop('component_id',None)
 if ops and ops[-1].get('type') in ('fillet','chamfer'):ops[-1].pop('id',None)
 return (str(store.root.resolve()),project,revision,hashlib.sha256(json.dumps(ops,sort_keys=True,separators=(',',':')).encode()).hexdigest())

def retain(key,tmp):
 with _cache_lock:
  stale=[k for k,(_,created) in _cache.items() if time.monotonic()-created>600 or k==key]
  for k in stale:_cache.pop(k)[0].cleanup()
  while len(_cache)>=6:_cache.pop(next(iter(_cache)))[0].cleanup()
  _cache[key]=(tmp,time.monotonic())

def take_preview(store,project,revision,operations):
 key=cache_key(store,project,revision,operations)
 with _cache_lock:entry=_cache.pop(key,None)
 if entry:
  tmp,created=entry
  if time.monotonic()-created<=600:return tmp
  tmp.cleanup()
 return None

def preview(store,request):
 from tool_store import read,current,IntegrityError,Conflict,canonical
 design=read(store,request['project']);revision=current(design)
 if not revision or design.get('proposal') or request.get('revision')!=design['current']:raise Conflict('The model changed; reopen the command')
 operations=request.get('operations')
 if not isinstance(operations,list) or not 0<=len(operations)<=100 or len(canonical(operations))>100000:raise IntegrityError('Use 0–100 bounded history operations')
 history=revision.get('manual',{});base=history.get('base_asset') if history else revision['assets']['model.step']
 if not operations and not base:return {'revision':design['current'],'view':{'bounds':[-10,-10,0,10,10,20],'faces':[],'bodies':[],'edges':[],'corners':[]}}
 if not _slots.acquire(timeout=.1):raise IntegrityError('Another preview is processing; try again shortly')
 try:
  tmp=tempfile.TemporaryDirectory(prefix='studio-command-preview-')
  try:
   root=Path(tmp.name);recipe={'operations':operations}
   if base:(root/'base.step').write_bytes(store.asset(base));recipe['base_step']=str(root/'base.step')
   (root/'recipe.json').write_text(json.dumps(recipe),encoding='utf-8')
   result=subprocess.run([sys.executable,__file__,str(root/'recipe.json'),str(root/'view.json')],capture_output=True,timeout=60,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
   if result.returncode:raise IntegrityError(result.stderr.decode(errors='replace').strip().splitlines()[-1][:900] if result.stderr else 'Preview could not be built')
   latest=read(store,design['id'])
   if latest['current']!=design['current'] or latest.get('proposal'):raise Conflict('The model changed; reopen the command')
   data={'revision':design['current'],'view':json.loads((root/'view.json').read_text(encoding='utf-8'))}
   reducers=[op for op in operations if op.get('type')=='reducer']
   if reducers:
    from parametric_reducer import evaluate
    data['parameter_values']=evaluate(reducers[0]['parameters'])
   retain(cache_key(store,design['id'],design['current'],operations),tmp)
   return data
  except Exception:
   tmp.cleanup();raise
 finally:_slots.release()

if __name__=='__main__':
 if sys.argv[1]=='--export':
  from manual_geometry import export,publish_geometry
  from OCP.BRepTools import BRepTools
  from OCP.BRep import BRep_Builder
  from OCP.TopoDS import TopoDS_Shape
  root=Path(sys.argv[2]);records=json.loads((root/'solids.json').read_text());bodies={};names={}
  for record in records:
   shape=TopoDS_Shape()
   if not BRepTools.Read_s(shape,str(root/record['file']),BRep_Builder()):raise ValueError('Cached solid could not be read')
   bodies[record['id']]=shape;names[record['id']]=record['name']
  prepared=publish_geometry(bodies,names,sys.argv[3]);export(bodies,names,sys.argv[3],prepared);sys.exit(0)
 from manual_geometry import build_bodies,view,bounds,volume,compound,edges,chain_records
 from OCP.TopExp import TopExp_Explorer
 from OCP.TopAbs import TopAbs_VERTEX
 from OCP.TopoDS import TopoDS
 from OCP.BRep import BRep_Tool
 recipe=json.loads(Path(sys.argv[1]).read_text(encoding='utf-8'));bodies,names=build_bodies(recipe['operations'],recipe.get('base_step'))
 result={'bounds':bounds(compound(bodies.values())),'faces':[],'bodies':[],'edges':[],'corners':[]}
 for ident,shape in bodies.items():
  explorer=TopExp_Explorer(shape,TopAbs_VERTEX);points={}
  while explorer.More():
   point=BRep_Tool.Pnt_s(TopoDS.Vertex_s(explorer.Current()));xyz=[point.X(),point.Y(),point.Z()]
   points.setdefault(tuple(round(value,7) for value in xyz),xyz);explorer.Next()
  result['corners'].extend({'id':ident+':'+str(index),'body':ident,'point':xyz} for index,xyz in enumerate(points.values()))
  result['edges'].extend({**row,'body':ident} for row in chain_records(shape));result['faces'].extend(view(shape,ident));result['bodies'].append({'id':ident,'name':names[ident],'bounds':bounds(shape),'volume':volume(shape)})
 from OCP.BRepTools import BRepTools
 root=Path(sys.argv[2]).parent;records=[]
 for index,(ident,shape) in enumerate(bodies.items()):
  filename='solid-'+str(index)+'.brep'
  if not BRepTools.Write_s(shape,str(root/filename)):raise ValueError('Preview solid could not be retained')
  records.append({'id':ident,'name':names[ident],'file':filename})
 (root/'solids.json').write_text(json.dumps(records))
 Path(sys.argv[2]).write_text(json.dumps(result),encoding='utf-8')
