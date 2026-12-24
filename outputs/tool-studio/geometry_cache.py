"""Disposable exact-solid checkpoints, keyed by resolved history and engine version."""
import hashlib,json,os,tempfile,shutil
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2]/'work'/'cad-solid-cache'

def history_keys(operations,base):
 if os.environ.get('STUDIO_DISABLE_SOLID_CACHE')=='1':return []
 digest=hashlib.sha256()
 import OCP
 digest.update(str(getattr(OCP,'__version__','unknown')).encode())
 for path in sorted(Path(__file__).parent.glob('*.py')):
  digest.update(path.name.encode());digest.update(path.read_bytes())
 if base:digest.update(Path(base).read_bytes())
 keys=[]
 for operation in operations:
  digest.update(json.dumps(operation,sort_keys=True,separators=(',',':'),allow_nan=False).encode());keys.append(digest.hexdigest())
 return keys

def restore(keys):
 from OCP.BinTools import BinTools
 from OCP.BRep import BRep_Builder
 from OCP.TopoDS import TopoDS_Shape
 from OCP.BRepCheck import BRepCheck_Analyzer
 for index in range(len(keys)-1,-1,-1):
  folder=ROOT/keys[index]
  try:
   records=json.loads((folder/'solids.json').read_text());bodies={};names={}
   for i,record in enumerate(records):
    shape=TopoDS_Shape();path=folder/(str(i)+'.brep')
    if hashlib.sha256(path.read_bytes()).hexdigest()!=record['sha256']:raise ValueError('Checkpoint checksum')
    if not BinTools.Read_s(shape,str(path)) or shape.IsNull() or not BRepCheck_Analyzer(shape).IsValid():raise ValueError('Invalid checkpoint')
    bodies[record['id']]=shape;names[record['id']]=record['name']
   if bodies:return index+1,bodies,names
  except (OSError,ValueError,KeyError,TypeError,RuntimeError):continue
 return 0,{},{}

def retain(key,bodies,names):
 if not bodies:return
 from OCP.BinTools import BinTools
 folder=ROOT/key
 if folder.exists():return
 ROOT.mkdir(parents=True,exist_ok=True)
 tmp=Path(tempfile.mkdtemp(prefix='pending-',dir=ROOT))
 try:
  records=[]
  for i,(ident,shape) in enumerate(bodies.items()):
   path=tmp/(str(i)+'.brep')
   if not BinTools.Write_s(shape,str(path)):return
   records.append({'id':ident,'name':names[ident],'sha256':hashlib.sha256(path.read_bytes()).hexdigest()})
  (tmp/'solids.json').write_text(json.dumps(records));tmp.rename(folder)
 except (OSError,ValueError,RuntimeError):pass
 finally:
  if tmp.exists():shutil.rmtree(tmp)
 # Bound disposable cache growth. Never remove project or revision assets.
 folders=sorted((p for p in ROOT.iterdir() if len(p.name)==64 and p.is_dir()),key=lambda p:p.stat().st_mtime)
 for old in folders[:-128]:
  if old.resolve().parent==ROOT.resolve():shutil.rmtree(old,ignore_errors=True)

