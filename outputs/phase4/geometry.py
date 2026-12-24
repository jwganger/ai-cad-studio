"""Bounded editable family operations; imported mating geometry is never rescaled."""
import sys,json,math,hashlib
from pathlib import Path
import cadquery as cq
import numpy as np
import trimesh
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'outputs/phase2'))
from geometry_worker import bounds,validate_mesh,mesh_view

def sha(path):return hashlib.sha256(Path(path).read_bytes()).hexdigest()
def number(value,lo,hi):
    if type(value) not in (int,float) or not math.isfinite(value) or not lo<=value<=hi:raise ValueError('Dimension outside supported physical bounds')
    return value

def backing_face(core):
    box=bounds(core);axis=int(np.argmin(np.array(box[3:])-np.array(box[:3])))
    faces=[]
    for f in core.Faces():
        if f.geomType()!='PLANE':continue
        n=f.normalAt().toTuple();c=f.Center().toTuple()
        if abs(n[axis])>.999999 and min(abs(c[axis]-box[axis]),abs(c[axis]-box[axis+3]))<.001:faces.append(f)
    if not faces:raise ValueError('No unambiguous planar backing surface; preserve this source for reconstruction review')
    face=max(faces,key=lambda f:f.Area())
    return face,axis

def concept(d):
    w=number(d['width_mm'],5,220);length=number(d['depth_mm'],5,220)
    gap=number(d['clearance_mm'],0,3);wall=number(d['wall_mm'],1,10)
    # A minimal open-ended interface coupon, not a complete battery latch or production holder.
    rail=number(d.get('interface_height_mm',6),2,20);inside=w+2*gap
    base=cq.Workplane('XY').box(inside+2*wall,length,wall,centered=(True,True,False))
    for x in [-(inside+wall)/2,(inside+wall)/2]:
        base=base.union(cq.Workplane('XY').box(wall,length,rail,centered=(True,True,False)).translate((x,0,wall)))
    return base.val()

def run(d,out):
    out=Path(out);out.mkdir(parents=True,exist_ok=True)
    if d['mode']=='new':
        if d.get('device'):
            from device_design import mount
            core=mount(d['device'])
        else:core=concept(d['dimensions'])
        source=None
    else:
        source=Path(d['source_path'])
        if sha(source)!=d['source_hash']:raise ValueError('Source hash changed')
        core=cq.importers.importStep(str(source)).val()
    if not core.isValid() or len(core.Solids())!=1:raise ValueError('Editable base must be one valid solid; reconstruction required')
    t=number(d.get('backing_mm',0),0,30)
    rib=number(d.get('rib_mm',0),0,6)
    face,axis=backing_face(core);normal=face.normalAt().toTuple()
    shape=core
    if t:
        extension=face.thicken(t)
        if not extension.isValid():raise ValueError('Backing extension is invalid')
        shape=core.fuse(extension).clean()
    if rib:
        # Separate upper/outer-edge reinforcement feature. Intersect the exact face
        # extrusion, so its existing hole paths remain open through the reinforcement.
        extent=face.thicken(t+rib);eb=bounds(extent);along=2 if axis!=2 else 1
        eb[along]=eb[along]+.65*(eb[along+3]-eb[along])
        mask=cq.Solid.makeBox(*[max(.001,eb[i+3]-eb[i]) for i in range(3)],cq.Vector(*eb[:3]))
        support=extent.intersect(mask)
        if not support.Solids():raise ValueError('No compatible attachment for the selected reinforcement')
        shape=shape.fuse(support).clean()
    device_checks=None
    if d.get('device'):
        from device_design import assemble
        shape,device_checks=assemble(core,d['device'],t,rib)
    if not shape.isValid() or len(shape.Solids())!=1:raise ValueError('Combination did not produce a valid connected solid')
    # Protect material AND voids throughout the complete original envelope.
    box=bounds(core);protect=cq.Solid.makeBox(box[3]-box[0],box[4]-box[1],box[5]-box[2],cq.Vector(*box[:3]))
    removed=core.cut(shape);addition=shape.cut(core);added=addition.intersect(protect) if addition.Solids() else addition
    removed_volume=abs(removed.Volume(1e-10));intrusion=abs(added.Volume(1e-10))
    if not removed.isValid() or not added.isValid() or removed_volume>1e-4 or intrusion>1e-3:raise ValueError('Protected interface material or voids changed')
    cb=bounds(shape);ext=[cb[i+3]-cb[i] for i in range(3)]
    if any(v>limit for v,limit in zip(ext,[238,256,250])):raise ValueError('Candidate exceeds configured build space; splitting belongs to Phase 5')
    step=out/'model.step';cq.exporters.export(shape,str(step));restored=cq.importers.importStep(str(step)).val()
    a=shape.cut(restored);b=restored.cut(shape);difference=abs(a.Volume(1e-10))+abs(b.Volume(1e-10))
    if not restored.isValid() or not a.isValid() or not b.isValid() or difference>1e-3:raise ValueError('Editable STEP roundtrip changed geometry')
    stl=out/'model.stl';restored.exportStl(str(stl),tolerance=.015,angularTolerance=.08,relative=False)
    mesh=validate_mesh(restored,stl,cb)
    if not mesh['passed']:raise ValueError('STL dimension or manifold validation failed')
    # Retain the exact imported bytes, not a re-export masquerading as the original.
    if source:(out/'core.step').write_bytes(source.read_bytes())
    else:cq.exporters.export(core,str(out/'core.step'))
    view=mesh_view(restored,sha(step))
    if device_checks:
        view['device']=device_checks.pop('device_view')
        view['keep_clear']=device_checks.pop('keep_clear_views')
    for f in view['faces']:f['region']='family.interface' if f['descriptor']['bounds'][axis]>=box[axis]-.001 and f['descriptor']['bounds'][axis+3]<=box[axis+3]+.001 else 'family.backing'
    (out/'view.json').write_text(json.dumps(view))
    report={'passed':True,'worker':'family-v1','kind':'family','model_hash':sha(step),'stl_hash':sha(stl),'core_hash':sha(out/'core.step'),'backing_mm':t,'checks':{'protected_removed_mm3':removed_volume,'protected_void_intrusion_mm3':intrusion,'roundtrip_difference_mm3':difference,'mesh':mesh,'build_volume_pass':True,'connected_solid':True},'source_bounds':box,'bounds':cb,'backing_normal':normal,'warnings':['Physical fit, retention and load strength are untested.','Backing extensions may require a project-only longer-fastener exception; hardware review required.' if t else 'Minimum interface or original source; no production approval.'],'parameters':{'units':'mm','stl_linear_tolerance_mm':.015}}
    report['rib_mm']=rib
    report['dimensions']=d.get('dimensions')
    report['device']=d.get('device')
    if device_checks:
        report['checks']['device']=device_checks
        report['warnings'][1]='Mounting holes and core stay fixed. Review fastener length and attachment suitability before approval.'
        report['warnings']+=['Complete holder with open-top removal and a retaining front lip. Fit, load capacity and retention require physical tests.','Print orientation must put layer bonds and mounting loads under review; no slicer profile has been selected.']
    (out/'report.json').write_text(json.dumps(report));return report

if __name__=='__main__':
    out=Path(sys.argv[2])
    try:print(json.dumps(run(json.loads(Path(sys.argv[1]).read_text()),out)))
    except Exception as e:
        out.mkdir(parents=True,exist_ok=True);(out/'failure.json').write_text(json.dumps({'error':str(e)}));raise
