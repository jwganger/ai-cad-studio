import os,sys,hashlib,sqlite3,zipfile,json,re,shutil,tempfile,time,datetime,msvcrt
from pathlib import Path
home=Path.home()
base=home/'Documents/Codex'
cad=base/'2026-09-15/AI CAD Studio'
inv=base/'2026-05-10/i-have-designed-an-inventory-system'
guard=base/'AI-CAD-Studio-Builds'
drive=Path(os.environ['OneDriveConsumer'])
target=drive/cad.name
other=drive/'Codex Chat Backups'
skip=set('secrets private .secrets .env auth-state node_modules .next .git .venv venv __pycache__ kernel78 kernel8 .vercel .codex-runtime .pytest_cache .cache .npm .ssh .aws .azure .gnupg .auth .turbo .playwright .browser cloud-private audit-deps studio-geometry-deps cad-solid-cache phase1-backups phase1-cloud-download phase2-cloud-download chrome-profile user-data browser-profile home-test-hnm88dgi site-packages .mypy_cache .ruff_cache .terraform playwright-report test-results .vite .parcel-cache .idea .vscode'.split())
deny=re.compile(r'(^\.env($|\.)|^\.npmrc|^\.netrc|\.dpapi|\.pem$|\.key$|\.pfx$|\.p12$|\.jks$|\.kdbx$|\.ovpn$|\.log(\.|$)|\.py[co]$|\.tmp$|\.part$|\.crdownload$|\.tsbuildinfo$|\.lnk$|^id_(rsa|ed25519)|(^|[-_. ])(passwords?|secrets?|tokens?|cookies?|credentials?|auth[-_]?state|storage[-_]?state|private[-_]?key|session[-_]?state)([-_. ]|$)|^login data|^web data|^local state|^history$|^preferences$|^singleton|^thumbs.db|^desktop.ini|\.sqlite\d?($|-)|\.db($|-)|\.wal$|\.lock$)',re.I)
def walk(root,kind):
 with os.scandir(root) as it:
  for e in it:
   if e.is_symlink() or e.is_junction():continue
   name=e.name.lower()
   p=Path(e.path)
   if e.is_dir():
    if re.search(r'(?:chrome|edge|browser|firefox|playwright).*profile|cookiecopy|^\.pwtemp|^tmp-net|^\.auth|^\.credentials|^\.secrets|^\.private|^\.codex$|^\.config$|^\.ssh$|^\.wrangler|^\.supabase|^\.local$|^\.venv|^\.npm$|^\.nuget$|^\.pnpm|^sitebundle',name):continue
    if name in skip or name.startswith(('home-test-','cad-rename-','excluded-handoff','excluded-onedrive')):continue
    if p.parent==cad/'work' and (name in ('backups','video-final-backups','device-evidence-backups') or 'restored-' in name or 'cloud-extract-' in name or re.match(r'phase[1-5]-.*(backup|restor|tests?-|hardening-|invalid-media|lost-ledger|cloud-download)',name)):continue
    if p in (inv/'artifacts/backups',inv/'releases',guard/'versions',guard/'state',guard/'installation-originals',guard/'inbox'):continue
    if kind=='Chats' and p in (cad,inv,guard,base/'AI-CAD-Studio-Slicer-Lab'):continue
    if (p/'pyvenv.cfg').is_file():continue
    yield from walk(p,kind)
   elif e.is_file():
    if kind!='CAD' and re.search(r'(?:apikey|api-key|auth|passw|login|credential|cookie|secret|token|sign-?in|2fa|oauth|connection|keychain|payment|sign-?up|smtp|private|session).*(?:\.png|\.jpg|\.jpeg|\.webp|\.har|\.bin|\.json|\.txt|\.html|\.csv|\.zip)$',name):continue
    if name.endswith(('.har','.dmp','.bak','.db3','.pcap','.dat','.exe','.dll','.zip.001','.tgz','.tar.gz')):continue
    if kind=='Chats' and ('2026-05-30' in p.parts or '9400150105797081200454' in p.parts) and p.suffix.lower() in ('.png','.jpg','.bin','.zip','.html') and 'outputs' not in p.parts:continue
    if deny.search(name) and name not in ('yarn.lock','poetry.lock','cargo.lock','uv.lock','composer.lock','pipfile.lock') and p.suffix.lower() not in ('.py','.js','.ts','.tsx','.css','.html','.md','.ps1','.example'):continue
    if name in ('history.jsonl','chat-history.jsonl','sessions.jsonl') or name.startswith('phase1-backup-job') or name.startswith('onedrive-status'):continue
    yield p,e.stat()

