"""Open preserved library solids in a persistent, independent Studio editor."""
import json,sys,subprocess,threading
from pathlib import Path
from tool_store import ROOT,create,read,save,uid,now,IntegrityError
_lock=threading.Lock()

def open_design(s,ident):
 from product_library import record,original
 with _lock:
  prior=s.db.execute("SELECT payload FROM events WHERE kind='product_editor' AND json_extract(payload,'$.product')=? ORDER BY rowid DESC LIMIT 1",(ident,)).fetchone()
  if prior:return {'project':read(s,json.loads(prior[0])['project'])['id']}
  row=record(s,ident)
  if row['source_format'].lower() not in ['step','stp']:raise IntegrityError('Open a STEP solid to edit this design')
  raw=original(s,row);out=ROOT/'work/product-editor-imports'/row['source_hash'];out.mkdir(parents=True,exist_ok=True)
  source=out/'source.step';source.write_bytes(raw)
  proc=subprocess.run([sys.executable,str(Path(__file__)),str(source),str(out)],capture_output=True,timeout=180,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
  (out/'worker.log').write_bytes(proc.stdout+proc.stderr)
  if proc.returncode:raise IntegrityError('Could not open editable solid: '+proc.stderr.decode(errors='replace').strip().splitlines()[-1][:400])
  report=json.loads((out/'report.json').read_text());view=json.loads((out/'view.json').read_text())
  assets={name:s.put((out/name).read_bytes()) for name in ['model.step','model.stl','view.json','report.json']}
  assets['recipe.json']=s.put(json.dumps({'operations':[],'source_product':ident}).encode())
  name=Path(row['source_name']).stem;d=create(s,{'name':name})
  rev={'id':uid(),'created':now(),'assets':assets,'base_asset':assets['model.step'],'features':[],'bounds':report['bounds'],'scaled':True,'unknowns':['Physical fit has not been verified.'],'note':'Imported CAD solid. Fusion feature history remains in the preserved Fusion original.','manual':{'version':1,'base_asset':assets['model.step'],'operations':[]},'body_assets':{b['id']:{n:s.put((out/f).read_bytes()) for n,f in b['files'].items()} for b in view['bodies']}}
  d.update(current=rev['id'],revisions=[rev],scale={'factor':1,'units':'mm','origin':'STEP design units'},library_product=ident)
  d['identity']['confirmed']=True
  save(s,d,d['serial']);s.event(d['id'],'product_editor',None,{'product':ident,'project':d['id'],'source_hash':row['source_hash']})
  # Construction work already made in the library follows its design into the editor.
  import construction_store
  refs=construction_store.get(s,'product:'+ident)
  if refs['references']:construction_store.save(s,{**refs,'key':'project:'+d['id'],'version':0})
  return {'project':d['id']}

if __name__=='__main__':
 from manual_geometry import read_step,export
 from OCP.TopExp import TopExp_Explorer
 from OCP.TopAbs import TopAbs_SOLID
 from OCP.BRepCheck import BRepCheck_Analyzer
 shape=read_step(sys.argv[1]);ex=TopExp_Explorer(shape,TopAbs_SOLID);bodies={};names={}
 while ex.More():
  body=ex.Current()
  if not BRepCheck_Analyzer(body).IsValid():raise ValueError('Source solid is invalid')
  key='import-'+str(len(bodies)+1);bodies[key]=body;names[key]='Imported body '+str(len(bodies));ex.Next()
 if not bodies:raise ValueError('This file contains no editable solids')
 export(bodies,names,Path(sys.argv[2]))
