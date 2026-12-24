"""Unapproved Phase 0 region-edit trial. Never modifies source or approved work.

2 mm outward radial reinforcement is restricted to the measured transition
band beneath the two tallest curved ends. This is an architecture proof,
not a final blended/strength-approved product revision.
"""
import hashlib,json,math,time
from pathlib import Path
import cadquery as cq
from OCP.BRepAdaptor import BRepAdaptor_Surface
from OCP.BRepTools import BRepTools
from normalization_checks import normalize,compare

ROOT=Path(__file__).resolve().parents[2]
OUT=ROOT/'work/repaired-dcb-outward-trial'
OUT.mkdir(exist_ok=True)
REPORT=Path(__file__).resolve().parent/'repaired-dcb-outward-results.json'
SOURCE=ROOT/'outputs/phase0/source-evidence/components/DCB115_Hanger_2_DCB115_Hanger_body_1.step'
SOURCE_HASH='afb915a42c9d7e0bcfe90aee0e32c478216b1355283bba2ccec173c22ff7511d'
EPS=1e-5 # Numerical trial threshold, not an approved physical tolerance.

def select(source):
    # Source-measured descriptor, bound to the archived version/hash.
    selected=[]
    for f in source.Faces():
        if f.geomType()!='CYLINDER': continue
        a=BRepAdaptor_Surface(f.wrapped)
        if abs(a.Cylinder().Radius()-26.6405624721687)<1e-7 and abs(f.BoundingBox().zmax-33.5)<1e-5:
            selected.append(a)
    if len(selected)!=2:
        raise ValueError('Expected exactly two version-bound curved base surfaces; target is ambiguous.')
    return sorted(selected,key=lambda a:a.Cylinder().Location().Y())

def allowance(surface,amount,z0,z1):
    if not math.isfinite(amount) or amount<=0: raise ValueError('Positive finite outward amount required')
    cy=surface.Cylinder();o=cy.Location();r=cy.Radius()
    us=[surface.FirstUParameter(),(surface.FirstUParameter()+surface.LastUParameter())/2,surface.LastUParameter()]
    def points(radius):
        result=[]
        for u in us:
            p=surface.Value(u,0)
            result.append(cq.Vector(o.X()+(p.X()-o.X())*radius/r,o.Y()+(p.Y()-o.Y())*radius/r,z0))
        return result
    inner=points(r);outer=points(r+amount)
    edges=[cq.Edge.makeThreePointArc(*outer),cq.Edge.makeLine(outer[-1],inner[-1]),
           cq.Edge.makeThreePointArc(*inner[::-1]),cq.Edge.makeLine(inner[0],outer[0])]
    wire=cq.Wire.assembleEdges(edges)
    solid=cq.Solid.extrudeLinear(wire,[],cq.Vector(0,0,z1-z0))
    return solid.toNURBS()

def trial(base,surfaces,amount,z0,z1):
    additions=[allowance(s,amount,z0,z1) for s in surfaces]
    changed=base.fuse(*additions)
    return changed,additions

