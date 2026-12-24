"""Trusted, isolated handlers. No caller-provided Python is executed."""
import sys,json,hashlib,math,time
from pathlib import Path
import cadquery as cq
import numpy as np
import trimesh
from OCP.BRepTools import BRepTools
from constants import ROOT,SOURCE,BASE,SOURCE_HASH,REGION

EPS=1e-5
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def bounds(s):
    b=s.BoundingBox();return [b.xmin,b.ymin,b.zmin,b.xmax,b.ymax,b.zmax]
def descriptor(f):return {'kind':f.geomType(),'area':round(f.Area(),5),'center':[round(v,5) for v in f.Center().toTuple()],'bounds':[round(v,5) for v in bounds(f)]}
def face_key(f):return hashlib.sha256(json.dumps(descriptor(f),sort_keys=True).encode()).hexdigest()[:24]
def progress(out,message):
    (out/'progress.json').write_text(json.dumps({'message':message}))
    print(message,flush=True)
def upper_faces(source):
    fs=[f for f in source.Faces() if f.geomType()=='BSPLINE' and 629<f.Area()<631 and f.Center().z>39 and (f.Center().y<-135 or f.Center().y>-15)]
    if len(fs)!=2:raise ValueError('Source upper regions are not uniquely resolved')
    return sorted(fs,key=lambda f:f.Center().y)
def mesh_view(shape,source_hash):
    faces=[];ids=set()
    for f in shape.Faces():
        key=face_key(f)
        if key in ids:raise ValueError('Ambiguous face descriptors; refusing selectable mesh')
        ids.add(key);v,t=f.tessellate(.15,.15)
        b=f.BoundingBox();c=f.Center()
        region=REGION if b.zmax>39 and c.z>29 and (c.y<-130 or c.y>-20) else None
        faces.append({'id':key,'descriptor':descriptor(f),'region':region,'positions':[list(p.toTuple()) for p in v],'triangles':t})
    return {'schema':1,'source_hash':source_hash,'units':'mm','bounds':bounds(shape),'faces':faces}
def validate_mesh(shape,stl,reference_bounds=None):
    m=trimesh.load_mesh(stl,process=True)
    box=np.array(reference_bounds or bounds(shape)).reshape(2,3);delta=float(np.max(np.abs(m.bounds-box)))
    result={'watertight':bool(m.is_watertight),'winding_consistent':bool(m.is_winding_consistent),'positive_volume':bool(m.volume>0),'bounds_error_mm':delta,'bounds_mm':m.bounds.tolist(),'triangles':len(m.faces),'volume_relative_error':abs(m.volume-shape.Volume())/shape.Volume()}
    indices=np.unique(np.linspace(0,len(m.faces)-1,min(300,len(m.faces)),dtype=int))
    distances=[cq.Vertex.makeVertex(*point).distance(shape) for point in m.triangles_center[indices]]
    result['surface_sample_count']=len(distances);result['max_sampled_surface_error_mm']=max(distances)
    # STEP's trimmed high-order surfaces have integration error; volume is a coarse sanity check.
    # The mm bound and sampled facet-to-CAD distances are separate dimensional checks.
    result['passed']=bool(result['watertight'] and result['winding_consistent'] and result['positive_volume'] and delta<.05 and max(distances)<.05 and result['volume_relative_error']<.01)
    return result
