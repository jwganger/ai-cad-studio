"""Offline restoration into a NEW directory. Never starts a production service."""
from pathlib import Path
import os,sys,re,json,hashlib,zipfile,subprocess,shutil,gzip,secrets,socket,tempfile,datetime,sqlite3,contextlib,argparse
here=Path(__file__).resolve().parent
def check(ok,msg):
    if not ok:raise RuntimeError(msg)
def sha(p):
    with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def checked(directory,info):
    fn=info['file']
    check(Path(fn).name==fn and ':' not in fn and fn not in ('.','..'),'Invalid filename')
    p=directory/fn
    check(sha(p)==info['sha256'].lower(),'Checksum failure '+fn)
    return p
def launch(args,**kwargs):
    return subprocess.run([str(x) for x in args],creationflags=subprocess.CREATE_NO_WINDOW,check=True,**kwargs)
def postgres(home,output,folder,meta,keep=False):
    """Only initialize and import into a fresh loopback cluster with a new password."""
    archive=checked(folder,meta)
    out=output.resolve()
    out.mkdir(exist_ok=False)
    bin=home/'pgsql/bin'
    data=out/'data'
    key=out/'local-admin.txt'
    password=secrets.token_urlsafe(32)
    key.write_text(password+'\n',encoding='ascii')
    env={k:v for k,v in os.environ.items() if not k.upper().startswith('PG')}
    env.update(PGUSER='restore_admin',PGPASSWORD=password,PGHOST='127.0.0.1',PGDATABASE='postgres',PGCLIENTENCODING='UTF8',PGCONNECT_TIMEOUT='5')
    with socket.socket() as s:
        s.bind(('127.0.0.1',0))
        port=s.getsockname()[1]
    env['PGPORT']=str(port)
    with (out/'restore.log').open('wb') as log:
        def cmd(exe,*args,**kw):
            kw.setdefault('stdout',log)
            return launch([bin/(exe+'.exe'),*args],env=env,stderr=log,timeout=600,**kw)
        cmd('initdb','-D',data,'-U','restore_admin','-A','scram-sha-256','--pwfile='+str(key),'-E','UTF8','--locale=C')
        cmd('pg_ctl','-D',data,'-l',out/'postgres.log','-o','-p '+str(port)+' -h 127.0.0.1','-w','start')
        try:
            sql=out/'input.sql'
            with gzip.open(archive) as source,sql.open('xb') as f:
                for line in source:f.write(line.replace(b'\r\n',b'\n'))
            # pg_dump on the hosted database explicitly creates public, already present on a clean server.
            with sql.open('rb') as f:creates=any(line.strip()==b'CREATE SCHEMA public;' for line in f)
            args=['-X','-v','ON_ERROR_STOP=1','-1']
            if creates:args+=['-c','DROP SCHEMA public']
            cmd('psql',*args,'-f',sql)
            sql.unlink()
            names=sorted(meta['counts'])
            check(all(re.fullmatch(r'public\.[A-Za-z0-9_]+',n) for n in names),'Unexpected table')
            queries=['select '+str(i)+' as pos,count(*) as total from public."'+n.split('.')[1]+'"' for i,n in enumerate(names)]
            rows=cmd('psql','-XAt','-v','ON_ERROR_STOP=1','-c','SELECT total FROM ('+' UNION ALL '.join(queries)+') t ORDER BY pos',stdout=subprocess.PIPE).stdout.splitlines()
            actual=dict(zip(names,map(int,rows),strict=True))
            check(actual==meta['counts'],'Row count mismatch')
            check(cmd('psql','-XAt','-c',"""select count(*) from public."User" where "passwordHash" is distinct from '!RESET_REQUIRED!'""",stdout=subprocess.PIPE).stdout.strip()==b'0','Credential reset check')
            (out/'Verified.json').write_text(json.dumps(actual,indent=1))
            print('PostgreSQL restored and verified',len(actual),'tables',sum(actual.values()),'rows',flush=True)
            return sum(actual.values())
        finally:
            cmd('pg_ctl','-D',data,'-w','-m','fast','stop')

def unpack(dest,info):
    file=checked(here/'Packages',info)
    with zipfile.ZipFile(file) as z:
        check(len(z.infolist())==info['files'],'Package incomplete')
        for part in z.infolist():
            check(not any(x in ('','.','..') or ':' in x or '\\' in x or x.endswith((' ','.')) for x in part.filename.split('/')),'Bad package member')
            p=dest/part.filename
            p.parent.mkdir(parents=True,exist_ok=True)
            with z.open(part) as f,p.open('xb') as out:shutil.copyfileobj(f,out,1048576)
    print('Unpacked',file.name,flush=True)
