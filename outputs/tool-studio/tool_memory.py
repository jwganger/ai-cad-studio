"""Project-local accepted corrections, enforced against actual solid geometry."""
import tempfile
from pathlib import Path
from tool_geometry import cq, vol

def shape(s, asset, folder):
    path=folder/(asset+'.step')
    if not path.exists():path.write_bytes(s.asset(asset))
    return cq.importers.importStep(str(path)).val()

def region(b):
    return cq.Solid.makeBox(*(b[i+3]-b[i] for i in range(3)),cq.Vector(*b[:3]))

def check(s,d,proposal):
    memories=d.get('accepted_corrections',[])+d.get('protections',[])
    if not memories:return
    factor=proposal.get('scale',{}).get('factor',1) if proposal['kind']=='scale' else 1
    with tempfile.TemporaryDirectory() as tmp:
        folder=Path(tmp);candidate=shape(s,proposal['revision']['assets']['model.step'],folder)
        if factor!=1:candidate=candidate.scale(1/factor)
        for m in memories:
            baseline=shape(s,m['asset'],folder);box=region(m['bounds'])
            before=baseline.intersect(box);after=candidate.intersect(box)
            difference=vol(before.cut(after))+vol(after.cut(before))
            if difference>max(.0001,vol(before)*1e-7):
                raise ValueError('Change would alter protected geometry / accepted correction: '+m['text']+'. Review its protection before intentionally revising it.')

def remember(s,d,proposal):
    from tool_store import uid,now,current
    memories=d.setdefault('accepted_corrections',[])
    if proposal['kind']=='scale':
        factor=proposal['scale']['factor']
        for m in memories+d.get('protections',[]):
            m['bounds']=[v*factor for v in m['bounds']];m['asset']=proposal['revision']['assets']['model.step']
        return
    if proposal['kind'] not in ['correct','fillet','reference_correction'] or not current(d):return
    with tempfile.TemporaryDirectory() as tmp:
        folder=Path(tmp);before=shape(s,current(d)['assets']['model.step'],folder);after=shape(s,proposal['revision']['assets']['model.step'],folder)
        differences=[x for x in [before.cut(after),after.cut(before)] if vol(x)>.0001]
        if not differences:return
        boxes=[x.BoundingBox() for x in differences];margin=.1
        b=[min(getattr(x,k) for x in boxes)-margin for k in ['xmin','ymin','zmin']]+[max(getattr(x,k) for x in boxes)+margin for k in ['xmax','ymax','zmax']]
    memories.append({'id':uid(),'created':now(),'text':proposal['revision'].get('note') or 'Accepted correction','bounds':b,'asset':proposal['revision']['assets']['model.step'],'revision':proposal['revision']['id']})
