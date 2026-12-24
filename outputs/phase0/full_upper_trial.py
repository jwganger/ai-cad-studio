"""Corrected visual proposal: thicken the two full upper outer surfaces, not lower bands."""
import cadquery as cq,json,hashlib,time,numpy as np,trimesh
from pathlib import Path
from OCP.BRepTools import BRepTools
from normalization_checks import compare
root=Path(__file__).resolve().parents[2];out=root/'work/full-upper-trial';out.mkdir(exist_ok=True)
src=root/'outputs/phase0/source-evidence/components/DCB115_Hanger_2_DCB115_Hanger_body_1.step'
h=hashlib.sha256(src.read_bytes()).hexdigest();s=cq.importers.importStep(str(src)).val()
base=cq.importers.importStep(str(root/'work/crescent-sewn/UNAPPROVED.step')).val()
# Unique version-bound broad outer surfaces of both upper retaining sections.
faces=[f for f in s.Faces() if f.geomType()=='BSPLINE' and 629<f.Area()<631 and f.Center().z>39 and (f.Center().y<-135 or f.Center().y>-15)]
assert len(faces)==2 and h=='afb915a42c9d7e0bcfe90aee0e32c478216b1355283bba2ccec173c22ff7511d'
r={'request':'entire upper curved retaining sections above former orange bands, 2 mm thicker outward','status':'unapproved visual proposal','amount_mm':2,'original_unchanged':True,'lower_band_proposal_superseded':True,'selected_surfaces':len(faces),'source_sha256':h}
t=time.time();adds=[f.thicken(2).toNURBS() for f in faces];assert all(a.isValid() for a in adds)
proposal=base.fuse(*adds);print('fused',proposal.isValid(),len(proposal.Solids()),time.time()-t,flush=True)
r.update(valid=proposal.isValid(),solids=len(proposal.Solids()));assert r['valid'] and r['solids']==1
p=out/'UNAPPROVED_full_upper_2mm.step';cq.exporters.export(proposal,str(p))
restored=cq.importers.importStep(str(p)).val();BRepTools.Clean_s(restored.wrapped)
restored.exportStl(str(out/'proposal_INTERNAL_ONLY.stl'),tolerance=.02,angularTolerance=.1,relative=False)
m=trimesh.load_mesh(out/'proposal_INTERNAL_ONLY.stl');r['mesh']={'watertight':bool(m.is_watertight),'winding_consistent':bool(m.is_winding_consistent),'bad_edges':int((np.bincount(m.edges_unique_inverse)!=2).sum())}
for i,a in enumerate(adds):
 cq.exporters.export(a,str(out/f'addition_{i}.step'));a.exportStl(str(out/f'addition_{i}_INTERNAL_ONLY.stl'),tolerance=.02,angularTolerance=.1,relative=False)
print('mesh',r['mesh'],flush=True)
(out/'interim.json').write_text(json.dumps(r,indent=2))
removed=base.cut(proposal);r['removed_mm3']=abs(removed.Volume(1e-10));r['removed_valid']=removed.isValid()
r['roundtrip']=compare(proposal,restored)
r['source_unchanged']=hashlib.sha256(src.read_bytes()).hexdigest()==h
r['passed']=r['valid'] and r['solids']==1 and r['mesh']['watertight'] and r['mesh']['winding_consistent'] and r['removed_valid'] and r['removed_mm3']<1e-5 and r['roundtrip']['valid'] and r['roundtrip']['volume_mm3']<1e-5 and r['source_unchanged']
r['limitations']=['Source repair remains unapproved.','Physical fit, smooth lower transition and strength remain untested.','Monitor visual only; no printing.'];r['elapsed_seconds']=time.time()-t
(root/'outputs/phase0/full-upper-results.json').write_text(json.dumps(r,indent=2));print(json.dumps(r),flush=True)
raise SystemExit(0 if r['passed'] else 1)
