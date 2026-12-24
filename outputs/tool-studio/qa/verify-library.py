"""Check retained Studio files without modifying the project database."""
from pathlib import Path
import hashlib,json,os,sys
root=Path(__file__).resolve().parents[3]
sys.path.insert(0,str(root/'outputs/tool-studio'))
import tool_api,tool_store
base=root/'design-library/fusion-3d-printing'
designs=json.loads((base/'manifest.json').read_bytes())['designs']
errors=[]
checked=0
for item in designs:
    for field in ['step','archive','thumbnail']:
        if not item.get(field):continue
        path=base/item[field]
        if not path.is_file():errors.append(['missing',str(path)])
        elif item.get(field+'_sha256') and hashlib.sha256(path.read_bytes()).hexdigest()!=item[field+'_sha256']:
            errors.append(['hash mismatch',str(path)])
        checked+=1
store=tool_api.Reader(Path(os.getenv('DESIGN_DATA',root/'work/phase1-live')))
assets=set()
projects=tool_store.all_tools(store)
revisions=0
for project in projects:
    doc=tool_store.read(store,project['id'])
    preview=(doc.get('proposal') or {}).get('revision')
    for rev in doc['revisions']+([preview] if preview else []):
        revisions+=1
        for mapping in [rev.get('assets',{}),*rev.get('body_assets',{}).values()]:
            assets.update(mapping.values())
for sha in assets:
    try:
        if hashlib.sha256(store.asset(sha)).hexdigest()!=sha:errors.append(['invalid',sha])
    except Exception as e:errors.append([str(e),sha])
store.close()
print(json.dumps(dict(fusion=len(designs),library_files=checked,projects=len(projects),revisions=revisions,assets=len(assets),errors=errors),indent=2))
sys.exit(bool(errors))
