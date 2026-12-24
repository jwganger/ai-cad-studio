"""Read-only browsing of preserved design originals. Preview cache is disposable."""
import hashlib,io,json,os,subprocess,sys,threading,zipfile
from pathlib import Path,PureWindowsPath
from tool_store import ROOT,IntegrityError,all_tools
from product_folders import file_folder

FORMATS={'stl','step','stp','3mf','f3d','f3z'}
CACHE=ROOT/'work/product-previews-v1'
FUSION=ROOT/'design-library/fusion-3d-printing'
_lock=threading.Lock()
_running=set()
_slots=threading.BoundedSemaphore(2)

def catalog(s):
 items=[]
 manifest=fusion_manifest()
 for r in manifest.get('designs',[]):
  items.append({'id':fusion_id(r),'name':r['name'],'format':'step' if r.get('step') else r['format'],'folder':['3d Printing']+r['folder'],'kind':'original','version':r['version'],'status':r['status'],'source_state':r.get('source_state'),'native_format':Path(r['archive']).suffix[1:] if r.get('archive') else None})
 for t in all_tools(s):items.append({'id':'project:'+t['id'],'name':t['name'],'format':'studio','folder':t['folder'] or ['Studio projects'],'folder_saved':bool(t['folder']),'kind':'project','project':t['id']})
 return {'folder_save':True,'items':items,'folders':[[collection]+p for collection in ['3d Printing'] for p in manifest.get('folders',[])],'copy_status':manifest.get('status'),'source_note':'Fusion CAD design copies in their original folders, plus editable Studio projects. Printing exports are excluded.'}

def fusion_manifest():
 path=FUSION/'manifest.json'
 return json.loads(path.read_text(encoding='utf-8')) if path.exists() else {}

def fusion_id(row):return 'fusion:'+hashlib.sha256(row['id'].encode()).hexdigest()[:24]

def fusion_path(name):
 path=(FUSION/name).resolve()
 if not path.is_relative_to(FUSION.resolve()):raise IntegrityError('Invalid design path')
 return path

def record(s,ident):
 if ident.startswith('fusion:'):
  r=next((r for r in fusion_manifest().get('designs',[]) if fusion_id(r)==ident),None)
  if not r:raise IntegrityError('Unknown product')
  if not r.get('step'):raise IntegrityError('This design has not been copied yet ('+r['status']+').')
  return {'id':ident,'source_format':'step','source_hash':r['step_sha256'],'source_name':r['name']+'.step','path':r['step'],'thumbnail':r.get('thumbnail'),'archive':r.get('archive'),'archive_sha256':r.get('archive_sha256')}
 row=s.db.execute('SELECT * FROM library WHERE id=?',(ident,)).fetchone()
 if not row or row['source_format'].lower() not in FORMATS:raise IntegrityError('Unknown product')
 return dict(row)

def original(s,row):
 raw=fusion_path(row['path']).read_bytes() if row.get('path') else s.asset(row['source_hash'])
 if hashlib.sha256(raw).hexdigest()!=row['source_hash']:raise IntegrityError('Design copy checksum failed')
 return raw

def archive(s,ident):
 row=record(s,ident)
 if not row.get('archive'):raise IntegrityError('No separate Fusion archive for this design')
 raw=fusion_path(row['archive']).read_bytes()
 if hashlib.sha256(raw).hexdigest()!=row['archive_sha256']:raise IntegrityError('Fusion archive checksum failed')
 return raw

def preview(s,ident):
 row=record(s,ident);key=row['source_hash'];folder=CACHE/key
 if (folder/'view.json').exists():return json.loads((folder/'view.json').read_text())
 if (folder/'error.json').exists():return json.loads((folder/'error.json').read_text())
 with _lock:
  if key not in _running and len(_running)<8:
   raw=original(s,row);folder.mkdir(parents=True,exist_ok=True)
   source=folder/('source.'+row['source_format'].lower());source.write_bytes(raw)
   _running.add(key)
   threading.Thread(target=_worker,args=(key,source,folder),daemon=True).start()
 return {'status':'loading'}