from contextlib import closing
import traceback
def package_list():
 import importlib.metadata as md
 return ('\n'.join(sorted({d.name+'=='+d.version for d in md.distributions() if d.name}))+ '\n').encode()
def redact(m):
 value=m[0]
 if value.lower().startswith(b'postgres'):
  return value.split(b'://')[0]+b'://REDACTED:REDACTED@'
 if b'PRIVATE KEY' in value:raise ValueError('private key')
 if b'"' in value or b"'" in value:
  i=max(value.rfind(b'"'),value.rfind(b"'"))
  return value[:i+1]+b'REDACTED'
 return b'REDACTED'

stamp=datetime.datetime.now(datetime.timezone.utc).strftime('%Y%m%dT%H%M%S%fZ')
state=guard/'state/onedrive'
secret=re.compile(rb"""(?i)(?:-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----|gh[pousr]_[\da-zA-Z]{32,}|sk-(?:proj-)?[\w-]{36,}|AKIA[A-Z0-9]{16}|postgres(?:ql)?://[^\s:/]+:[^\s@]{5,}@|(?:authorization["']?\s*[:=]\s*["']?bearer\s+|(?:client_secret|service_role_key|api[_-]?key|access_token|refresh_token|password|auth_token|api_secret)["']?\s*[:=]\s*["'])[A-Za-z0-9+/_.=-]{18,})""")
def digest(p):
 with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def put(p,data):
 if p.exists() and p.read_bytes()==data:return
 p.parent.mkdir(exist_ok=True,parents=True)
 with tempfile.NamedTemporaryFile(dir=state,delete=False) as f:f.write(data)
 os.replace(f.name,p)
def dump(obj):
 return json.dumps(obj,indent=1,ensure_ascii=False).encode()
def statkey(s):return [s.st_size,s.st_mtime_ns]
def database(tmp):
 origin=cad/'work/phase1-live/record.sqlite'
 dest=tmp/'record.sqlite'
 with closing(sqlite3.connect(origin.as_uri()+'?mode=ro',uri=True)) as src, closing(sqlite3.connect(dest)) as db:
  src.backup(db,pages=2048)
  if db.execute('pragma integrity_check').fetchone()!=('ok',):raise IOError('Studio database integrity')
  assets=dict(db.execute('select hash,size from assets'))
 return dest,assets
def sources(kind):
 roots={'CAD':cad,'Inventory':inv,'Chats':base,'Slicer Lab':base/'AI-CAD-Studio-Slicer-Lab','Studio Tools':guard}
 root=roots[kind]
 for p,s in walk(root,kind):yield p,s,p.relative_to(root).as_posix()
 if kind=='Studio Tools':
  for d in (home/'.codex/skills').glob('ai-cad-studio-*'):
   for p,s in walk(d,kind):yield p,s,'Chat instructions/'+p.relative_to(home/'.codex').as_posix()
  for name in ['AGENTS.md']:
   p=home/'.codex'/name
   yield p,p.stat(),'Chat instructions/'+name
 if kind=='Chats':
  for d in [home/'.codex/visualizations',home/'.codex/generated_images']:
   if d.is_dir():
    for p,s in walk(d,kind):yield p,s,'Chat media/'+p.relative_to(home/'.codex').as_posix()
