"""Weekly local consistency drill, without contacting production or any printer."""
from pathlib import Path
import sys,os,time,tempfile,json,zipfile,traceback,datetime
sys.path.insert(0,str(Path(__file__).resolve().parent))
import recovery_pack as r
import recover_shop
recover_shop.here=r.root
from recover_shop import checked,unpack,postgres,sha,check
from restore_onedrive import restore

def drill():
    meta=json.loads((r.root/'Recovery.json').read_bytes())
    for name,h in meta['scripts'].items():
        check(sha(r.root/name)==h,'Recovery script changed '+name)
    for item in meta['installers']:checked(r.root/'Installers',item)
    for name,info in meta['packages'].items():
        with zipfile.ZipFile(checked(r.root/'Packages',info)) as z:
            check(len(z.infolist())==info['files'] and z.testzip() is None,'Bad archive '+name)
    with tempfile.TemporaryDirectory(prefix='cc-offline-') as d:
        tmp=Path(d).resolve()
        check(tmp.parent==Path(tempfile.gettempdir()).resolve() and tmp.name.startswith('cc-offline-'),'Unexpected path')
        for name,info in meta['indexes'].items():
            folder=(r.target if name in ('Studio','Studio Tools') else r.other)/name/'History'
            index=checked(folder,info)
            restore(index)
            if name=='Studio':restore(index,tmp/'Studio','work/phase1-live/')
        unpack(tmp,meta['packages']['Postgres'])
        count=postgres(tmp,tmp/'Database',r.root/'Inventory database',meta['database'])
    return {'snapshot':meta['created'],'rows':count,'verified':True}
if __name__=='__main__':
    r.cache.mkdir(parents=True,exist_ok=True)
    with (r.cache/'rehearsal.log').open('w',encoding='utf8') as log:
        if sys.stdout is None:sys.stdout=sys.stderr=log
        result={'verified':False}
        try:result=drill()
        except Exception:
            traceback.print_exc(file=log)
            raise
        finally:
            result['checked']=datetime.datetime.now().astimezone().isoformat()
            r.write(r.cache/'rehearsal.json',result)
            r.write(r.root/'Last recovery test.json',result)

