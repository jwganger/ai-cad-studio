"""AI CAD Studio private recovery sets. No service startup, deploy or printer calls."""
from pathlib import Path
import os,sys,shutil,tempfile,time,json,datetime,subprocess,zipfile,gzip,hashlib,re,msvcrt,traceback,urllib.parse,collections
sys.path.insert(0,str(Path(__file__).resolve().parent))
from onedrive_backup import cad,inv,guard,home,drive,target,other,digest,client_state
root=drive/'AI CAD Studio Recovery'
cache=guard/'state/recovery'
now=datetime.datetime.now(datetime.timezone.utc)
tag=now.strftime('%Y%m%dT%H%M%SZ')
tools=Path(__file__).resolve().parent
def put(path,data):
    if path.is_file() and path.read_bytes()==data:return
    path.parent.mkdir(exist_ok=True,parents=True)
    with tempfile.NamedTemporaryFile(dir=cache,delete=False) as f:
        f.write(data)
    os.replace(f.name,path)
def write(path,obj):
    put(path,json.dumps(obj,indent=1).encode())
def pg_environment():
    # Never put credentials in a process argument, report, or cloud file.
    lines=(inv/'apps/web/.env').read_text(encoding='utf-8-sig').splitlines()
    raw=next(s for s in lines if s.startswith('DATABASE_URL=')).split('=',1)[1].strip().strip("'\"")
    u=urllib.parse.urlsplit(raw)
    if u.scheme not in ('postgres','postgresql') or not u.password:raise ValueError('Reconnect production database locally')
    env={k:v for k,v in os.environ.items() if not k.upper().startswith('PG')}
    env.update(PGUSER=urllib.parse.unquote(u.username),PGPASSWORD=urllib.parse.unquote(u.password),
        PGHOST=u.hostname,PGPORT=str(u.port or 5432),PGDATABASE=u.path.lstrip('/'),PGSSLMODE='require',
        PGCONNECT_TIMEOUT='15',PGCLIENTENCODING='UTF8',PGAPPNAME='AICADStudioRecovery')
    return env
def database():
    exe=cache/'pgsql/bin/pg_dump.exe'
    if not exe.exists():raise FileNotFoundError('Restore PostgreSQL tools')
    env=pg_environment()
    cmd=[exe,'--no-password','--no-owner','--no-privileges','--no-comments','--schema=public',
         '--schema=design_studio','--exclude-table-data=design_studio.*','--lock-wait-timeout=5000','--no-publications','--no-subscriptions','--no-security-labels']
    counts={}
    h=hashlib.sha256()
    with tempfile.TemporaryDirectory(dir=cache) as tmp:
        out=Path(tmp)/'inventory.sql.gz'
        with (cache/'dump-errors.local').open('wb') as errors,subprocess.Popen(cmd,env=env,stdout=subprocess.PIPE,stderr=errors,creationflags=subprocess.CREATE_NO_WINDOW) as proc:
            try:
                table=None
                with gzip.open(out,'wb',compresslevel=3) as z:
                    for row in proc.stdout:
                        row=row.replace(b'\r\n',b'\n')
                        if table is None:
                            if row.startswith(b'COPY '):
                                table=row.split(b' ',2)[1].decode().replace('"','')
                                fields=row.split(b' (',1)[1].split(b') FROM stdin;',1)[0].decode().replace('"','').strip().split(', ')
                                if any(re.search(r'password|secret|accessToken|apiKey|privateKey|credential',k,re.I) and (table,k)!=('public.User','passwordHash') for k in fields):raise ValueError('New sensitive column. Review recovery filter.')
                                counts[table]=0
                        elif row.rstrip(b'\r\n')==b'\\.':
                            table=None
                        else:
                            if table=='public.User':
                                parts=row.rstrip(b'\r\n').split(b'\t')
                                if len(parts)!=len(fields):raise ValueError('User row format')
                                parts[fields.index('passwordHash')]=b'!RESET_REQUIRED!'
                                row=b'\t'.join(parts)+b'\n'
                            if re.search(rb'(?i)(?:\\?")(?:password|authorization|access_token|refresh_token|api_key|secret|private_key)(?:\\?")\s*:\s*(?:\\?")[^\s"]{8,}|-----BEGIN [A-Z ]*PRIVATE KEY|postgres(?:ql)?://[^/@\s]+:[^@\s]+@',row):raise ValueError('Sensitive data in '+table)
                            counts[table]+=1
                        if not row.startswith((b'\\restrict ',b'\\unrestrict ',b'-- Dumped ')):h.update(row)
                        z.write(row)
                if proc.wait(timeout=120):raise RuntimeError('Database export failed. See local dump log.')
            except BaseException:
                if proc.poll() is None:proc.kill()
                raise
        if table or not counts.get('public.Item') or not counts.get('public.Order') or 'public.User' not in counts or len(counts)<55:raise ValueError('Incomplete public inventory snapshot')
        folder=root/'Inventory database'
        index=folder/'Latest.json'
        last=json.loads(index.read_bytes()) if index.exists() else {}
        if last.get('content')==h.hexdigest() and (folder/last['file']).is_file() and digest(folder/last['file'])==last['sha256']:return last
        day=tag[:8]
        slot=(day+'-daily') if not (folder/(day+'-daily.json')).exists() else ('Current-B' if last.get('file')=='Current-A.sql.gz' else 'Current-A')
        info={'at':tag,'file':slot+'.sql.gz','counts':counts,'sha256':digest(out),'content':h.hexdigest()}
        folder.mkdir(parents=True,exist_ok=True)
        os.replace(out,folder/info['file'])
        if digest(folder/info['file'])!=info['sha256']:raise IOError('Database copy failed')
        write(folder/(slot+'.json'),info)
        write(index,info)
        return info