def clean_env(where):
    env={k:v for k,v in os.environ.items() if k.upper() in ('SYSTEMROOT','WINDIR','TEMP','TMP','COMSPEC','PATHEXT','NUMBER_OF_PROCESSORS','PROCESSOR_ARCHITECTURE','OS','PUBLIC','PROGRAMDATA')}
    env['PATH']=str(where/'node')+';'+str(Path(env['SYSTEMROOT'])/'System32')
    for key,name in [('USERPROFILE','Profile'),('HOME','Profile'),('APPDATA','Profile/AppData/Roaming'),('LOCALAPPDATA','Profile/AppData/Local')]:
        (where/name).mkdir(parents=True,exist_ok=True)
        env[key]=str(where/name)
    return env
def repair_layout(studio):
    # Run only inside a fresh, isolated recovery. Relink byte-identical test files.
    directory=studio/'outputs/tool-studio/qa/regression'
    for p in directory.glob('test-*'):
        other=studio/'work'/p.name
        if not other.is_file() or other.samefile(p):continue
        check(p.resolve().is_relative_to(studio.resolve()) and other.resolve().is_relative_to(studio.resolve()) and not other.is_symlink() and not p.is_symlink(),'Invalid regression location')
        check(sha(p)==sha(other),'Diverging test sources')
        temp=other.with_name(other.name+'.link-new')
        os.link(p,temp)
        os.replace(temp,other)
    launch([studio/'work/.venv/Scripts/python.exe','-I','-B','outputs/tool-studio/qa/verify-layout.py'],cwd=studio,timeout=120)

def drill(dest,meta):
    env=clean_env(dest)
    python=dest/'Python/python.exe'
    venv=dest/'Studio/work/.venv'
    launch([python,'-I','-m','venv','--without-pip',venv],env=env,timeout=120)
    lib=venv/'Lib/site-packages'
    source=dest/'StudioPackages'
    for p in source.iterdir():
        target=lib/p.name
        check(p.resolve().is_relative_to(dest) and target.resolve().is_relative_to(dest) and not target.exists(),'Unsafe Python package')
        p.rename(target)
    runtime=venv/'Scripts/python.exe'
    repair_layout(dest/'Studio')
    launch([runtime,'-I','-B','-c',"import cadquery as cq; import OCP; assert abs(cq.Workplane('XY').box(2,3,4).val().Volume()-24)<1e-6; print('Native solid volume passed')"],env=env,cwd=dest/'Studio')
    launch([python,'-I','-B','-c',"from pypdf import PdfReader;from zoneinfo import ZoneInfo;ZoneInfo('America/Chicago');print('Receipt dependencies passed')"],env=env)
    node=dest/'node/node.exe'
    inv=dest/'Inventory'
    for name in ('print-edge','label-edge'):
        entry=inv/'apps'/name/'dist/index.js'
        launch([node,'--check',entry],cwd=inv,env=env)
    launch([node,'-e',"require('pg');require('dotenv');for(const app of ['dashboard','web']) console.log(app,require.resolve('next/package.json',{paths:[require('path').resolve('apps',app)]}));"],cwd=inv,env=env)
    check((dest/'ReceiptArchive/archive.py').exists(),'Receipt app')
    check(len(list((dest/'Approved Print Files').rglob('*.3mf')))>0,'Print files')
    check((dest/'Studio/outputs/phase3/app.py').is_file(),'Studio service')
    return postgres(dest,dest/'Restored inventory',here/'Inventory database',meta['database'])
def main():
    dest=Path(sys.argv[1]).resolve()
    check(Path(sys.executable).resolve()==(dest/'Python/python.exe').resolve(),'Use bundled Python')
    sys.path.insert(0,str(here))
    from restore_onedrive import restore
    meta=json.loads((here/'Recovery.json').read_bytes())
    for record in meta['installers']:checked(here/'Installers',record)
    for name,record in meta['indexes'].items():
        check(name in ('Studio','Studio Tools','Inventory','Chats','Slicer Lab'),'Invalid group')
        folder=here.parent/('AI CAD Studio' if name in ('Studio','Studio Tools') else 'Codex Chat Backups')/name/'History'
        file=checked(folder,record)
        restore(file,dest/name)
    for name,info in meta['packages'].items():
        if name!='Python':unpack(dest,info)
    rows=drill(dest,meta)
    report={'verified':True,'snapshot':meta['created'],'inventory_rows':rows,'checks':['ZIP and SHA-256','SQLite and assets','CAD solid','Node dependencies and edge syntax','receipt imports','PostgreSQL table counts'],'live_services_started':False}
    (dest/'RESTORE-RESULT.json').write_text(json.dumps(report,indent=2))
    print('Recovery passed. The restored database is stopped. No production services started.')
if __name__=='__main__':
    if len(sys.argv)==3 and sys.argv[1]=='--install-layout':
        repair_layout(Path(sys.argv[2]).resolve())
    else:main()

