"""Bounded declarative CAD. No generated Python or mesh-only shape generation."""
import sys,json,math
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'phase5'))
from release_store import ROOT
# Initialize the shared VTK runtime before OCP, without loading unused VTK
# imaging modules (the full umbrella import can stall Windows CAD workers).
import vtkmodules.vtkCommonCore
import cadquery as cq
import importlib.util
_spec=importlib.util.spec_from_file_location('tool_validation_geometry',ROOT/'outputs/phase5/geometry.py')
_validation=importlib.util.module_from_spec(_spec);_spec.loader.exec_module(_validation)
check,mesh_view,vol=_validation.check,_validation.mesh_view,_validation.vol

def validate_tool(shape,out):
    # A tool is an assembly (for example housing and movable latch), not one printable part.
    from geometry_worker import bounds,validate_mesh
    if not shape.isValid() or not shape.Solids() or any(not s.isValid() or s.Volume()<=0 for s in shape.Solids()):raise ValueError('Tool contains invalid solid geometry')
    step=out/'model.step';stl=out/'model.stl';cq.exporters.export(shape,str(step));again=cq.importers.importStep(str(step)).val()
    difference=vol(shape.cut(again))+vol(again.cut(shape))
    if not again.isValid() or difference>.001:raise ValueError('STEP roundtrip changed the tool')
    shape.exportStl(str(stl),tolerance=.015,angularTolerance=.08,relative=False);b=bounds(shape)
    # OCCT can emit zero-area seam facets. Weld only at one-millionth unit,
    # remove degenerate/duplicate facets, then run the same CAD distance checks.
    import trimesh
    exported=trimesh.load_mesh(stl,process=True);original_faces=len(exported.faces)
    exported.merge_vertices(digits_vertex=6);exported.update_faces(exported.nondegenerate_faces());exported.update_faces(exported.unique_faces());exported.remove_unreferenced_vertices();exported.export(stl)
    mesh=validate_mesh(shape,stl,b);mesh['degenerate_or_duplicate_facets_removed']=original_faces-len(exported.faces)
    if not mesh['passed']:raise ValueError('Tool STL failed geometric validation')
    return {'bounds':b,'step_hash':_validation.sha(step),'stl_hash':_validation.sha(stl),'mesh':mesh,'roundtrip_difference_mm3':difference,'solids':len(shape.Solids()),'physical_fit_verified':False}

def component(f):
    size=f['size'];origin=f['origin'];rotation=f['rotation']
    if len(size)!=3 or len(origin)!=3 or len(rotation)!=3 or any(type(v) not in (int,float) or not math.isfinite(v) for v in size+origin+rotation):raise ValueError('Invalid feature coordinates')
    if any(not .05<=x<=2000 for x in size) or any(abs(x)>3000 for x in origin):raise ValueError('Feature outside supported envelope')
    if f['kind']=='box':shape=cq.Solid.makeBox(*size)
    elif f['kind']=='cylinder':shape=cq.Solid.makeCylinder(size[0]/2,size[2])
    elif f['kind']=='cone':shape=cq.Solid.makeCone(size[0]/2,size[1]/2,size[2])
    elif f['kind']=='sphere':shape=cq.Solid.makeSphere(size[0]/2,angleDegrees1=-90,angleDegrees2=90)
    elif f['kind']=='profile':
        pts=f['profile']
        if not 3<=len(pts)<=40 or any(len(p)!=2 or any(not math.isfinite(x) or abs(x)>2000 for x in p) for p in pts):raise ValueError('Invalid editable profile')
        wire=cq.Wire.makePolygon([cq.Vector(x,y,0) for x,y in pts],close=True)
        shape=cq.Solid.extrudeLinear(wire,[],cq.Vector(0,0,size[2]))
    else:raise ValueError('Unsupported editable feature')
    if f.get('rounding',0):
        r=f['rounding']
        if not 0<r<min(size)/2:raise ValueError('Invalid edge radius')
        shape=shape.fillet(r,shape.Edges())
    for axis,angle in zip([(1,0,0),(0,1,0),(0,0,1)],rotation):
        if angle:shape=shape.rotate((0,0,0),axis,angle)
    return shape.translate(tuple(origin))

def build(recipe,out):
    out=Path(out);out.mkdir(parents=True,exist_ok=True)
    base=cq.importers.importStep(recipe['base_step']).val() if recipe.get('base_step') else None
    shape=base;regions=[];protected=[];seen=set()
    for f in recipe.get('features',[]):
        if f['id'] in seen:raise ValueError('Feature IDs must be unique')
        seen.add(f['id']);solid=component(f)
        if f['operation']=='add':shape=solid if shape is None else shape.fuse(solid)
        elif f['operation']=='cut':
            if shape is None:raise ValueError('Cannot cut an empty model')
            shape=shape.cut(solid)
        else:raise ValueError('Unknown feature operation')
        if f['id'] in recipe.get('locks',[]):protected.append((f['id'],solid))
        regions.append((f,solid))
    if shape is None:raise ValueError('No model geometry')
    shape=shape.clean()
    for ident,solid in protected:
        prior=recipe.get('protected_steps',{}).get(ident)
        if prior:
            old=cq.importers.importStep(prior['path']).val()
            if vol(old.intersect(shape) if prior['void'] else old.cut(shape))>.0001:raise ValueError('Change removes protected feature '+ident)
    from geometry_worker import face_key
    resulting_faces={face_key(f) for f in shape.Faces()}
    if not set(recipe.get('protected_faces',[]))<=resulting_faces:raise ValueError('Change alters a protected CAD face')
    if recipe.get('previous_step'):
        old=cq.importers.importStep(recipe['previous_step']).val();outside_added=shape.cut(old);outside_removed=old.cut(shape)
        for b in recipe['edit_bounds']:
            region=cq.Solid.makeBox(*[b[i+3]-b[i]+.0002 for i in range(3)],cq.Vector(*[v-.0001 for v in b[:3]]))
            if vol(outside_added)>1e-8:outside_added=outside_added.cut(region)
            if vol(outside_removed)>1e-8:outside_removed=outside_removed.cut(region)
        if vol(outside_added)+vol(outside_removed)>.001:raise ValueError('Correction changes geometry outside the selected region')
    factor=recipe.get('scale',1)
    if not math.isfinite(factor) or not .0001<=factor<=10000:raise ValueError('Invalid uniform scale')
    shape=shape.scale(factor)
    record=validate_tool(shape,out);view=mesh_view(shape,record['step_hash']);view['bounds']=record['bounds'];view['tool_features']=[]
    for f,solid in regions:
        visible=shape.intersect(solid.scale(factor)) if f['operation']=='add' else None
        if visible and vol(visible)>1e-8:view['tool_features'].append({'id':f['id'],'name':f['name'],'color':f['color'],'view':mesh_view(visible,f['id'])})
    (out/'view.json').write_text(json.dumps(view));(out/'report.json').write_text(json.dumps(record))
    return record

if __name__=='__main__':build(json.loads(Path(sys.argv[1]).read_text()),Path(sys.argv[2]))