def files(directory,prefix):
    for path,dirs,names in os.walk(directory):
        d=Path(path)
        dirs[:]=sorted(k for k in dirs if k not in ('__pycache__','.cache','.git','.next','.vercel','.npm','logs') and not (d/k).is_symlink() and not (d/k).is_junction())
        for n in sorted(names):
            f=d/n
            if f.is_symlink() or n.startswith('.env') or n.lower() in ('.npmrc','.netrc','pip.ini') or n.lower().endswith(('.pyc','.pfx','.pem','.key','.p12','.log','.dpapi')):continue
            yield f,(Path(prefix)/f.relative_to(directory)).as_posix()
def bundle(name,inputs,full=False):
    folder=root/'Packages'
    index=folder/(name+'.json')
    old=json.loads(index.read_bytes()) if index.exists() else {}
    entries=[]
    meta=hashlib.sha256()
    for f,rel in inputs:
        st=f.stat()
        meta.update(json.dumps([rel,st.st_size,st.st_mtime_ns]).encode())
        if full:meta.update(digest(f).encode())
        entries.append((f,rel,st.st_size,st.st_mtime_ns))
    if not entries:raise IOError('Missing recovery component '+name)
    if old.get('fingerprint')==meta.hexdigest() and (folder/old['file']).is_file() and digest(folder/old['file'])==old['sha256']:return old
    with tempfile.TemporaryDirectory(dir=cache) as tmp:
        file=Path(tmp)/'data.zip'
        with zipfile.ZipFile(file,'w',zipfile.ZIP_DEFLATED,compresslevel=1,strict_timestamps=False) as z:
            for f,rel,size,mt in entries:
                z.write(f,rel)
                st=f.stat()
                if (size,mt)!=(st.st_size,st.st_mtime_ns):raise IOError('Source changed '+rel)
        checksum=digest(file)
        dest=folder/(name+'-'+checksum[:16]+'.zip')
        folder.mkdir(exist_ok=True,parents=True)
        if not dest.is_file() or digest(dest)!=checksum:os.replace(file,dest)
        if digest(dest)!=checksum:raise IOError('Transfer failure '+name)
        info=dict(file=dest.name,sha256=checksum,files=len(entries),fingerprint=meta.hexdigest(),bytes=dest.stat().st_size)
        write(index,info)
        print(name,len(entries),dest.stat().st_size,flush=True)
        return info
def runtime():
    base=Path(sys.base_prefix)
    for f,rel in files(base,'Python'):
        if rel.startswith(('Python/Scripts/','Python/include/','Python/libs/')):continue
        if rel.startswith('Python/Lib/site-packages/') and not rel.split('/')[3].lower().startswith(('pypdf','tzdata','pip','setuptools','wheel','packaging','_distutils_hack')):continue
        yield f,rel
def node_deps():
    for d in (inv/'node_modules',*sorted((inv/'apps').glob('*/node_modules')),*sorted((inv/'packages').glob('*/node_modules'))):
        yield from files(d,Path('Inventory')/d.relative_to(inv))
def shop_files():
    yield from files(Path('C:/AICADStudio/Approved Print Files'),'Approved Print Files')
    bambu=Path(os.environ['APPDATA'])/'BambuStudio'
    for f,rel in files(bambu/'user','Bambu profiles'):
        if f.suffix=='.json' and f.parent.name in ('filament','process','machine','base'):
            if re.search(rb'(?i)"(password|access_code|access_token|api_key|secret|auth)"\s*:',f.read_bytes()):raise ValueError('Review profile')
            yield f,rel
    for f,rel in files(inv/'.codex-runtime/label-edge/tools','Label tools'):
        if f.name.lower().endswith(('.exe','.txt','.dll')):yield f,rel
    for f,rel in files(Path(os.environ['LOCALAPPDATA'])/'AICADStudio/ReceiptArchive','ReceiptArchive'):
        if f.name in ('sales.cjs','archive.py','check.py','README.md','settings.json','install.ps1'):yield f,rel
    for f in (home/'.codex/automations').glob('*/automation.toml'):
        if 'Audit AI CAD Studio build files' in f.read_text(encoding='utf8') and not re.search(rb'(?i)(?:password|secret|token|api_key)\s*=',f.read_bytes()):
            yield f,'Setup/Weekly Codex audit.toml'
    for f,rel in files(guard/'state/recovery/setup','Setup'):
        yield f,rel
