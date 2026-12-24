"""Python 3.12+ recovery. Writes only to a new folder and verifies every selected file."""
import argparse,hashlib,json,sqlite3,re,zipfile,os
from contextlib import closing
from pathlib import Path
def restore(index,destination=None,prefix=''):
 data=json.loads(index.read_bytes())
 root=index.parent.parent if index.parent.name=='History' else index.parent
 byzip={}
 for name,(size,mtime,h,bundle) in data['files'].items():
  if not name.startswith(prefix):continue
  if any(part in ('','.','..') or ':' in part or '\\' in part or part.endswith((' ','.')) or Path(part).is_reserved() for part in name.split('/')):raise ValueError('Unsafe path')
  if not re.fullmatch('[a-f0-9]{64}[.]zip',bundle):raise ValueError('Invalid bundle')
  byzip.setdefault(bundle,[]).append((name,size,mtime,h))
 if not byzip:raise ValueError('No matching files')
 if destination:destination.mkdir(parents=True,exist_ok=False)
 n=0
 for bundle,entries in byzip.items():
  path=root/'Bundles'/bundle
  with path.open('rb') as f:
   if hashlib.file_digest(f,'sha256').hexdigest()!=bundle[:-4]:raise IOError('Checksum mismatch '+bundle)
  with zipfile.ZipFile(path) as z:
   for name,size,mtime,h in entries:
    if z.getinfo(name).file_size!=size:raise IOError(name)
    if destination:
     out=destination/name
     if not out.resolve().is_relative_to(destination.resolve()):raise ValueError(name)
     out.parent.mkdir(exist_ok=True,parents=True)
     with z.open(name) as src,out.open('xb') as dst:
      digest=hashlib.sha256()
      for chunk in iter(lambda:src.read(1048576),b''):
       dst.write(chunk)
       digest.update(chunk)
     os.utime(out,ns=(mtime,mtime))
    else:
     with z.open(name) as src:digest=hashlib.file_digest(src,'sha256')
    if digest.hexdigest()!=h:raise IOError(name)
    n+=1
 if destination and data['kind']=='CAD' and (not prefix or prefix=='work/phase1-live/'):
  live=destination/'work/phase1-live'
  with closing(sqlite3.connect((live/'record.sqlite').resolve().as_uri()+'?mode=ro&immutable=1',uri=True)) as db:
   if db.execute('pragma integrity_check').fetchone()!=('ok',):raise IOError('Studio database')
   rows=list(db.execute('select hash,size from assets'))
   for h,size in rows:
    asset=live/'assets'/h[:2]/h
    if not re.fullmatch('[a-f0-9]{64}',h) or asset.stat().st_size!=size:raise IOError('Asset missing')
    with asset.open('rb') as f:
     if hashlib.file_digest(f,'sha256').hexdigest()!=h:raise IOError('Asset hash')
   print('Studio database passed with',len(rows),'linked assets')
 print(data['kind'],n,'files verified',data['created'])
if __name__=='__main__':
 parser=argparse.ArgumentParser()
 parser.add_argument('index',type=Path)
 parser.add_argument('destination',type=Path,nargs='?',help='New directory. Omit to verify only.')
 parser.add_argument('--prefix',default='')
 args=parser.parse_args()
 restore(args.index,args.destination,args.prefix)

