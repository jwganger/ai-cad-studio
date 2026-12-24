"""Document-scoped construction references, with revision checks and recovery copies."""
import hashlib,json,threading,time
from pathlib import Path
from tool_store import IntegrityError,Conflict,read,current
from construction_geometry import build
_lock=threading.Lock()

def source(s,key):
 if not isinstance(key,str):raise IntegrityError('Choose a design first')
 if key.startswith('project:'):
  d=read(s,key[8:]);r=current(d)
  return (r['assets']['model.step'] if r else None),'step'
 if key.startswith('product:'):
  from product_library import record
  r=record(s,key[8:]);return r['source_hash'],r['source_format']
 raise IntegrityError('Unknown design scope')

def location(s,key):
 source(s,key)
 return s.root/'construction'/(hashlib.sha256(key.encode()).hexdigest()+'.json')

def get(s,key):
 path=location(s,key)
 if path.exists():
  doc=json.loads(path.read_text(encoding='utf-8'));doc['references']=resolved(s,key,doc['references']);return doc
 return {'key':key,'version':0,'references':[],'active':None}

def resolved(s,key,refs):
 from dimension_expressions import resolve,values
 parameters={}
 if key.startswith('project:'):
  revision=current(read(s,key[8:]));parameters=values((revision or {}).get('manual',{}).get('operations',[]))
 return build([resolve(ref,parameters) for ref in refs])

def save(s,data):
 key=data['key'];path=location(s,key)
 refs=resolved(s,key,data.get('references',[]));active=data.get('active')
 valid={r['id'] for r in refs}|{r['id']+':'+axis for r in refs if r['type']=='ucs' for axis in ['XY','XZ','YZ']}|{'XY','XZ','YZ',None}
 if active not in valid:raise IntegrityError('Active reference no longer exists')
 with _lock:
  old=get(s,key)
  if data.get('version')!=old['version']:raise Conflict('References changed in another tab. Reload the references before saving.')
  doc={'key':key,'version':old['version']+1,'references':refs,'active':active,'source_hash':source(s,key)[0]}
  path.parent.mkdir(parents=True,exist_ok=True)
  if path.exists():
   history=path.parent/'history'/path.stem;history.mkdir(parents=True,exist_ok=True)
   (history/(str(old['version'])+'.json')).write_text(json.dumps(old),encoding='utf-8')
  temp=path.with_suffix('.tmp');temp.write_text(json.dumps(doc,allow_nan=False),encoding='utf-8')
  for attempt in range(30):
   try:temp.replace(path);break
   except PermissionError:
    if attempt==29:raise
    time.sleep(.05)
  return doc

def surface(s,key,point,face_id=None,face_kind=None,ucs=False):
 """Project a clicked preview point onto the exact STEP surface."""
 from construction_geometry import vec
 point=vec(point)
 digest,fmt=source(s,key)
 if fmt not in ['step','stp']:raise IntegrityError('Exact surface picking requires a STEP design. Use its Fusion design copy, or enter reference coordinates.')
 if key.startswith('product:'):
  from product_library import original,record
  raw=original(s,record(s,key[8:]))
 else:
  if not digest:raise IntegrityError('Create a solid before selecting a surface')
  raw=s.asset(digest)
 from tempfile import TemporaryDirectory
 from manual_geometry import read_step
 from OCP.BRepBuilderAPI import BRepBuilderAPI_MakeVertex
 from OCP.BRepExtrema import BRepExtrema_DistShapeShape
 from OCP.BRep import BRep_Tool
 from OCP.TopoDS import TopoDS
 from OCP.TopAbs import TopAbs_FACE,TopAbs_REVERSED
 from OCP.GeomAPI import GeomAPI_ProjectPointOnSurf
 from OCP.BRepAdaptor import BRepAdaptor_Surface
 from OCP.gp import gp_Pnt,gp_Vec
 with TemporaryDirectory() as directory:
  path=Path(directory)/'source.step';path.write_bytes(raw);shape=read_step(path)
 selected_face=None
 if face_id:
  from OCP.TopExp import TopExp_Explorer
  from manual_geometry import face_descriptor,compound
  ex=TopExp_Explorer(shape,TopAbs_FACE);matches=[];candidates=[]
  while ex.More():
   face=TopoDS.Face_s(ex.Current())
   if not face_kind or str(BRepAdaptor_Surface(face).GetType()).split('_')[-1].upper()==face_kind:
    candidates.append(face)
    if face_descriptor(face)==face_id:matches.append(face)
   ex.Next()
  if len(matches)==1:shape=selected_face=matches[0]
  elif candidates:shape=compound(candidates)
  else:raise IntegrityError('Selected surface changed. Reload the model and select it again.')
 dist=BRepExtrema_DistShapeShape(BRepBuilderAPI_MakeVertex(gp_Pnt(*point)).Vertex(),shape);dist.Perform()
 if not dist.IsDone() or dist.NbSolution()<1:raise IntegrityError('Could not find the selected surface')
 if face_id and dist.Value()>1:raise IntegrityError('Selected point is no longer on this surface. Reload the model.')
 face=dist.SupportOnShape2(1)
 if face.ShapeType()!=TopAbs_FACE:
  if ucs and selected_face is not None:face=selected_face
  else:raise IntegrityError('Click inside the face, away from an edge or corner')
 face=TopoDS.Face_s(face);surface=BRep_Tool.Surface_s(face);hit=dist.PointOnShape2(1)
 projection=GeomAPI_ProjectPointOnSurf(hit,surface)
 if projection.NbPoints()<1:raise IntegrityError('Could not resolve surface tangent')
 u,v=projection.LowerDistanceParameters();p=gp_Pnt();du=gp_Vec();dv=gp_Vec();surface.D1(u,v,p,du,dv);n=du.Crossed(dv)
 if n.Magnitude()<1e-10:raise IntegrityError('Surface normal is undefined at that point')
 n.Normalize()
 if face.Orientation()==TopAbs_REVERSED:n.Reverse()
 adaptor=BRepAdaptor_Surface(face);kind=str(adaptor.GetType()).split('_')[-1].upper()
 result={'origin':[p.X(),p.Y(),p.Z()],'normal':[n.X(),n.Y(),n.Z()],'surface':kind,'source_hash':digest}
 if kind in ('CYLINDER','CONE'):
  analytic=adaptor.Cylinder() if kind=='CYLINDER' else adaptor.Cone()
  axis=analytic.Axis();a=axis.Location();d=axis.Direction()
  result['axis']={'origin':[a.X(),a.Y(),a.Z()],'direction':[d.X(),d.Y(),d.Z()]}
 if kind=='PLANE':
  from construction_geometry import frame
  local=frame(result['origin'],result['normal'])
  result['x']=local['x'];result['y']=local['y'];result['display_bounds']=plane_display_bounds(face,local)
 if ucs:result['ucs_snaps']=ucs_snap_candidates(face)
 return result