def main():
    started=time.perf_counter()
    assert hashlib.sha256(SOURCE.read_bytes()).hexdigest()==SOURCE_HASH
    source=cq.importers.importStep(str(SOURCE)).val()
    base=cq.importers.importStep(str(ROOT/'work/crescent-sewn/UNAPPROVED.step')).val()
    assert base.isValid() and len(base.Solids())==1
    surfaces=select(source)
    # The broad upper ledge gives the lower transition seam, rather than a guessed height.
    seams=[f for f in source.Faces() if f.geomType()=='PLANE' and 28.99<f.Center().z<29.01 and f.Area()>800]
    if len(seams)!=1: raise ValueError('Lower transition seam is ambiguous')
    z0=seams[0].Center().z;z1=33.5
    proposal,adds=trial(base,surfaces,2,z0,z1)
    report={'status':'unapproved feasibility proposal on a separately repaired source', 'repair_evidence':'crescent-sewn-results.json','source_sha256':SOURCE_HASH,
      'owner_target':'the base of the two highest curves','outward_mm':2,
      'transition_z_mm':[z0,z1],'selected_regions':len(surfaces),
      'valid':proposal.isValid(),'solids':len(proposal.Solids()),
      'base_volume_mm3':base.Volume(1e-10),'proposal_volume_mm3':proposal.Volume(1e-10),
      'limitations':['No strength/fit approval.','A smooth blend above the local band remains unproven.',
                    'Source normalization still needs independent physical/interface acceptance.']}
    REPORT.write_text(json.dumps(report,indent=2)); print('constructed',json.dumps(report),flush=True)
    assert report['valid'] and report['solids']==1
    removed=base.cut(proposal);added=proposal.cut(base)
    allowed=cq.Compound.makeCompound(adds)
    report['removed']={'valid':removed.isValid(),'volume_mm3':abs(removed.Volume(1e-10))}
    report['addition_difference']=compare(added,allowed)
    report['expected_added_volume_mm3']=sum((s.LastUParameter()-s.FirstUParameter())*((s.Cylinder().Radius()+2)**2-s.Cylinder().Radius()**2)*(z1-z0)/2 for s in surfaces)
    report['actual_added_volume_mm3']=added.Volume(1e-10)
    path=OUT/'UNAPPROVED_DCB115_outward_2mm.step'
    cq.exporters.export(proposal,str(path))
    restored=cq.importers.importStep(str(path)).val()
    report['roundtrip']=compare(proposal,restored)
    report['restored_valid']=restored.isValid()
    for label,shape in [('baseline',base),('proposal',proposal),('addition',allowed)]:
        # Tessellation is derived from an isolated, saved candidate, with no shared cached mesh.
        export_step=OUT/(label+'_EXPORT_SOURCE.step')
        cq.exporters.export(shape,str(export_step))
        isolated=cq.importers.importStep(str(export_step)).val()
        assert isolated.isValid() and len(isolated.Solids())==len(shape.Solids())
        BRepTools.Clean_s(isolated.wrapped)
        isolated.exportStl(str(OUT/(label+'_INTERNAL_ONLY.stl')),tolerance=0.02,angularTolerance=0.1,relative=False)
        assert isolated.isValid()
    import trimesh
    mesh=trimesh.load_mesh(OUT/'proposal_INTERNAL_ONLY.stl')
    report['internal_stl']={'watertight':bool(mesh.is_watertight),'winding_consistent':bool(mesh.is_winding_consistent),
       'relative_volume_error':abs(mesh.volume-proposal.Volume(1e-10))/proposal.Volume(1e-10),
       'bounds_mm':mesh.bounds.tolist()}
    regenerated,_=trial(base,surfaces,3,z0,z1)
    report['regenerated_3mm']={'valid':regenerated.isValid(),'solids':len(regenerated.Solids()),'volume_mm3':regenerated.Volume(1e-10)}
    report['source_unchanged']=hashlib.sha256(SOURCE.read_bytes()).hexdigest()==SOURCE_HASH
    report['numerical_checks_passed']=all([report['removed']['valid'],report['removed']['volume_mm3']<EPS,
       report['addition_difference']['valid'],report['addition_difference']['volume_mm3']<EPS,
       report['roundtrip']['valid'],report['roundtrip']['volume_mm3']<EPS,report['restored_valid'],
       report['internal_stl']['watertight'],report['internal_stl']['winding_consistent'],
       regenerated.isValid(),len(regenerated.Solids())==1,report['source_unchanged']])
    report['elapsed_seconds']=time.perf_counter()-started
    REPORT.write_text(json.dumps(report,indent=2)); print(json.dumps(report),flush=True)
    return report['numerical_checks_passed']

if __name__=='__main__':
    raise SystemExit(0 if main() else 1)
