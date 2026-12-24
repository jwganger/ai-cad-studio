"""Selected-edge fillets executed on editable solid geometry."""
import sys,json,math
from pathlib import Path
from tool_geometry import cq,validate_tool,mesh_view,component,vol
from geometry_worker import face_key
from edge_topology import edges

def apply(shape,edge_ids,radius,locks=(),features=()):
    if type(radius) not in (int,float) or not math.isfinite(radius) or not .01<=radius<=100:raise ValueError('Choose a radius between 0.01 and 100 model units')
    if not isinstance(edge_ids,list) or not 1<=len(edge_ids)<=64 or len(set(edge_ids))!=len(edge_ids):raise ValueError('Select between 1 and 64 distinct edges')
    mapping=edges(shape.wrapped)
    if any(k not in mapping for k in edge_ids):raise ValueError('Selected edge is not in the current CAD revision')
    chosen=[cq.Edge(mapping[k][0]) for k in edge_ids];solids=[];used=0
    for solid in shape.Solids():
        local=[e for e in chosen if any(e.wrapped.IsSame(x.wrapped) for x in solid.Edges())]
        used+=len(local)
        if local:
            try:solid=solid.fillet(radius,local)
            except Exception as e:raise ValueError('That radius cannot be built on these edges. Try a smaller radius or fewer edges.') from e
        solids.append(solid)
    if used!=len(chosen):raise ValueError('Selected edge does not have a unique owning solid')
    result=cq.Compound.makeCompound(solids)
    if not result.isValid() or len(result.Solids())!=len(shape.Solids()):raise ValueError('Roundover produced invalid geometry')
    current_faces={face_key(f) for f in result.Faces()}
    for key in locks:
        if key.startswith('face:'):
            if key[5:] not in current_faces:raise ValueError('Roundover would change a protected face')
        else:
            feature=next((f for f in features if f['id']==key),None)
            if feature is None:raise ValueError('Cannot verify a protected feature')
            region=component(feature);before=shape.intersect(region);after=result.intersect(region)
            if vol(before.cut(after))+vol(after.cut(before))>.001:raise ValueError('Roundover would change a protected feature')
    if vol(shape.cut(result))+vol(result.cut(shape))<.000001:raise ValueError('Roundover did not change the geometry')
    return result

def main(recipe_path,out_path):
    out=Path(out_path);r=json.loads(Path(recipe_path).read_text());shape=cq.importers.importStep(r['base_step']).val()
    result=apply(shape,r['edges'],r['radius'],r.get('locks',[]),r.get('features',[]))
    report=validate_tool(result,out)
    report['roundover']={'edges':r['edges'],'radius':r['radius']}
    view=mesh_view(result,report['step_hash']);view['bounds']=report['bounds']
    # Preserve the appearance of unchanged faces. Modified/new fillet faces inherit the nearest source region.
    if r.get('appearance_view'):
        old=json.loads(Path(r['appearance_view']).read_text());regions=old.get('appearance_regions',[])
        if regions:
            buckets={}
            for face in view['faces']:
                p=face['positions'][0];best=None;distance=float('inf')
                for region in regions:
                    for f in region['view']['faces']:
                        q=f['positions'][0];dist=sum((a-b)**2 for a,b in zip(p,q))
                        if dist<distance:distance=dist;best=region['color']
                buckets.setdefault(best,[]).append(face)
            view['appearance_regions']=[{'color':color,'view':{'faces':faces}} for color,faces in buckets.items()]
            view['visual_labels']=old.get('visual_labels',[])
    (out/'view.json').write_text(json.dumps(view));(out/'report.json').write_text(json.dumps(report))
if __name__=='__main__':main(*sys.argv[1:])
