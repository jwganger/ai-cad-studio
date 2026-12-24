"""Per-feature evidence authority. No CAD dimensions become verified by ranking."""
import math,sys,json
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'phase5'))
from release_store import IntegrityError,Conflict,canonical,uid
RANK={'owner_manual':0,'owner_spoken':0,'video_visual':1,'photo_inferred':2,'published_reference':3,'model_guess':4}
CRITICAL=('rail_spacing','rail_thickness','rail_depth','engagement_length','latch_contact_width','latch_contact_position','latch_travel','stop_position')
def observation(feature,value,units,source,provenance,association_reviewed=False,supersedes=None):
    if source not in RANK:raise IntegrityError('Unknown evidence class')
    if type(value) not in [int,float] or not math.isfinite(value) or value<=0:raise IntegrityError('Measurement must be a positive finite number')
    if units not in ['mm','in']:raise IntegrityError('Measurement units are required')
    if not isinstance(feature,str) or not feature.strip() or len(feature)>100:raise IntegrityError('A specific feature is required')
    if not isinstance(provenance,dict) or not provenance.get('reference'):raise IntegrityError('Traceable source required')
    if type(association_reviewed)!=bool:raise IntegrityError('Explicit association review state required')
    return {'id':uid(),'feature':feature,'value_mm':round(value*(25.4 if units=='in' else 1),6),'original_value':value,'original_units':units,'source':source,'provenance':provenance,'association_reviewed':association_reviewed,'supersedes':supersedes}
def choose(records,feature):
    rows=[r for r in records if r['feature']==feature];ids={r['id'] for r in rows}
    if len(ids)!=len(rows):raise IntegrityError('Duplicate observation identity')
    superseded=set()
    for r in rows:
        old=r.get('supersedes')
        if old:
            if old not in ids:raise IntegrityError('Correction refers to another or missing feature')
            prior=next(v for v in rows if v['id']==old)
            if RANK[r['source']]>RANK[prior['source']]:raise IntegrityError('Weaker evidence cannot supersede owner evidence')
            if r['id']==old:raise IntegrityError('Self-referential correction')
            superseded.add(old)
    for r in rows:
        visited=set();current=r
        while current.get('supersedes'):
            if current['id'] in visited:raise IntegrityError('Cyclic corrections')
            visited.add(current['id']);current=next(v for v in rows if v['id']==current['supersedes'])
    active=[r for r in rows if r['id'] not in superseded]
    if rows and not active:raise IntegrityError('Cyclic corrections')
    if not active:return {'state':'missing','feature':feature,'question':'Measure '+feature.replace('_',' ')}
    rank=min(RANK[r['source']] for r in active);best=[r for r in active if RANK[r['source']]==rank]
    values={r['value_mm'] for r in best}
    if len(values)>1:return {'state':'conflict','feature':feature,'candidates':best,'question':'Which '+feature.replace('_',' ')+' measurement is correct?','value_mm':None}
    selected=next((r for r in best if r['association_reviewed']),best[0])
    return {'state':'defined' if rank==0 and selected['association_reviewed'] else 'needs_measurement_or_association','feature':feature,'selected':selected,'value_mm':selected['value_mm'],'overridden':[r['id'] for r in active if RANK[r['source']]>rank],'question':'' if rank==0 and selected['association_reviewed'] else 'Confirm the measured contact surfaces for '+feature.replace('_',' ')}
def fit_readiness(records,required=CRITICAL):
    features=[choose(records,f) for f in required]
    return {'ready':all(f['state']=='defined' for f in features),'features':features,'verified':False,'physical_fit_required':True}
def append(s,pid,record):
    s.project(pid);rows=read(s,pid);choose(rows+[record],record['feature'])
    s.event(pid,'device_measurement',None,record);return record['id']
def read(s,pid):return [json.loads(r[0]) for r in s.db.execute("SELECT payload FROM events WHERE project_id=? AND kind='device_measurement' ORDER BY rowid",(pid,))]
