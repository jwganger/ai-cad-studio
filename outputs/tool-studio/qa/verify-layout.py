"""Read-only Studio layout checks. Run from any folder using the workspace Python."""
from pathlib import Path
import ast,hashlib,json,sys
from urllib.request import urlopen
qa=Path(__file__).resolve().parent
studio=qa.parent
root=studio.parents[1]
errors=[]
def check(ok,name):
    if not ok:errors.append(str(name))
for key in ['outputs/phase3/app.py','outputs/phase3/start.ps1','outputs/phase5/release_store.py',
            'studio-slicer/shop-profile.json','studio-slicer/slice.py','design-library/fusion-3d-printing/manifest.json',
            'outputs/tool-studio/operate.py','outputs/tool-studio/web/tool.html','work/.venv/Scripts/python.exe']:
    check((root/key).is_file(),key)
tests=ast.literal_eval(next(node for node in ast.parse((studio/'run_regressions.py').read_text()).body
                      if isinstance(node,ast.Assign) and node.targets[0].id=='TESTS').value)
for _,name in tests:
    original=root/'work'/name
    new=qa/'regression'/name
    check(new.is_file() and original.is_file() and new.samefile(original),name)
for dep in ['playwright','playwright-core']:
    f=qa/'node_modules'/dep/'package.json'
    check(f.is_file() and json.loads(f.read_bytes())['version']==json.loads((qa/'package-lock.json').read_bytes())['packages']['node_modules/'+dep]['version'],dep)
for folder in [root/'work',root/'work/bauer-own-holder',studio,qa/'regression']:
    for f in folder.glob('*.cjs'):
        check(b'2026-06-08/9400150105797081200454' not in f.read_bytes(),f)
for request in studio.glob('study-*.json'):
    for src in json.loads(request.read_bytes()).get('references',{}).values():
        if src.get('step_file'):
            path=root/src['step_file']
            check(path.is_file() and hashlib.sha256(path.read_bytes()).hexdigest()==src['sha256'],path)
if '--live' in sys.argv:
    with urlopen('http://127.0.0.1:8767/api/tools',timeout=20) as reply:
        print('Live Studio projects',len(json.load(reply)))
    for p in (studio/'web').iterdir():
        if p.suffix in ('.js','.css'):
            with urlopen('http://127.0.0.1:8767/'+p.name,timeout=20) as reply:
                check(reply.read()==p.read_bytes(),p)
print('Studio layout', 'PASS' if not errors else 'FAILED')
for msg in errors:print(msg)
sys.exit(bool(errors))
