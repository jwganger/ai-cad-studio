"""Operate the local Studio from a terminal. Commands read a JSON request on stdin."""
import argparse
import json
import re
import sys
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import Request,urlopen

BASE='http://127.0.0.1:8767'


def get(path, **params):
    with urlopen(BASE+path+'?'+urlencode(params),timeout=90) as response:
        return json.load(response)


def main():
    parser=argparse.ArgumentParser(description=__doc__,epilog='catalog [keywords] finds saved STEP bodies. study PROJECT reads JSON on stdin. See OPERATOR-STUDIES.md.')
    parser.add_argument('action',choices=['tabs','projects','inspect','command','review','study','catalog'])
    parser.add_argument('project',nargs='?')
    parser.add_argument('--revision',help='Open this exact saved revision in Chrome')
    parser.add_argument('--checks',action='store_true',help='Open the fit panel when reviewing in Chrome')
    args=parser.parse_args()
    if args.checks and args.action!='review':parser.error('--checks is for review')
    if args.revision and args.action!='review':parser.error('--revision is for review')
    if args.action=='tabs':
        return get('/api/operator-tabs')
    if args.action=='projects':
        return [{'project':d['id'],'name':d['name']} for d in get('/api/tools')]
    if args.action=='catalog':
        from studio_study import catalog
        return catalog(args.project or '')
    if not args.project:parser.error('A project ID is required.')
    if args.action=='study':
        import subprocess
        from pathlib import Path
        try:
            job=subprocess.run([sys.executable,str(Path(__file__).with_name('studio_study.py')),args.project],
                input=sys.stdin.buffer.read(),capture_output=True,timeout=1200)
        except subprocess.TimeoutExpired:
            sys.exit('Study exceeded 20 minutes. Split the checks into smaller batches.')
        if job.returncode:sys.exit(job.stderr.decode(errors='replace')[-1600:])
        return json.loads(job.stdout)
    if args.action=='review':
        import os,subprocess,shutil
        from pathlib import Path
        design=get('/api/tool',project=args.project)
        revision=(design.get('proposal') or {}).get('revision',{}).get('id') or design['current']
        if args.revision:
            if args.revision!=revision and not any(r['id']==args.revision for r in design['revisions']):
                parser.error('Revision does not belong to this project')
            revision=args.revision
        if not revision:parser.error('This project has no geometry to review')
        url=BASE+'/tool?'+urlencode(dict(project=args.project,editor='manual',reviewRevision=revision))
        if args.checks:url+='&checks=fit'
        chrome=shutil.which('chrome') or next((str(path) for var in ('PROGRAMFILES','PROGRAMFILES(X86)','LOCALAPPDATA')
            if (path:=Path(os.environ.get(var,''))/'Google/Chrome/Application/chrome.exe').is_file()),None)
        if not chrome:parser.error('Chrome was not found')
        subprocess.Popen([chrome,url])
        return {'requested_revision':revision,'url':url}
    if args.action=='inspect':
        d=get('/api/tool',project=args.project)
        rev=next((r for r in d['revisions'] if r['id']==d['current']),{})
        return {'project':d['id'],'name':d['identity']['name'],'revision':d['current'],'serial':d['serial'],
                'study_request':{'revision':((d.get('proposal') or {}).get('revision') or rev).get('id'),'checks':[]},
                'study_guide':'outputs/tool-studio/OPERATOR-STUDIES.md',
                'features':[{k:op.get(k) for k in ('id','name','type')} for op in rev.get('manual',{}).get('operations',[])],
                'named_geometry':d.get('named_geometry',{}),'job':d.get('work'),
                'proposal':(d.get('proposal') or {}).get('revision',{}).get('id'),
                'edit_report':((d.get('proposal') or {}).get('revision') or rev).get('edit_report'),
                'design_patterns':list(d.get('design_patterns',{})), 'checks':list(d.get('design_checks',{})),
                'review_url':BASE+'/tool?'+urlencode({'project':d['id'],'editor':'manual','reviewRevision':((d.get('proposal') or {}).get('revision') or rev).get('id','')}),
                'fillet_check':d.get('operator_diagnostic'),
                'tabs':[t for t in get('/api/operator-tabs') if t['project']==d['id']]}
    request=json.load(sys.stdin)
    request['project']=args.project
    with urlopen(BASE+'/tool') as page:
        csrf=re.search(rb'name="design-session" content="([^"]+)"',page.read()).group(1).decode()
    headers={'Origin':BASE,'Content-Type':'application/json','X-Design-Session':csrf}
    with urlopen(Request(BASE+'/api/operator-command',json.dumps(request).encode(),headers),timeout=90) as response:
        return json.load(response)


if __name__=='__main__':
    try:print(json.dumps(main(),indent=2))
    except HTTPError as error:sys.exit(error.read().decode())
