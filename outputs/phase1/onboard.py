"""Preservation-only onboarding. Never converts or modifies production sources."""
import json,hashlib,sys,time
from pathlib import Path
from design_system.store import Store,canonical
from design_system.backup import Backups,restore_to_new

ROOT=Path(__file__).resolve().parents[2];PHASE0=ROOT/'outputs/phase0';OUT=Path(__file__).resolve().parent
DATA=ROOT/'work/phase1-live';BACKUPS=ROOT/'work/phase1-backups'

def main(full=False):
    store=Store(DATA);rows=[]
    samples=json.loads((PHASE0/'sample-inspection.json').read_text())
    catalog=Path("C:/Users/<user>/OneDrive/Documents/STL's")
    for sample in samples:
        p=catalog/sample['path'];result=store.import_file(p,sample['sha256'],classification='reference_only')
        rows.append({'file':sample['path'],'original_unchanged':hashlib.sha256(p.read_bytes()).hexdigest()==sample['sha256'],'preserved_asset_verified':store.asset(sample['sha256'])==p.read_bytes(),'project_id':result['project_id']})
    native=PHASE0/'source-evidence'
    for p in sorted(native.rglob('*.f3d')):store.import_file(p)
    sources={
      'packout-cleat-v16':ROOT/'work/fusion-exports/Milwaukee Packout Cleat.step',
      'dcb115-clasp-v86':PHASE0/'source-evidence/components/DCB115_Hanger_5_Top_body_1.step',
      'bosch-battery-holder-v5':PHASE0/'source-evidence/additional-20260916/Bosch_Battery_Holder_1_1_Bosch_Battery_Holder_1_body_0.step',
      'packout-8435-v2-outer-footprint':PHASE0/'source-evidence/packout-8435-v2/Milwaukee_48-22-8435_5_bin_Base_2_1_48-22-8435_Base_Back_body_1.step'}
    for ref in json.loads((PHASE0/'standards-register.json').read_text())['references']:
        path=sources[ref['id']];store.import_file(path,ref['source_sha256'],classification='requires_reconstruction' if 'footprint' in ref['id'] else None)
        if any(r['family']==ref['id'] for r in store.search_standards()):continue
        evidence=store.put((PHASE0/ref['evidence']).read_bytes())
        # For footprint use the derived boundary itself, never the known defective slotted plate.
        geometry=ref['source_sha256']
        if 'footprint' in ref['id']:geometry=store.put((ROOT/'work/additional-checks/8435_OUTER_BOUNDARY.step').read_bytes())
        store.standard_candidate(ref['id'],'container' if 'footprint' in ref['id'] else 'interface',geometry,{k:v for k,v in ref.items() if k.endswith('_mm')},{'source_hash':ref['source_sha256'],'evidence_asset':evidence,'status':'source verified; owner confirmation pending'})
    assert all(r['original_unchanged'] and r['preserved_asset_verified'] for r in rows)
    store.verify();backup=Backups(store,BACKUPS).create()
    restore=ROOT/'work'/('phase1-sample-restore-'+backup.name);restore_to_new(backup,restore,True)
    check=Store(restore)
    try:
        assert check.verify()
        for row in samples:assert check.asset(row['sha256'])==store.asset(row['sha256'])
        assert len(check.search_standards())==4
    finally:check.close()
    result={'sample_originals_and_copies':rows,'sample_roundtrip_restore_passed':True,'snapshot':str(backup),'restored':str(restore),'real_cloud_verified':False,'standard_candidates':4,'standards_owner_approved':0,'catalog':None}
    (OUT/'onboarding-results.json').write_text(json.dumps(result,indent=2))
    print('Representative imports and isolated restore passed',flush=True)
    if full:
        inventory=json.loads((PHASE0/'catalog-inventory.json').read_text());ok=0;errors=[]
        for i,row in enumerate(inventory):
            p=Path(row['FullName'])
            if not p.resolve().is_relative_to(catalog.resolve()):raise ValueError('Catalog inventory escaped its root')
            try:
                store.import_file(p,classification='reference_only');ok+=1
            except Exception as exc:errors.append({'file':str(p),'error':str(exc)})
            if (i+1)%50==0:print(f'Preserved {i+1}/{len(inventory)} catalog entries; failures {len(errors)}',flush=True)
        result['catalog']={'attempted':len(inventory),'preserved':ok,'errors':errors,'policy':'unchanged originals, byte-preserved references, pending review; no conversion or redesign'}
        store.verify();backup=Backups(store,BACKUPS).create();result['complete_catalog_local_snapshot']=str(backup)
        (OUT/'onboarding-results.json').write_text(json.dumps(result,indent=2));print(json.dumps(result['catalog']),flush=True)
    store.close()

if __name__=='__main__':main('--catalog' in sys.argv)
