"""Solid edge treatments with explicit chamfer distance modes."""
import math
from OCP.BRepFilletAPI import BRepFilletAPI_MakeChamfer,BRepFilletAPI_MakeFillet
from OCP.TopAbs import TopAbs_FACE,TopAbs_EDGE
from OCP.TopExp import TopExp_Explorer
from OCP.TopoDS import TopoDS
from OCP.GProp import GProp_GProps
from OCP.BRepGProp import BRepGProp
from edge_topology import edges,selection_chain_ids
from edge_selection import resolve_ids
from fillet_profiles import profile,style,add as add_fillet
from continuity_fillet import apply as continuity_fillet
from tangent_chain_fillet import apply as stopped_fillet
from conical_fillet import apply as conical_fillet
from variable_corner_fillet import apply as variable_corner_fillet
from asymmetric_fillet import apply as asymmetric_fillet
from OCP.BRepAdaptor import BRepAdaptor_Surface,BRepAdaptor_Curve
from OCP.GeomAbs import GeomAbs_Plane,GeomAbs_Cylinder,GeomAbs_Circle
from OCP.TopAbs import TopAbs_REVERSED


def chord_radius(shape,edge,chord):
 normals=[];surfaces=[];faces=TopExp_Explorer(shape,TopAbs_FACE)
 while faces.More():
  face=TopoDS.Face_s(faces.Current());candidate=TopExp_Explorer(face,TopAbs_EDGE)
  while candidate.More():
   if candidate.Current().IsSame(edge):
    surface=BRepAdaptor_Surface(face)
    surfaces.append(surface)
    if surface.GetType()==GeomAbs_Plane:
     normal=surface.Plane().Axis().Direction().Coord()
     if face.Orientation()==TopAbs_REVERSED:normal=tuple(-v for v in normal)
     normals.append(normal)
    break
   candidate.Next()
  faces.Next()
 if len(surfaces)!=2:raise ValueError('Chord Length needs an edge between two faces')
 if len(normals)!=2:
  planes=[s for s in surfaces if s.GetType()==GeomAbs_Plane]
  cylinders=[s for s in surfaces if s.GetType()==GeomAbs_Cylinder]
  curve=BRepAdaptor_Curve(edge)
  if len(planes)==len(cylinders)==1 and curve.GetType()==GeomAbs_Circle:
   plane_axis=planes[0].Plane().Axis().Direction();cylinder_axis=cylinders[0].Cylinder().Axis().Direction()
   if abs(plane_axis.Dot(cylinder_axis))>1-1e-9 and abs(curve.Circle().Axis().Direction().Dot(cylinder_axis))>1-1e-9:
    return chord/math.sqrt(2)
  raise ValueError('Chord Length for this curved-face combination is not yet supported')
 factor=math.sqrt(max(0,2*(1-sum(a*b for a,b in zip(*normals)))))
 if factor<1e-7:raise ValueError('Chord Length needs faces that meet at a corner')
 return chord/factor

def selected_edges(shape,group):
 keys=group.get('edges',[]);face_ids=group.get('faces',[])
 if not isinstance(keys,list) or not isinstance(face_ids,list) or any(not isinstance(k,str) for k in keys+face_ids):raise ValueError('Select valid edges or faces')
 if len(set(keys))!=len(keys) or len(set(face_ids))!=len(face_ids):raise ValueError('Duplicate selection')
 keys=resolve_ids(keys,group.get('edge_descriptors',{}),edges(shape))
 if not face_ids:return keys
 from manual_geometry import face_descriptor,face_description
 mapping={};all_faces=[];ex=TopExp_Explorer(shape,TopAbs_FACE)
 while ex.More():
  face=TopoDS.Face_s(ex.Current());key=face_descriptor(face)
  mapping.setdefault(key,[]).append(face);all_faces.append(face);ex.Next()
 selected=list(keys)
 for key in face_ids:
  matches=mapping.get(key,[])
  if not matches:
   descriptor=group.get('face_descriptors',{}).get(key)
   if isinstance(descriptor,dict):matches=[face for face in all_faces if face_description(face)==descriptor]
  if len(matches)!=1:raise ValueError('Selected faces changed. Reselect faces on the current body.')
  selected.extend(edges(matches[0]))
 return list(dict.fromkeys(selected))