def static():
    yield 'Studio-QA',files(cad/'outputs/tool-studio/qa/node_modules','Studio/outputs/tool-studio/qa/node_modules')
    yield 'Python',runtime()
    yield 'Postgres',files(cache/'pgsql','pgsql')
    yield 'Node',files(Path(os.environ['ProgramFiles'])/'nodejs','node')
    yield 'Studio-Python',files(Path(sys.prefix)/'Lib/site-packages','StudioPackages')
    yield 'Inventory-Node',node_deps()
def packs():
    info={}
    for name,inputs in static():info[name]=bundle(name,inputs)
    return info

def publish():
    # Pin immutable indexes so a subsequent 15-minute job cannot change a recovery in progress.
    meta={'created':tag,'packages':{},'indexes':{},'scripts':{}}
    for name in ('Python','Postgres','Node','Shop','Studio-QA','Studio-Python','Inventory-Node'):
        info=json.loads((root/'Packages'/(name+'.json')).read_bytes())
        if (root/'Packages'/info['file']).stat().st_size!=info['bytes']:raise IOError(name)
        meta['packages'][name]=info
    for folder in [target/'Studio',target/'Studio Tools',other/'Inventory',other/'Chats',other/'Slicer Lab']:
        current=(folder/'Latest.json').read_bytes()
        ref=json.loads(current)
        archived=folder/'History'/(ref['created']+'.json')
        if archived.read_bytes()!=current:raise ValueError('Missing history index')
        meta['indexes'][folder.name]={'file':archived.name,'sha256':digest(archived)}
    for file in ['Prepare-New-PC.ps1','Recovery-Watch.ps1','rehearse_recovery.py','recover_shop.py','restore_onedrive.py','Restore-Shop.ps1','RECOVERY.md','recovery_pack.py']:
        put(root/file,(tools/file).read_bytes())
        meta['scripts'][file]=digest(root/file)
    meta['database']=json.loads((root/'Inventory database/Latest.json').read_bytes())
    meta['installers']=json.loads((root/'Installers/Verified.json').read_bytes())
    write(root/'Recovery.json',meta)
    return meta
def pending():
    waiting=0
    for d in (root,target,other,drive/'AI CAD Studio/Order Receipts',drive/"Documents/STL's"):
        if not d.is_dir():
            waiting+=1
            continue
        for p in d.rglob('*'):
            if p.is_file() and time.time()-p.stat().st_mtime>7200 and client_state(p)!=1:waiting+=1
    for p in (root/'Recovery.json',target/'Studio/Latest.json',other/'Inventory/Latest.json'):
        if not p.is_file():waiting+=1
    print(waiting)
def main():
    cache.mkdir(parents=True,exist_ok=True)
    if not drive.is_dir() or not root.is_dir():raise OSError('OneDrive recovery folder unavailable')
    with (cache/'update.lock').open('a+b') as lock:
        lock.seek(0)
        try:msvcrt.locking(lock.fileno(),msvcrt.LK_NBLCK,1)
        except OSError:return
        if '--refresh' in sys.argv:
            bundle('Shop',shop_files())
            publish()
            return
        status={'started':tag,'errors':[]}
        dayfile=cache/'packages-checked.txt'
        if '--daily' in sys.argv or not dayfile.exists() or dayfile.read_text()!=tag[:8]:
            try:
                packs()
                dayfile.write_text(tag[:8])
            except Exception:
                traceback.print_exc()
                status['errors'].append('Offline dependencies')
        for label,fn in [('Approved print files',lambda:bundle('Shop',shop_files())),('Inventory database',database),('Recovery set',publish)]:
            try:fn()
            except Exception:
                traceback.print_exc()
                status['errors'].append(label)
        status['finished']=datetime.datetime.now().astimezone().isoformat()
        write(cache/'status.json',status)
        write(root/'Backup health.json',status)
        if status['errors']:raise RuntimeError('Review recovery status')
if __name__=='__main__':
    cache.mkdir(exist_ok=True,parents=True)
    if '--pending' in sys.argv:
        pending()
        sys.exit(0)
    with (cache/'last-run.log').open('a',encoding='utf8') as log:
        if sys.stdout is None:sys.stdout=sys.stderr=log
        try:main()
        except Exception:
            traceback.print_exc(file=log)
            raise