def run(request,out):
    out.mkdir(parents=True,exist_ok=True);progress(out,'Loading preserved editable sources')
    (out/'failure.json').unlink(missing_ok=True)
    source_path=Path(request.get('source_path',SOURCE));base_path=Path(request.get('working_base_path',BASE))
    if sha(source_path)!=SOURCE_HASH:raise ValueError('Original source hash changed')
    if request.get('working_base_hash') and sha(base_path)!=request['working_base_hash']:raise ValueError('Working base hash changed')
    # Each job carries its editable dependencies, so recovery does not depend on old workspace paths.
    for path,name in [(source_path,'source.step'),(base_path,'working-base.step')]:
        dest=out/name
        if path.resolve()!=dest.resolve():dest.write_bytes(path.read_bytes())
    source=cq.importers.importStep(str(source_path)).val();base=cq.importers.importStep(str(base_path)).val()
    if not base.isValid() or len(base.Solids())!=1:raise ValueError('Working source is invalid')
    faces=upper_faces(source);amount=request.get('amount_mm',0);kind=request['kind']
    if type(amount) not in (int,float) or not math.isfinite(amount) or not 0<=amount<=4:raise ValueError('Supported cumulative outward thickness is 0–4 mm')
    if kind not in ('baseline','thicken','fit_coupon'):raise ValueError('Unsupported trusted operation')
    if kind=='thicken' and (request.get('region')!=REGION or amount<=0):raise ValueError('Select the entire upper sections and a positive outward amount')
    shape=base;checks={'source_hash_verified':True,'unapproved_repair_disclosed':True}
    adds=[]
    use_accepted=kind=='fit_coupon' and request.get('accepted_path')
    if use_accepted:
        accepted=Path(request['accepted_path'])
        if sha(accepted)!=request.get('accepted_hash'):raise ValueError('Accepted version hash changed')
        shape=cq.importers.importStep(str(accepted)).val();checks['coupon_accepted_source_hash']=sha(accepted)
    if amount and not use_accepted:
        progress(out,'Regenerating both complete upper retaining sections')
        adds=[f.thicken(amount).toNURBS() for f in faces]
        if not all(a.isValid() for a in adds):raise ValueError('Invalid outward thickening')
        shape=base.fuse(*adds)
        progress(out,'Checking material preservation and target coverage')
        removed=base.cut(shape)
        checks['removed_mm3']=abs(removed.Volume(1e-10));checks['removed_valid']=removed.isValid()
        # The only construction inputs are the two complete source faces and their exact normal offsets.
        checks['target_count']=len(faces);checks['outward_offset_mm']=amount
        checks['target_descriptors']=[descriptor(f) for f in faces]
        checks['addition_valid']=all(a.isValid() for a in adds)
        checks['no_material_removed']=checks['removed_valid'] and checks['removed_mm3']<EPS
        # All changes must lie in the exact outward allowance; protected voids elsewhere cannot be filled.
        added=shape.cut(base);allowance=cq.Compound.makeCompound(adds);outside=added.cut(allowance)
        checks['outside_allowance_mm3']=abs(outside.Volume(1e-10));checks['outside_allowance_valid']=outside.isValid()
        checks['protected_outside_target']=checks['outside_allowance_valid'] and checks['outside_allowance_mm3']<EPS
        if not checks['no_material_removed'] or not checks['protected_outside_target']:raise ValueError('Protected geometry changed')
    if kind=='fit_coupon':
        progress(out,'Extracting one existing contact interface for a limited fit test')
        # Source-derived upper section envelope. Retain complete wall thickness/contact surface.
        bb=faces[0].BoundingBox();whole=shape.BoundingBox()
        cut=cq.Solid.makeBox(whole.xlen+2,bb.ylen+2*amount+2,whole.zmax-bb.zmin+1,cq.Vector(whole.xmin-1,bb.ymin-amount-1,bb.zmin))
        shape=shape.intersect(cut)
        checks['coupon_purpose']='One upper contact section only; check local charger contact/clearance. Not a retention, latch or strength test.'
    checks['valid_solid']=shape.isValid();checks['solid_count']=len(shape.Solids())
    if not shape.isValid() or len(shape.Solids())!=1:raise ValueError('Candidate must be one valid printable solid')
    progress(out,'Saving editable STEP and validating its round trip')
    step=out/'model.step';cq.exporters.export(shape,str(step));restored=cq.importers.importStep(str(step)).val()
    checks['roundtrip_valid']=restored.isValid();checks['roundtrip_volume_error']=abs(restored.Volume()-shape.Volume())
    checks['roundtrip_bounds_error_mm']=max(abs(a-b) for a,b in zip(bounds(shape),bounds(restored)))
    ab=shape.cut(restored);ba=restored.cut(shape)
    checks['roundtrip_difference_mm3']=abs(ab.Volume(1e-10))+abs(ba.Volume(1e-10))
    checks['roundtrip_difference_valid']=ab.isValid() and ba.isValid()
    if not checks['roundtrip_valid'] or not checks['roundtrip_difference_valid'] or checks['roundtrip_difference_mm3']>EPS or checks['roundtrip_bounds_error_mm']>.001:raise ValueError('Editable source round trip failed')
    progress(out,'Generating and independently checking the STL')
    linear=.005 if kind=='fit_coupon' else .02;angular=.05 if kind=='fit_coupon' else .1
    # Capture CAD bounds before meshing: OCC's cached display triangulation can enlarge its later box.
    cad_bounds=bounds(restored)
    BRepTools.Clean_s(restored.wrapped);stl=out/'model.stl';restored.exportStl(str(stl),tolerance=linear,angularTolerance=angular,relative=False)
    checks['mesh']=validate_mesh(restored,stl,cad_bounds)
    ext=np.array(cad_bounds)[3:]-np.array(cad_bounds)[:3]
    checks['build_volume_pass']=bool(all(ext<=np.array([238,256,250]))) # conservative keepout-safe X width
    if not checks['mesh']['passed'] or not checks['build_volume_pass']:
        (out/'failed-checks.json').write_text(json.dumps(checks,indent=2));raise ValueError('STL validation/build-volume check failed')
    progress(out,'Building face-linked display geometry')
    view=mesh_view(restored,sha(step));(out/'view.json').write_text(json.dumps(view,separators=(',',':')))
    # Source region overlays are target references, never an accepted geometry replacement.
    target=[]
    for f in faces:
        v,t=f.tessellate(.15,.15);target.append({'id':face_key(f),'positions':[list(p.toTuple()) for p in v],'triangles':t})
    report={'schema':1,'passed':True,'kind':kind,'amount_mm':amount,'region':REGION,'source_hash':SOURCE_HASH,'working_base_hash':sha(base_path),'model_hash':sha(step),'stl_hash':sha(stl),'checks':checks,'region_overlay':target,'warnings':['Source repair is not physically approved.','PETG fit, latch function, strength and actual-device access remain untested.','Full wall-thickness/overhang analysis is not a strength certification.'],'parameters':{'units':'mm','stl_linear_tolerance_mm':.02,'stl_angular_tolerance_radians':.1,'numeric_lock_tolerance_mm3':EPS}}
    report['parameters'].update(stl_linear_tolerance_mm=linear,stl_angular_tolerance_radians=angular)
    (out/'report.json').write_text(json.dumps(report,indent=2));progress(out,'Validated candidate ready for review')
    return report
if __name__=='__main__':
    request=json.loads(Path(sys.argv[1]).read_text());out=Path(sys.argv[2])
    try:run(request,out)
    except Exception as exc:
        out.mkdir(parents=True,exist_ok=True);(out/'failure.json').write_text(json.dumps({'error':str(exc)}));raise
