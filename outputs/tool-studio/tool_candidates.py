"""Deterministic library screening. Estimates, never a mating-feature certification."""
import io,itertools,json,re
import numpy as np
from scipy.spatial import cKDTree
from scipy.spatial.transform import Rotation
from tool_store import *

def candidates(s,d):
    rows=[]
    for r in s.db.execute('SELECT id,source_name,source_format,source_hash FROM library ORDER BY source_name'):
        name=r['source_name'].lower()
        if 'battery' in name and any(w in name for w in ['hanger','holder','mount']) and not any(w in name for w in ['clasp','lid','latch','pin.']):
            rows.append({'id':'library:'+r['id'],'name':r['source_name'],'format':r['source_format'].lower(),'asset':r['source_hash']})
    for src in d['sources']:
        if src['mime'] in ['application/step','model/step','model/stl']:
            rows.append({'id':'source:'+src['id'],'name':src['name'],'format':'stl' if src['mime']=='model/stl' else 'step','asset':src['asset']})
    for item in all_tools(s):
        if item.get('kind')=='accessory' and item['id']!=d['id']:
            rev=current(read(s,item['id']))
            if rev:rows.append({'id':'project:'+item['id']+':'+rev['id'],'name':item['name'],'format':'step','asset':rev['assets']['model.step']})
    seen=set();unique=[]
    for r in rows:
        if r['asset'] not in seen:seen.add(r['asset']);unique.append(r)
    return unique

def load_mesh(raw,fmt,out):
    import trimesh
    if fmt=='stl':return trimesh.load_mesh(io.BytesIO(raw),file_type='stl',process=True)
    if fmt not in ['step','stp']:raise ValueError('Requires STEP or STL export for geometry comparison')
    from OCP.STEPControl import STEPControl_Reader
    from OCP.BRepMesh import BRepMesh_IncrementalMesh
    from OCP.TopExp import TopExp_Explorer
    from OCP.TopAbs import TopAbs_FACE,TopAbs_REVERSED
    from OCP.TopoDS import TopoDS
    from OCP.TopLoc import TopLoc_Location
    from OCP.BRep import BRep_Tool
    p=out/'candidate.step';p.write_bytes(raw);reader=STEPControl_Reader()
    if int(reader.ReadFile(str(p)))!=1:raise ValueError('Unable to read STEP')
    reader.TransferRoots();shape=reader.OneShape();BRepMesh_IncrementalMesh(shape,.15,False,.15,False)
    vertices=[];faces=[];ex=TopExp_Explorer(shape,TopAbs_FACE)
    while ex.More():
        face=TopoDS.Face_s(ex.Current());loc=TopLoc_Location();tri=BRep_Tool.Triangulation_s(face,loc)
        if tri is not None:
            start=len(vertices)
            for i in range(1,tri.NbNodes()+1):
                v=tri.Node(i).Transformed(loc.Transformation());vertices.append([v.X(),v.Y(),v.Z()])
            for i in range(1,tri.NbTriangles()+1):
                indices=list(tri.Triangle(i).Get())
                if face.Orientation()==TopAbs_REVERSED:indices.reverse()
                faces.append([start+n-1 for n in indices])
        ex.Next()
    return trimesh.Trimesh(vertices=vertices,faces=faces,process=True)

def compare(mesh,target,pitch):
    """Compare nearby seating positions using solid interference and surface proximity."""
    if not mesh.is_volume:raise ValueError('Mesh is not a closed, consistently oriented solid')
    if not np.isfinite(mesh.vertices).all() or max(mesh.extents)>2000:raise ValueError('Invalid or oversized geometry')
    hv=mesh.voxelized(pitch).fill().points
    tv=target.voxelized(pitch).fill().points
    if len(hv)>200000 or len(tv)>200000:raise ValueError('Geometry exceeds comparison limit')
    # Deterministic bounded samples keep ranking responsive for dense saved meshes.
    hv=hv[::max(1,int(np.ceil(len(hv)/2500)))]
    tree=cKDTree(tv);best=None
    hcenter=mesh.bounds.mean(axis=0);tc=target.bounds.mean(axis=0)
    for perm in itertools.permutations(range(3)):
      for signs in itertools.product([-1,1],repeat=3):
        R=np.eye(3)[list(perm)]*np.array(signs)[:,None]
        if np.linalg.det(R)<.9:continue
        extent=np.abs(R)@target.extents
        for fraction in itertools.product([-.5,0,.5],repeat=3):
          translation=hcenter-R@tc+np.array(fraction)*np.abs(mesh.extents-extent)
          # Sample hanger material in the battery coordinate system.
          points=(hv-translation)@R
          distance,_=tree.query(points,workers=1)
          overlap=float(np.mean(distance<pitch*.65))
          near=float(np.mean(distance<pitch*1.8))
          ratios=mesh.extents/np.maximum(extent,1e-6)
          size_penalty=float(np.mean(np.maximum(np.abs(np.log(ratios))-.7,0)))
          cost=overlap*65+(1-near)*20+min(size_penalty,2)*12
          if best is None or cost<best['cost']:
            best={'cost':cost,'overlap_fraction':overlap,'near_fraction':near,'position':{'translation':translation.tolist(),'rotation':Rotation.from_matrix(R).as_euler('xyz',degrees=True).tolist()}}
    return best

def search(root,d,out):
    target=d.get('target_tool')
    if not target:raise IntegrityError('Open an accessory project first')
    s=ReleaseStore(root)
    try:
        records=candidates(s,d);raw_target=s.asset(target['assets']['model.stl'])
        files=[(r,s.asset(r['asset'])) for r in records if r['format'] in ['stl','step','stp']]
    finally:s.close()
    targetmesh=load_mesh(raw_target,'stl',out)
    pitch=max(float(max(targetmesh.extents))/30,.5)
    results=[];skipped=[{'name':r['name'],'reason':'Export STEP or STL to compare this format'} for r in records if r['format'] not in ['stl','step','stp']]
    for r,raw in files:
      try:
        mesh=load_mesh(raw,r['format'],out);fit=compare(mesh,targetmesh,pitch)
        editable=r['format'] in ['step','stp'] or len(mesh.faces)<=12000
        penalty=0 if r['format'] in ['step','stp'] else 8 if editable else 30
        results.append({**r,**fit,'cost':round(fit['cost']+penalty,2),'editable':editable,'triangles':len(mesh.faces),'dimensions':mesh.extents.tolist(),'reasons':[f"Estimated material interference: {fit['overlap_fraction']*100:.1f}% of hanger",'Editable STEP solid' if r['format'] in ['step','stp'] else 'STL can be converted to an editable solid' if editable else 'STL exceeds editable import limit; obtain STEP','Rail fit, latch clearance, mounting holes and wall thickness still require detailed review.']})
      except Exception as e:skipped.append({'name':r['name'],'reason':str(e)[:180]})
    results.sort(key=lambda r:(not r['editable'],r['cost'],r['name']))
    return {'created':now(),'target_revision':target['revision'],'scale_confirmed':target['scale_confirmed'],'pitch':pitch,'results':results,'skipped':skipped,'note':'Preliminary geometric ranking of saved battery hangers and uploaded CAD. Lower change index favors less sampled interference, nearby material and editable files. 24 orientations and 27 seating positions are compared; placement is a suggestion. Rails, latch action, mounting holes, strength and insertion paths are not automatically verified. No rescaling is applied; confirm battery scale before relying on physical fit.'}