def _worker(key,source,folder):
 try:
  with _slots:
   run=subprocess.Popen([sys.executable,str(Path(__file__)),str(source),str(folder)],stdout=subprocess.PIPE,stderr=subprocess.PIPE,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
   try:_,stderr=run.communicate(timeout=120)
   except subprocess.TimeoutExpired:
    if os.name=='nt':subprocess.run(['taskkill','/PID',str(run.pid),'/T','/F'],capture_output=True,creationflags=subprocess.CREATE_NO_WINDOW)
    else:run.kill()
    run.communicate();raise ValueError('Preview conversion exceeded two minutes')
   if run.returncode:raise ValueError((stderr.decode(errors='replace').strip().splitlines() or ['Preview conversion failed'])[-1][:250])
 except Exception as e:
  (folder/'error.json').write_text(json.dumps({'status':'unavailable','message':'Preview unavailable. The original file is preserved.','detail':str(e)}))
 finally:
  with _lock:_running.discard(key)

def thumbnail(s,ident):
 row=record(s,ident);folder=CACHE/row['source_hash'];thumb=folder/'thumbnail.png'
 if row.get('thumbnail') and fusion_path(row['thumbnail']).is_file():return fusion_path(row['thumbnail']).read_bytes()
 if thumb.exists():return thumb.read_bytes()
 preview(s,ident)
 return None

def step_mesh(source):
 # Browsing needs triangles only, not the editor's per-face analytic signatures.
 import trimesh
 from manual_geometry import read_step
 from OCP.BRepMesh import BRepMesh_IncrementalMesh
 from OCP.TopExp import TopExp_Explorer
 from OCP.TopAbs import TopAbs_FACE,TopAbs_REVERSED
 from OCP.TopoDS import TopoDS
 from OCP.TopLoc import TopLoc_Location
 from OCP.BRep import BRep_Tool
 shape=read_step(source);BRepMesh_IncrementalMesh(shape,.08,False,.15,False)
 explorer=TopExp_Explorer(shape,TopAbs_FACE);vertices=[];triangles=[]
 while explorer.More():
  face=TopoDS.Face_s(explorer.Current());loc=TopLoc_Location();tri=BRep_Tool.Triangulation_s(face,loc)
  if tri is None:raise ValueError('A surface could not be triangulated')
  offset=len(vertices)
  for i in range(1,tri.NbNodes()+1):
   p=tri.Node(i).Transformed(loc.Transformation());vertices.append([p.X(),p.Y(),p.Z()])
  for i in range(1,tri.NbTriangles()+1):
   ids=[offset+j-1 for j in tri.Triangle(i).Get()];triangles.append(ids[::-1] if face.Orientation()==TopAbs_REVERSED else ids)
  if len(triangles)>1_000_000:raise ValueError('Preview exceeds one million triangles')
  explorer.Next()
 return trimesh.Trimesh(vertices=vertices,faces=triangles,process=False)

def generate(source,folder):
 import numpy as np
 import trimesh
 from PIL import Image,ImageDraw
 ext=source.suffix.lower()
 if ext in ['.f3d','.f3z']:
  with zipfile.ZipFile(source) as z:
   candidates=[x for x in z.infolist() if x.filename.lower().endswith('.png') and x.file_size<8_000_000 and ('thumb' in x.filename.lower() or 'preview' in x.filename.lower())]
   if candidates:
    from safe_images import decode
    (folder/'thumbnail.png').write_bytes(decode(z.read(candidates[0]),mime='image/png',operation='thumbnail')[0])
  data={'status':'archive','message':'Fusion original saved. A STEP export is needed to display this design in Studio.'}
 else:
  if ext in ['.step','.stp']:
   mesh=step_mesh(source)
  else:
   loaded=trimesh.load(source,force='scene',process=False)
   mesh=loaded.to_geometry() if hasattr(loaded,'to_geometry') else loaded.dump(concatenate=True)
  if not len(mesh.faces) or not np.isfinite(mesh.vertices).all():raise ValueError('No valid display geometry')
  if len(mesh.faces)>1_000_000:raise ValueError('Preview exceeds one million triangles')
  data={'status':'ready','bounds':mesh.bounds.reshape(-1).tolist(),'positions':mesh.vertices.tolist(),'triangles':mesh.faces.tolist(),'format':ext[1:]}
  verts=mesh.vertices-mesh.bounds.mean(axis=0);basis=np.array([[.707,-.707,0],[-.408,-.408,.816],[.577,.577,.577]])
  projected=verts@basis.T;extent=np.ptp(projected[:,:2],axis=0);scale=min(210/max(extent[0],.001),145/max(extent[1],.001));xy=projected[:,:2]*scale;xy[:,1]*=-1;xy+=np.array([120,90])
  im=Image.new('RGB',(240,180),'#eef2f6');draw=ImageDraw.Draw(im)
  # Bounded thumbnail rendering. The interactive view retains every triangle.
  faces=mesh.faces;normals=mesh.face_normals
  order=np.argsort(projected[faces,2].mean(axis=1));stride=max(1,len(order)//25000)
  for index in order[::stride]:
   normal=normals[index];shade=int(125+70*abs(float(normal@np.array([.3,-.4,.866]))));draw.polygon([tuple(p) for p in xy[faces[index]]],fill=(shade-30,shade-10,shade))
  im.save(folder/'thumbnail.png')
 temp=folder/'view.tmp';temp.write_text(json.dumps(data,separators=(',',':')));temp.replace(folder/'view.json')

if __name__=='__main__':generate(Path(sys.argv[1]),Path(sys.argv[2]))
