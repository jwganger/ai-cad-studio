"""Read-only device evidence review. No verification or geometry mutation routes."""
import json,importlib.util
from pathlib import Path
from release_store import ROOT,IntegrityError
spec=importlib.util.spec_from_file_location('device_evidence_core',ROOT/'outputs/device-master/evidence.py');core=importlib.util.module_from_spec(spec);spec.loader.exec_module(core)
def read(s,pid=None):
    rows=s.db.execute("SELECT project_id,payload FROM events WHERE kind='device_reference_bundle' ORDER BY created DESC").fetchall()
    row=next((r for r in rows if pid is None or r['project_id']==pid),None)
    if not row:raise IntegrityError('No device evidence collected')
    data=json.loads(row['payload']);data['project']=row['project_id'];observations=core.read(s,row['project_id']);data['features']=[core.choose(observations,f) for f in sorted({r['feature'] for r in observations})];data['readiness']=core.fit_readiness(observations);data['status']='Evidence collected; critical fit dimensions unresolved; NOT VERIFIED';data['photo_import']=photo_import(s,data);return data

def photo_import(s,data):
    # View roles are established for this exact reviewed manufacturer gallery.
    # Never assume arbitrary images from another model are front/side views.
    if data['identity'].get('model')!='2501C-B':return {'state':'view_roles_needed','fit_verified':False}
    front=next((i for i in data['images'] if '73219_W7.' in i['url']),None)
    side=next((i for i in data['images'] if '73219_W5.' in i['url']),None)
    width=next((f for f in data['features'] if f['feature']=='overall_width'),None)
    if not front or not side or not width or not width.get('value_mm'):return {'state':'sources_needed','fit_verified':False}
    spec=importlib.util.spec_from_file_location('built_in_photo_profiles',ROOT/'outputs/device-master/photo_profiles.py');module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
    try:
        result=module.paired(module.extract_bytes(s.asset(front['image_asset']),front['url']),module.extract_bytes(s.asset(side['image_asset']),side['url']),width['value_mm'])
        length=next((f for f in data['features'] if f['feature']=='overall_length'),None)
        owner_length=length and length.get('selected',{}).get('source') in ['owner_manual','owner_spoken']
        return {'state':'owner_length_needed' if not owner_length else 'further_fit_constraints_needed','method':'Built-in photo outline extraction and measured scale constraints','front_source':front['image_asset'],'side_source':side['image_asset'],'inferred_length_mm':result['inferred_length_mm'],'inferred_height_mm':result['inferred_height_mm'],'owner_width_mm':width['value_mm'],'reference_length_mm':length.get('value_mm') if length else None,'fit_verified':False,'next_step':'Measure the full front-to-back length, from the outer case below the red release button to the opposite end.' if not owner_length else 'Overall length is recorded. Rail and latch contact geometry still needs source-to-model validation.'}
    except ValueError as e:return {'state':'view_review_needed','message':str(e),'fit_verified':False}