def run(kind,dest,tmp,full):
 dest.mkdir(parents=True,exist_ok=True)
 (dest/'Bundles').mkdir(exist_ok=True)
 idx=dest/'Latest.json'
 old=json.loads(idx.read_bytes()) if idx.exists() else {'files':{},'bundles':{}}
 valid=set()
 for name,(size,h) in old['bundles'].items():
  if not re.fullmatch(r'[a-f0-9]{64}\.zip',name):raise ValueError('Invalid archive name')
  archive=dest/'Bundles'/name
  if archive.is_file() and archive.stat().st_size==size and (not full or digest(archive)==h):valid.add(name)
 items={}
 pending=[]
 blocked=[]
 sanitized={}

 if kind=='CAD':
  db,assets=database(tmp)
  h=digest(db)
  key='work/phase1-live/record.sqlite'
  prev=old['files'].get(key)
  if prev and prev[2]==h and prev[3] in valid:items[key]=prev
  else:pending.append((db,key,statkey(db.stat())))
 for p,s,rel in sources(kind):
  previous=old['files'].get(rel)
  k=statkey(s)
  if previous and rel not in old.get('redacted',{}) and k==previous[:2] and previous[3] in valid and (not full or digest(p)==previous[2]):
   items[rel]=previous
   continue
  if p.suffix.lower() in ('.json','.jsonl','.toml','.py','.js','.ts','.mjs','.cjs','.md','.csv','.txt','.ps1','.yaml','.yml','.xml','.html','.bat','.sql','.ini','.config','.tsx','.jsx','.sh','.http','.graphql','.ipynb','.tf','.cs','.properties'):
   with p.open('rb') as f:
    tail=b''
    for block in iter(lambda:f.read(1048576),b''):
     if secret.search(tail+block):
      raw=p.read_bytes()
      try:
       safe=secret.sub(redact,raw)
      except ValueError:
       blocked.append(rel)
       break
      temp=tmp/hashlib.sha256(rel.encode()).hexdigest()
      temp.write_bytes(safe)
      os.utime(temp,ns=(k[1],k[1]))
      sanitized[rel]=hashlib.sha256(raw).hexdigest()
      if previous and previous[2]==digest(temp) and previous[3] in valid:
       items[rel]=previous
      else:pending.append((temp,rel,statkey(temp.stat())))
      break
     tail=block[-512:]
    else:
     pending.append((p,rel,k))
  else:pending.append((p,rel,k))
 put(state/(kind+'-excluded.json'),dump(blocked))
 bundles=dict(old['bundles'])
 count=len(pending)
 pending.sort(key=lambda x:x[1],reverse=True)
 while pending:
  path=tmp/'bundle.zip'
  group={}
  with zipfile.ZipFile(path,'w',compression=zipfile.ZIP_DEFLATED,compresslevel=1) as z:
   while pending and z.fp.tell()<384*1024**2:
    p,rel,k=pending.pop()
    h=hashlib.sha256()
    with p.open('rb') as src,z.open(rel,'w',force_zip64=True) as out:
     for block in iter(lambda:src.read(1048576),b''):
      h.update(block)
      out.write(block)
    if statkey(p.stat())!=k:raise IOError('File changed during backup '+rel)
    group[rel]=k+[h.hexdigest()]
  h=digest(path)
  name=h+'.zip'
  archive=dest/'Bundles'/name
  with zipfile.ZipFile(path) as z:
   if z.testzip() is not None:raise IOError('ZIP integrity')
  os.replace(path,archive)
  if digest(archive)!=h:raise IOError('OneDrive staging checksum')
  bundles[name]=[archive.stat().st_size,h]
  for key,v in group.items():items[key]=v+[name]
  print(kind,len(items),'files processed',flush=True)
 if kind=='CAD':
  for h,size in assets.items():
   a=items.get('work/phase1-live/assets/'+h[:2]+'/'+h)
   if not a or a[0]!=size or a[2]!=h:raise IOError('Missing or corrupt Studio asset '+h)
 if not items and kind!='Chats':raise IOError('Empty source '+kind)
 active={v[3] for v in items.values()}
 if items!=old['files'] or sanitized!=old.get('redacted',{}) or not idx.exists():
  manifest=dump(dict(created=stamp,kind=kind,redacted=sanitized,files=items,bundles={n:bundles[n] for n in sorted(active)}))
  put(dest/'History'/(stamp+'.json'),manifest)
  put(idx,manifest)
 return dict(files=len(items),bytes=sum(v[0] for v in items.values()),written=count,excluded_sensitive=len(blocked),redacted=len(sanitized),bundles=len(active))
def source_zip():
 """Build a browsable source ZIP exclusively from already screened bundles."""
 import io
 folder=target/'Studio'
 view=target/'CAD source.zip'
 files=json.loads((folder/'Latest.json').read_bytes())['files']
 names={k:v for k,v in files.items() if ('/' not in k or k.startswith(('outputs/','studio-slicer/','work/'))) and
        Path(k).suffix.lower() in ('.py','.html','.js','.ts','.mjs','.cjs','.css','.md','.ps1','.cmd','.bat','.toml','.sql','.yaml','.yml','.sh','.tsx','.jsx','.vbs') or
        Path(k).name in ('package.json','package-lock.json','requirements.txt','shop-profile.json')}
 fingerprint=hashlib.sha256(dump(sorted((k,v[2]) for k,v in names.items()))).hexdigest().encode()
 flag=state/'source-fingerprint'
 if view.is_file() and flag.is_file() and flag.read_bytes()==fingerprint+digest(view).encode():return
 stream=io.BytesIO()
 with zipfile.ZipFile(stream,'w',compression=zipfile.ZIP_DEFLATED,compresslevel=1) as z:
  for b in sorted({v[3] for v in names.values()}):
   with zipfile.ZipFile(folder/'Bundles'/b) as src:
    for k,v in names.items():
     if v[3]!=b:continue
     raw=src.read(k)
     if hashlib.sha256(raw).hexdigest()!=v[2]:raise IOError('Source checksum '+k)
     z.writestr(k,raw)
 put(view,stream.getvalue())
 put(flag,fingerprint+digest(view).encode())

