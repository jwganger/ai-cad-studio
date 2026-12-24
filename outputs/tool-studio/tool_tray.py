"""Deterministic, dimensioned open tray for a saved rectangular tool."""
import json, math, hashlib
from pathlib import Path
from tool_store import ReleaseStore, IntegrityError, current, uid, now, canonical

def parameters(a):
    result={}
    for key,default,low,high in [('clearance',.5,.1,5),('wall',2,1,10),('base',2,1,10),('height',15,2,200)]:
        value=a.get(key,default)
        if type(value) not in (int,float) or not math.isfinite(value) or not low<=value<=high:
            raise IntegrityError(f'{key.capitalize()} must be between {low} and {high} mm')
        result[key]=value
    return result

def run(root,d,a,out):
    # Use OCCT directly: no optional rendering/VTK dependency is needed for CAD.
    from OCP.BRepPrimAPI import BRepPrimAPI_MakeBox
    from OCP.BRepAlgoAPI import BRepAlgoAPI_Cut, BRepAlgoAPI_Common
    from OCP.BRepCheck import BRepCheck_Analyzer
    from OCP.BRepGProp import BRepGProp
    from OCP.GProp import GProp_GProps
    from OCP.STEPControl import STEPControl_Writer, STEPControl_Reader, STEPControl_AsIs
    from OCP.BRepMesh import BRepMesh_IncrementalMesh
    from OCP.StlAPI import StlAPI_Writer
    from OCP.BRep import BRep_Tool
    from OCP.TopExp import TopExp_Explorer
    from OCP.TopAbs import TopAbs_FACE, TopAbs_REVERSED, TopAbs_SOLID
    from OCP.TopoDS import TopoDS
    from OCP.TopLoc import TopLoc_Location
    from OCP.gp import gp_Pnt
    from OCP.Bnd import Bnd_Box
    from OCP.BRepBndLib import BRepBndLib
    import trimesh
    p=parameters(a);target=d.get('target_tool')
    if not target or d.get('accessory_mode')!='scratch':raise IntegrityError('Create an accessory from scratch first')
    if not target.get('scale_confirmed'):raise IntegrityError('Confirm the saved tool scale before building a tray')
    if d.get('proposal'):raise IntegrityError('Keep or reject the existing preview first')
    out=Path(out);out.mkdir(parents=True,exist_ok=True)
    s=ReleaseStore(root)
    try:(out/'target.step').write_bytes(s.asset(target['assets']['model.step']))
    finally:s.close()
    def read_step(path):
        reader=STEPControl_Reader()
        if int(reader.ReadFile(str(path)))!=1:raise IntegrityError('Unable to read CAD')
        reader.TransferRoots();return reader.OneShape()
    def volume(shape):
        props=GProp_GProps();BRepGProp.VolumeProperties_s(shape,props);return props.Mass()
    def bounds(shape):
        b=Bnd_Box();BRepBndLib.AddOptimal_s(shape,b,False,False);return list(b.Get())
    original=read_step(out/'target.step');b=bounds(original);x,y,z,X,Y,Z=b
    if abs(volume(original)-(X-x)*(Y-y)*(Z-z))>1e-3:
        raise IntegrityError('This first tray workflow supports solid rectangular objects. Choose the rectangular test object.')
    if p['height']>Z-z:raise IntegrityError('Tray wall height must not exceed the object height')
    c,w,f,h=p['clearance'],p['wall'],p['base'],p['height']
    box=lambda lo,hi:BRepPrimAPI_MakeBox(gp_Pnt(*lo),gp_Pnt(*hi)).Shape()
    outer=box([x-c-w,y-c-w,z-f],[X+c+w,Y+c+w,z+h])
    inner=box([x-c,y-c,z],[X+c,Y+c,z+h+1])
    tray=BRepAlgoAPI_Cut(outer,inner).Shape()
    if not BRepCheck_Analyzer(tray).IsValid():raise IntegrityError('Tray is not a valid solid')
    ex=TopExp_Explorer(tray,TopAbs_SOLID);count=0
    while ex.More():count+=1;ex.Next()
    if count!=1:raise IntegrityError('Tray must be one connected solid')
    overlap=volume(BRepAlgoAPI_Common(tray,original).Shape())
    if overlap>1e-5:raise IntegrityError('Tray intersects the reference object')
    expected=((X-x+2*c+2*w)*(Y-y+2*c+2*w)*(h+f)-(X-x+2*c)*(Y-y+2*c)*h)
    if abs(volume(tray)-expected)>1e-3:raise IntegrityError('Tray dimensions failed verification')
    writer=STEPControl_Writer();writer.Transfer(tray,STEPControl_AsIs)
    if int(writer.Write(str(out/'model.step')))!=1:raise IntegrityError('STEP export failed')
    again=read_step(out/'model.step')
    if not BRepCheck_Analyzer(again).IsValid() or abs(volume(again)-expected)>1e-3:raise IntegrityError('STEP round-trip failed')
    BRepMesh_IncrementalMesh(tray,.05)
    if not StlAPI_Writer().Write(tray,str(out/'model.stl')):raise IntegrityError('STL export failed')
    mesh=trimesh.load_mesh(out/'model.stl')
    if not mesh.is_watertight or not mesh.is_winding_consistent or abs(mesh.volume-expected)>.01:raise IntegrityError('STL validation failed')
    faces=[];ex=TopExp_Explorer(tray,TopAbs_FACE)
    while ex.More():
        face=TopoDS.Face_s(ex.Current());loc=TopLoc_Location();tri=BRep_Tool.Triangulation_s(face,loc)
        positions=[]
        for i in range(1,tri.NbNodes()+1):
            v=tri.Node(i).Transformed(loc.Transformation());positions.append([v.X(),v.Y(),v.Z()])
        triangles=[]
        for i in range(1,tri.NbTriangles()+1):
            ids=[j-1 for j in tri.Triangle(i).Get()]
            triangles.append(ids[::-1] if face.Orientation()==TopAbs_REVERSED else ids)
        props=GProp_GProps();BRepGProp.SurfaceProperties_s(face,props);center=props.CentreOfMass()
        desc={'kind':'PLANE','area':round(props.Mass(),5),'center':[round(v,5) for v in [center.X(),center.Y(),center.Z()]],'bounds':[round(v,5) for v in bounds(face)]}
        ident=hashlib.sha256(json.dumps(desc,sort_keys=True).encode()).hexdigest()[:24]
        faces.append({'id':ident,'descriptor':desc,'positions':positions,'triangles':triangles});ex.Next()
    sha=lambda n:hashlib.sha256((out/n).read_bytes()).hexdigest()
    view={'schema':1,'units':'mm','bounds':bounds(tray),'source_hash':sha('model.step'),'faces':faces}
    report={'passed':True,'solids':1,'overlap_mm3':overlap,'volume_mm3':expected,'watertight':True,'physical_fit_verified':False,'insertion':'Open vertical cavity; constant clearance on all four sides'}
    recipe={'family':'rectangular_open_tray_v1','parameters':p,'target_revision':target['revision'],'target_bounds':b}
    for name,data in [('view.json',view),('report.json',report),('recipe.json',recipe)]: (out/name).write_text(canonical(data))
    s=ReleaseStore(root)
    try:assets={n:s.put((out/n).read_bytes()) for n in ['model.step','model.stl','view.json','report.json','recipe.json']}
    finally:s.close()
    revision={'id':uid(),'created':now(),'assets':assets,'features':[],'base_asset':assets['model.step'],'bounds':view['bounds'],'scaled':True,'note':f'Open tray: {c} mm clearance per side, {w} mm walls, {f} mm base, {h} mm wall height.','unknowns':['Physical print fit and strength remain untested.']}
    return {'kind':'tray','base':d['current'],'revision':revision,'holder_position':{'rotation':[0,0,0],'translation':[0,0,0]},'starting_position':{'rotation':[0,0,0],'translation':[0,0,0]},'starting_candidate':'rectangular-tray','scale':{'factor':1,'units':'mm','origin':'Saved target CAD dimensions'}}, {'parameters':p,'checks':report}