def treatment(shape,op,number):
 available=edges(shape);keys=op.get('edges',[]);radii={};laws={};styles={};chains={}
 if op['type']=='fillet' and 'selection_sets' in op:
  groups=op['selection_sets']
  if not isinstance(groups,list) or not 1<=len(groups)<=100:raise ValueError('Use 1–100 fillet selection sets')
  keys=[];covered=set()
  for group in groups:
   if not isinstance(group,dict):raise ValueError('Each fillet selection set needs edges or faces')
   group_keys=selected_edges(shape,group)
   if not group_keys:raise ValueError('Each fillet selection set needs edges or faces')
   law=profile(group,number);appearance=style(group,number)
   chain=group.get('tangent_chain',True)
   if not isinstance(chain,bool):raise ValueError('Choose a valid Tangent Chain setting')
   affected=selection_chain_ids(shape,group_keys,available) if chain else set(group_keys)
   if covered.intersection(affected):raise ValueError('Tangent chains overlap between selection sets; use one set for connected edges')
   covered.update(affected)
   if law[0]=='variable' and len(group_keys)!=1:raise ValueError('Variable radius requires one selected edge per selection set')
   radius=law[1] if law[0] in ('constant','chord') else max(law[1][:2]) if law[0]=='asymmetric' else max(r for _,r in law[1])
   for key in group_keys:
    if not isinstance(key,str) or key in radii:raise ValueError('An edge can belong to only one fillet selection set')
    radii[key]=radius;laws[key]=law;styles[key]=appearance;chains[key]=chain;keys.append(key)
 if not isinstance(keys,list) or not keys or len(set(keys))!=len(keys) or any(key not in available for key in keys):raise ValueError('Selected edges changed. Reselect edges on the current body.')
 size=next(iter(radii.values())) if radii else number(op.get('radius',1),.01,100);kind=op['type'];mode=op.get('chamfer_type','equal')
 if mode not in ['equal','two_distance','distance_angle']:raise ValueError('Choose a supported chamfer type')
 if kind=='fillet' and not laws:
  laws={key:profile(op,number) for key in keys};styles={key:style(op,number) for key in keys}
  chain=op.get('tangent_chain',True)
  if not isinstance(chain,bool):raise ValueError('Choose a valid Tangent Chain setting')
  chains={key:chain for key in keys}
 remaining=[]
 for key in keys:
  law=laws.get(key) if kind=='fillet' else None
  if law and not chains.get(key,True):
   current=edges(shape)
   if key not in current:raise ValueError('Fillet selection sets overlap; use separate features')
   probe=BRepFilletAPI_MakeFillet(shape);probe.Add(current[key][0])
   if probe.NbContours()>0 and probe.NbEdges(1)>1:
    if law[0] not in ('constant','chord') or styles[key]!=('g1',1):raise ValueError('Tangent Chain off for this radius or continuity is not yet supported')
    size=law[1] if law[0]=='constant' else chord_radius(shape,current[key][0],law[1])
    shape=stopped_fillet(shape,current[key][0],size);continue
  if law and styles[key]!=('g1',1):
   if law[0]!='constant':raise ValueError('This continuity or tangency weight currently requires Constant radius')
   current=edges(shape)
   if key not in current:raise ValueError('Fillet selection sets overlap; use separate features')
   shape=continuity_fillet(shape,current[key][0],law[1],*styles[key]);continue
  if law and law[0]=='asymmetric':
   current=edges(shape)
   if key not in current:raise ValueError('Fillet selection sets overlap; use separate features')
   shape=asymmetric_fillet(shape,current[key][0],*law[1]);continue
  if law and law[0]=='variable':
   current=edges(shape)
   if key not in current:raise ValueError('Fillet selection sets overlap; use separate features')
   direct=conical_fillet(shape,current[key][0],law[1][0][1],law[1][1][1]) if len(law[1])==2 else variable_corner_fillet(shape,current[key][0],law[1])
   if direct is not None:shape=direct;continue
  remaining.append(key)
 keys=remaining
 if not keys:return shape
 available=edges(shape)
 if any(key not in available for key in keys):raise ValueError('Fillet selection sets overlap; use separate features')
 builder=BRepFilletAPI_MakeFillet(shape) if kind=='fillet' else BRepFilletAPI_MakeChamfer(shape)
 for key in keys:
  edge=available[key][0]
  if kind=='fillet':
   law=laws[key] if key in laws else profile(op,number)
   if law[0]=='chord':law=('constant',chord_radius(shape,edge,law[1]))
   add_fillet(builder,edge,law);continue
  if mode=='equal':builder.Add(size,edge);continue
  adjacent=[];faces=TopExp_Explorer(shape,TopAbs_FACE)
  while faces.More():
   face=TopoDS.Face_s(faces.Current());candidate=TopExp_Explorer(face,TopAbs_EDGE)
   while candidate.More():
    if candidate.Current().IsSame(edge):
     if not any(existing.IsSame(face) for existing in adjacent):adjacent.append(face)
     break
    candidate.Next()
   faces.Next()
  if len(adjacent)!=2:raise ValueError('Chamfer needs an edge between two distinct faces')
  def order(face):
   props=GProp_GProps();BRepGProp.SurfaceProperties_s(face,props);center=props.CentreOfMass()
   return tuple(round(n,7) for n in [center.X(),center.Y(),center.Z(),props.Mass()])
  adjacent.sort(key=order);face=adjacent[1 if op.get('flip',False) else 0]
  if mode=='two_distance':builder.Add(size,number(op.get('distance2',size),.01,100),edge,face)
  else:builder.AddDA(size,math.radians(number(op.get('angle',45),.01,89.99)),edge,face)
 if kind=='fillet' and builder.NbContours()==0:raise ValueError('No filletable corners were found in this selection. Select a sharp edge or another face.')
 builder.Build()
 if not builder.IsDone():raise ValueError('Edge treatment failed; reduce the size or select different edges')
 return builder.Shape()