def plane_display_bounds(face,local):
 """Trimmed BRep face bounds in its chosen local frame, independent of tessellation."""
 import numpy as np
 from OCP.gp import gp_Trsf
 from OCP.BRepBuilderAPI import BRepBuilderAPI_Transform
 from OCP.BRepBndLib import BRepBndLib
 from OCP.Bnd import Bnd_Box
 from construction_geometry import display_bounds
 basis=np.asarray([local['x'],local['y'],local['normal']],dtype=float)
 translation=-basis@np.asarray(local['origin'],dtype=float)
 transform=gp_Trsf();transform.SetValues(*np.column_stack([basis,translation]).flatten().tolist())
 transformed=BRepBuilderAPI_Transform(face,transform,True).Shape()
 box=Bnd_Box();BRepBndLib.AddOptimal_s(transformed,box,False,False)
 xmin,ymin,_,xmax,ymax,_=box.Get()
 return display_bounds([[xmin,ymin],[xmax,ymax]])

def ucs_snap_candidates(face):
 """Exact topology snap frames, not triangle vertices or arbitrary hit positions."""
 from construction_geometry import frame,ucs_plane_frame,unit
 from OCP.BRepAdaptor import BRepAdaptor_Surface,BRepAdaptor_Curve
 from OCP.TopExp import TopExp_Explorer
 from OCP.TopAbs import TopAbs_EDGE,TopAbs_REVERSED
 from OCP.TopoDS import TopoDS
 from OCP.GProp import GProp_GProps
 from OCP.BRepGProp import BRepGProp
 import numpy as np
 surface=BRepAdaptor_Surface(face)
 kind=str(surface.GetType()).split('_')[-1].upper()
 if kind=='CYLINDER':
  axis=surface.Cylinder().Axis();a=axis.Location();d=axis.Direction();origin=np.array([a.X(),a.Y(),a.Z()]);normal=unit([d.X(),d.Y(),d.Z()])
  # Native cylindrical snaps project opposite corners of the end-circle
  # bounds onto the axis, including their radial extent on tilted cylinders.
  low,high=surface.FirstVParameter(),surface.LastVParameter()
  radial=surface.Cylinder().Radius()*np.sqrt(np.maximum(0,1-normal*normal))
  extension=float(np.dot(normal,radial));low-=extension;high+=extension
  return [dict(ucs_plane_frame(origin+normal*t,normal),kind='cylinder_'+name,label='Cylinder '+name) for name,t in [('start',high),('middle',(low+high)/2),('end',low)]]
 if kind!='PLANE':raise IntegrityError('Select a planar or cylindrical face or a visible vertex for this UCS snap')
 n=surface.Plane().Axis().Direction();normal=np.array([n.X(),n.Y(),n.Z()])*(-1 if face.Orientation()==TopAbs_REVERSED else 1)
 props=GProp_GProps();BRepGProp.SurfaceProperties_s(face,props);c=props.CentreOfMass()
 out=[dict(ucs_plane_frame([c.X(),c.Y(),c.Z()],normal),kind='face_center',label='Face center')]
 ex=TopExp_Explorer(face,TopAbs_EDGE)
 while ex.More():
  edge=TopoDS.Edge_s(ex.Current());curve=BRepAdaptor_Curve(edge)
  if str(curve.GetType()).split('_')[-1].upper()=='LINE':
   d=curve.Line().Direction();direction=unit([d.X(),d.Y(),d.Z()]);first=next(v for v in direction if abs(v)>1e-8)
   if first<0:direction=-direction
   for kind,t in [('edge_start',curve.FirstParameter()),('edge_midpoint',(curve.FirstParameter()+curve.LastParameter())/2),('edge_end',curve.LastParameter())]:
    q=curve.Value(t);candidate=frame([q.X(),q.Y(),q.Z()],normal,direction);candidate.update(kind=kind,label='Edge midpoint' if kind=='edge_midpoint' else 'Face corner');out.append(candidate)
  elif str(curve.GetType()).split('_')[-1].upper()=='CIRCLE':
   analytic=curve.Circle()
   if abs(curve.LastParameter()-curve.FirstParameter()-2*np.pi)<1e-7:
    q=analytic.Location();out.append(dict(ucs_plane_frame([q.X(),q.Y(),q.Z()],normal),kind='edge_center',label='Curve center'))
  ex.Next()
 return out