import ctypes as c,collections
from pathlib import Path
k=c.windll.kernel32
k.CreateFileW.restype=c.c_void_p
k.CloseHandle.argtypes=[c.c_void_p]
cf=c.windll.cldapi.CfGetPlaceholderInfo
cf.argtypes=[c.c_void_p,c.c_int,c.c_void_p,c.c_ulong,c.c_void_p]
def client_state(p):
 h=k.CreateFileW(str(p),128,7,None,3,0x00200000,None)
 if h==c.c_void_p(-1).value:raise OSError(str(p))
 try:
  buf=(c.c_ulong*2048)()
  result=cf(h,0,buf,c.sizeof(buf),None)
  return buf[1] if not result else hex(result&0xffffffff)
 finally:k.CloseHandle(h)

def sync_report():
 # Windows CF_PLACEHOLDER_BASIC_INFO.InSyncState. Never use this as a remote restore test.
 counts=collections.Counter()
 for root in (target,other):
  for p in root.rglob('*'):
   if not p.is_file() or p.name=='Backup status.json' or 'Deliverables' in p.relative_to(root).parts:continue
   try:counts['in_sync' if client_state(p)==1 else 'pending_or_unknown']+=1
   except OSError:counts['pending_or_unknown']+=1
 return dict(counts)
def main():
 state.mkdir(parents=True,exist_ok=True)
 if not drive.is_dir() or drive.resolve().is_relative_to(base.resolve()):raise OSError('OneDrive unavailable')
 with (state/'run.lock').open('a+b') as lock, tempfile.TemporaryDirectory(dir=state) as td:
  lock.seek(0)
  try:msvcrt.locking(lock.fileno(),msvcrt.LK_NBLCK,1)
  except OSError:return 2
  for d in (target,other):
   put(d/'START HERE.txt',Path(__file__).with_name('ONEDRIVE-RECOVERY.md').read_bytes())
  status={'started':stamp,'local_verified':False,'cloud_verified':False,'results':{},'errors':[]}
  put(state/'status.json',dump(status))
  for kind,dest in [('Studio Tools',target/'Studio Tools'),('Inventory',other/'Inventory'),('Chats',other/'Chats'),('Slicer Lab',other/'Slicer Lab'),('CAD',target/'Studio')]:
   try:
    status['results'][kind]=run(kind,dest,Path(td),'--full' in sys.argv or not (state/('checked-'+str(datetime.date.today()))).exists())
   except Exception:
    traceback.print_exc()
    status['errors'].append(kind)
   put(state/'status.json',dump(status))
  for d in (target,other):
   put(d/'restore_onedrive.py',Path(__file__).with_name('restore_onedrive.py').read_bytes())
  put(target/'Studio Tools'/'python-packages.txt',package_list())
  if 'CAD' in status['results']:source_zip()
  if not status['errors'] and (drive/'AI CAD Studio Recovery/Recovery.json').is_file():
   import subprocess
   result=subprocess.run([sys.executable,'-I','-B',str(Path(__file__).with_name('recovery_pack.py')),'--refresh'],creationflags=subprocess.CREATE_NO_WINDOW,timeout=1800)
   if result.returncode:status['errors'].append('Recovery manifest refresh')
  status['client_at_check']=sync_report()
  status['finished']=datetime.datetime.now().astimezone().isoformat()
  status['local_verified']=not status['errors'] and not any(r['excluded_sensitive'] for r in status['results'].values())
  if status['local_verified']:(state/('checked-'+str(datetime.date.today()))).touch()
  put(state/'status.json',dump(status))
  for d in (target,other):put(d/'Backup status.json',dump(status))
  print(status,flush=True)
  return int(not status['local_verified'])
if __name__=='__main__':
 if '--sync-status' in sys.argv:
  print(json.dumps(sync_report()))
  sys.exit(0)
 state.mkdir(exist_ok=True,parents=True)
 with (state/'last-run.log').open('a',encoding='utf8') as log:
  if sys.stdout is None:sys.stdout=sys.stderr=log
  try:sys.exit(main())
  except Exception:
   traceback.print_exc(file=log)
   raise

