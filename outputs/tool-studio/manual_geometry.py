"""Native OCCT manual CAD. Declarative operations; no user-generated code."""
import json,math,hashlib,sys
from pathlib import Path
from OCP.gp import gp_Pnt,gp_Vec,gp_Dir,gp_Ax1,gp_Ax2,gp_Trsf,gp_Circ
from OCP.BRepBuilderAPI import BRepBuilderAPI_MakePolygon,BRepBuilderAPI_MakeFace,BRepBuilderAPI_MakeEdge,BRepBuilderAPI_MakeWire,BRepBuilderAPI_Transform
from OCP.BRepPrimAPI import BRepPrimAPI_MakePrism,BRepPrimAPI_MakeRevol
from OCP.BRepAlgoAPI import BRepAlgoAPI_Cut,BRepAlgoAPI_Fuse,BRepAlgoAPI_Common
from OCP.BRepOffsetAPI import BRepOffsetAPI_ThruSections
from OCP.BRepFilletAPI import BRepFilletAPI_MakeFillet,BRepFilletAPI_MakeChamfer
from OCP.BRepCheck import BRepCheck_Analyzer
from OCP.BRepGProp import BRepGProp
from OCP.GProp import GProp_GProps
from OCP.Bnd import Bnd_Box
from OCP.BRepBndLib import BRepBndLib
from OCP.TopExp import TopExp_Explorer
from OCP.TopAbs import TopAbs_FACE,TopAbs_SOLID,TopAbs_REVERSED
from OCP.TopoDS import TopoDS,TopoDS_Compound
from OCP.BRep import BRep_Builder,BRep_Tool
from OCP.BRepMesh import BRepMesh_IncrementalMesh
from OCP.BRepAdaptor import BRepAdaptor_Surface
from OCP.TopLoc import TopLoc_Location
from OCP.STEPControl import STEPControl_Reader,STEPControl_Writer,STEPControl_AsIs
from OCP.StlAPI import StlAPI_Writer
from edge_topology import edges,chain_records

def number(v,lo=-2000,hi=2000):
 if type(v) not in (int,float) or not math.isfinite(v) or not lo<=v<=hi:raise ValueError(f'Enter a number between {lo} and {hi}')
 return v

def vector(v):
 if not isinstance(v,list) or len(v)!=3:raise ValueError('Three coordinates required')
 return [number(x) for x in v]

def bounds(s):
 b=Bnd_Box();BRepBndLib.AddOptimal_s(s,b,False,False);return list(b.Get())

def volume(s):
 p=GProp_GProps();BRepGProp.VolumeProperties_s(s,p);return p.Mass()

def read_step(path):
 r=STEPControl_Reader()
 if int(r.ReadFile(str(path)))!=1:raise ValueError('STEP could not be read')
 r.TransferRoots();return r.OneShape()

def compound(shapes):
 c=TopoDS_Compound();b=BRep_Builder();b.MakeCompound(c)
 for s in shapes:b.Add(c,s)
 return c

def transformed(s,translation=None,rotation=None):
 for axis,angle in zip([(1,0,0),(0,1,0),(0,0,1)],vector(rotation or [0,0,0])):
  if angle:
   t=gp_Trsf();t.SetRotation(gp_Ax1(gp_Pnt(0,0,0),gp_Dir(*axis)),math.radians(angle));s=BRepBuilderAPI_Transform(s,t,True).Shape()
 t=gp_Trsf();t.SetTranslation(gp_Vec(*vector(translation or [0,0,0])));return BRepBuilderAPI_Transform(s,t,True).Shape()

def wire(op,second=False):
 key='end_' if second else '';kind=op.get('profile','rectangle');z=number(op.get('length',10),.01,1000) if second else 0
 w=number(op.get(key+'width',20),.01,1000);h=number(op.get(key+'height',20),.01,1000)
 if kind in ('circle','annulus'):return BRepBuilderAPI_MakeWire(BRepBuilderAPI_MakeEdge(gp_Circ(gp_Ax2(gp_Pnt(0,0,z),gp_Dir(0,0,1)),w/2)).Edge()).Wire()
 if kind in ['rounded_rectangle','slot']:
  from OCP.GC import GC_MakeArcOfCircle
  radius=min(w,h)/2 if kind=='slot' else number(op.get('corner_radius',2),.01,min(w,h)/2)
  maker=BRepBuilderAPI_MakeWire();r=radius
  def line(a,b):
   if math.dist(a,b)>1e-9:maker.Add(BRepBuilderAPI_MakeEdge(gp_Pnt(*a,z),gp_Pnt(*b,z)).Edge())
  def arc(cx,cy,start):
   pts=[gp_Pnt(cx+r*math.cos(math.radians(a)),cy+r*math.sin(math.radians(a)),z) for a in [start,start+45,start+90]]
   maker.Add(BRepBuilderAPI_MakeEdge(GC_MakeArcOfCircle(*pts).Value()).Edge())
  line((r,0),(w-r,0));arc(w-r,r,-90);line((w,r),(w,h-r));arc(w-r,h-r,0);line((w-r,h),(r,h));arc(r,h-r,90);line((0,h-r),(0,r));arc(r,r,180)
  return maker.Wire()
 if kind=='hexagon':pts=[[w/2*math.cos(i*math.pi/3),w/2*math.sin(i*math.pi/3)] for i in range(6)]
 elif kind=='rectangle':pts=[[0,0],[w,0],[w,h],[0,h]]
 elif kind=='polygon':
  pts=op.get(key+'points',[])
  if not 3<=len(pts)<=100:raise ValueError('A closed profile needs 3–100 vertices')
 else:raise ValueError('Unknown sketch profile')
 p=BRepBuilderAPI_MakePolygon()
 for v in pts:
  if len(v)!=2:raise ValueError('Sketch vertices need X and Y')
  p.Add(gp_Pnt(number(v[0]),number(v[1]),z))
 p.Close()
 if not p.IsDone():raise ValueError('Invalid closed profile')
 return p.Wire()

def text_contours(op):
 from matplotlib.textpath import TextPath,TextToPath
 from matplotlib.font_manager import FontProperties
 text=op.get('text','')
 if not isinstance(text,str) or not 1<=len(text)<=400:raise ValueError('Use 1–400 characters for text')
 size=number(op.get('font_size',8),1,100)
 if op.get('text_layout')!=2:
  return TextPath((0,0),text,size=size).to_polygons()
 font=op.get('font','Arial')
 if font not in ['Arial','Times New Roman','Courier New']:raise ValueError('Choose a supported font')
 prop=FontProperties(family=font,weight='bold' if op.get('bold')=='true' else 'normal',style='italic' if op.get('italic')=='true' else 'normal')
 spacing=number(op.get('character_spacing',0),0,200)/100
 width=number(op.get('frame_width',60),.1,1000);height=number(op.get('frame_height',20),.1,1000)
 horizontal=op.get('align','left');vertical=op.get('vertical_align','top')
 if horizontal not in ['left','center','right'] or vertical not in ['top','middle','bottom']:raise ValueError('Choose a text alignment')
 cap=TextPath((0,0),'H',size=1,prop=prop).get_extents().height
 scale=size/cap;metric=TextToPath();lines=text.split('\n');result=[]
 if len(lines)>20:raise ValueError('Use at most 20 lines')
 for line_index,line in enumerate(lines):
  contours=[];advance=0
  if spacing==0:
   if line.strip():contours=TextPath((0,0),line,size=scale,prop=prop).to_polygons()
   advance=metric.get_text_width_height_descent(line,prop,False)[0]*scale/prop.get_size_in_points()
  else:
   for char in line:
    if not char.isspace():contours.extend(TextPath((advance,0),char,size=scale,prop=prop).to_polygons())
    advance+=metric.get_text_width_height_descent(char,prop,False)[0]*scale/prop.get_size_in_points()*(1+spacing)
  offset={'left':0,'center':(width-advance)/2,'right':width-advance}[horizontal]
  for contour in contours:
   contour[:,0]+=offset;contour[:,1]-=line_index*size*1.3;result.append(contour)
 if not result:raise ValueError('Text contains no printable outlines')
 low=min(c[:,1].min() for c in result);high=max(c[:,1].max() for c in result)
 shift={'top':height-high,'middle':(height-high-low)/2,'bottom':-low}[vertical]
 x=number(op.get('frame_x',0));y=number(op.get('frame_y',0))
 for contour in result:
  contour[:,1]+=shift
  if op.get('flip_horizontal')=='true':contour[:,0]=width-contour[:,0]
  if op.get('flip_vertical')=='true':contour[:,1]=height-contour[:,1]
  contour[:,0]+=x;contour[:,1]+=y
 return result

def text_shape(op):
 from matplotlib.textpath import TextPath
 from matplotlib.path import Path as MPath
 text=op.get('text','')
 if not isinstance(text,str) or not 1<=len(text)<=400:raise ValueError('Use 1–400 characters for text')
 size=number(op.get('font_size',8),1,100);depth=number(op.get('length',1),.01,100)
 contours=text_contours(op);parts=[]
 if not contours:raise ValueError('Label contains no printable outlines')
 paths=[MPath(c) for c in contours];parents=[[j for j,p in enumerate(paths) if j!=i and p.contains_point(c[0])] for i,c in enumerate(contours)]
 def solid(c):
  polygon=BRepBuilderAPI_MakePolygon()
  for x,y in c[:-1]:polygon.Add(gp_Pnt(float(x),float(y),0))
  polygon.Close();face=BRepBuilderAPI_MakeFace(polygon.Wire()).Face();return BRepPrimAPI_MakePrism(face,gp_Vec(0,0,depth*(-1 if op.get('reverse') else 1))).Shape()
 for i,c in enumerate(contours):
  if len(parents[i])%2:continue
  part=solid(c)
  for j,hole in enumerate(contours):
   if i in parents[j] and len(parents[j])==len(parents[i])+1:part=BRepAlgoAPI_Cut(part,solid(hole)).Shape()
  parts.append(part)
 return compound(parts)

def region_face(contours):
 from OCP.GC import GC_MakeArcOfCircle
 if not contours:raise ValueError('Select a closed sketch area')
 def point(coords):
  x,y=coords
  return gp_Pnt(number(x),number(y),0)
 def boundary(segments):
  maker=BRepBuilderAPI_MakeWire()
  for segment in segments:
   a,b=map(point,segment[:2])
   if len(segment)==3:edge=BRepBuilderAPI_MakeEdge(GC_MakeArcOfCircle(a,point(segment[2]),b).Value())
   else:edge=BRepBuilderAPI_MakeEdge(a,b)
   maker.Add(edge.Edge())
   if not maker.IsDone():raise ValueError('Sketch boundary is disconnected')
  result=maker.Wire()
  if not result.Closed():raise ValueError('Sketch boundary must close')
  return result
 builder=BRepBuilderAPI_MakeFace(boundary(contours[0]))
 for hole in contours[1:]:builder.Add(boundary(hole))
 face=builder.Face()
 if not BRepCheck_Analyzer(face).IsValid():raise ValueError('Selected sketch area has invalid boundaries')
 return face

def tool_shape(op,profile_only=False):
 kind=op['type']
 if kind=='text':s=text_shape(op)
 elif op.get('profile')!='region':profile=wire(op)
 if kind=='text':pass
 elif kind=='loft':
  loft=BRepOffsetAPI_ThruSections(True,False,1e-6);loft.AddWire(profile);loft.AddWire(wire(op,True));loft.Build()
  if not loft.IsDone():raise ValueError('Loft failed; review the two profiles')
  s=loft.Shape()
 else:
  builder=None if op.get('profile')=='region' else BRepBuilderAPI_MakeFace(profile)
  if op.get('profile')=='annulus':
   inner=number(op.get('inner_diameter'),.01,1000)
   if inner>=op['width']:raise ValueError('Inner diameter must be smaller than outer diameter')
   hole=wire({'profile':'circle','width':inner})
   dx,dy=op.get('hole_offset',[0,0])
   if math.hypot(number(dx),number(dy))+inner/2>=op['width']/2:raise ValueError('The inner circle must fit inside the outer circle')
   if dx or dy:hole=transformed(hole,[dx,dy,0])
   builder.Add(TopoDS.Wire_s(hole.Reversed()))
  face=builder.Face() if builder is not None else region_face(op['contours'])
  if profile_only:s=face
  elif kind=='revolve':s=BRepPrimAPI_MakeRevol(face,gp_Ax1(gp_Pnt(0,0,0),gp_Dir(0,1,0)),math.radians(number(op.get('angle',360),.1,360)),True).Shape()
  else:
   depth=number(op.get('length',10),-1000,1000)
   if abs(depth)<.01:raise ValueError('Enter an extrusion distance of at least 0.01 mm in either direction.')
   s=BRepPrimAPI_MakePrism(face,gp_Vec(0,0,depth*(-1 if op.get('reverse') else 1))).Shape()
 plane=op.get('plane','XY')
 if plane not in ['XY','XZ','YZ']:raise ValueError('Choose XY, XZ or YZ')
 s=transformed(s,rotation={'XY':[0,0,0],'XZ':[90,0,0],'YZ':[0,90,0]}[plane])
 return transformed(s,op.get('origin'),op.get('rotation'))

def extrude_to_face(bodies,op):
 from OCP.BRepFeat import BRepFeat_MakePrism
 from OCP.TopoDS import TopoDS_Face
 body=bodies.get(op.get('to_body'))
 if body is None:raise ValueError('Select the body containing the end face')
 matches=[];ex=TopExp_Explorer(body,TopAbs_FACE)
 while ex.More():
  face=TopoDS.Face_s(ex.Current())
  if face_descriptor(face)==op.get('to_face'):matches.append(face)
  ex.Next()
 if len(matches)!=1:raise ValueError('The end face changed. Select it again.')
 end=matches[0];profile=TopoDS.Face_s(tool_shape(op,profile_only=True))
 plane=BRepAdaptor_Surface(profile).Plane();normal=plane.Axis().Direction()
 center=face_description(profile)['center'];destination=op.get('to_point') or face_description(end)['center']
 delta=gp_Vec(gp_Pnt(*center),gp_Pnt(*vector(destination)))
 if abs(delta.Dot(gp_Vec(normal)))<1e-7:raise ValueError('End face lies alongside the sketch. Choose a face in the extrusion direction.')
 if delta.Dot(gp_Vec(normal))<0:normal.Reverse()
 # Parallel planar end faces need a prism, including a sketch lying on the
 # target body itself. BRepFeat's tool-only mode can return an empty shape there.
 surface=BRepAdaptor_Surface(end)
 if str(surface.GetType()).endswith('Plane'):
  end_plane=surface.Plane();end_normal=gp_Vec(end_plane.Axis().Direction());direction=gp_Vec(normal)
  alignment=end_normal.Dot(direction)
  if abs(abs(alignment)-1)<1e-8:
   distance=gp_Vec(gp_Pnt(*center),end_plane.Location()).Dot(end_normal)/alignment
   if distance<=1e-7:raise ValueError('Choose an end face beyond the sketch plane.')
   result=BRepPrimAPI_MakePrism(profile,direction.Multiplied(distance)).Shape()
   if result.IsNull() or not BRepCheck_Analyzer(result).IsValid() or volume(result)<1e-8:raise ValueError('The sketch could not create a solid up to the selected plane.')
   return result
 try:
  builder=BRepFeat_MakePrism(body,profile,TopoDS_Face(),normal,2,False);builder.Perform(end)
  if not builder.IsDone():raise ValueError('The selected face does not bound the whole sketch in the extrusion direction.')
  result=builder.Shape()
  if result.IsNull() or not BRepCheck_Analyzer(result).IsValid() or volume(result)<1e-8:raise ValueError('No valid solid reaches the selected face.')
  return result
 except ValueError:raise
 except Exception as exc:raise ValueError('Could not extend this sketch to that face. Check that the complete profile reaches the selected surface.') from exc


def face_description(f):
 props=GProp_GProps();BRepGProp.SurfaceProperties_s(f,props);c=props.CentreOfMass()
 desc={'kind':str(BRepAdaptor_Surface(f).GetType()).split('_')[-1].upper(),'area':round(props.Mass(),5),'center':[round(v,5) for v in [c.X(),c.Y(),c.Z()]],'bounds':[round(v,5) for v in bounds(f)]}
 return desc

def planar_surface_frame(face):
 # Keep the underlying surface axes separate from the oriented face normal.
 # They survive Fusion STEP export, including faces whose topology is reversed.
 surface=BRepAdaptor_Surface(face)
 if str(surface.GetType()).split('_')[-1].upper()!='PLANE':return None
 plane=surface.Plane();position=plane.Position()
 props=GProp_GProps();BRepGProp.SurfaceProperties_s(face,props)
 return {'origin':list(props.CentreOfMass().Coord()),'u':list(position.XDirection().Coord()),'v':list(position.YDirection().Coord()),'normal':list(position.Direction().Coord()),'reversed':face.Orientation()==TopAbs_REVERSED}

def face_descriptor(f):
 return hashlib.sha256(json.dumps(face_description(f),sort_keys=True).encode()).hexdigest()[:24]

def selected_planar_face(body,ident):
 ex=TopExp_Explorer(body,TopAbs_FACE);matches=[]
 while ex.More():
  f=TopoDS.Face_s(ex.Current())
  if face_descriptor(f)==ident:matches.append(f)
  ex.Next()
 if len(matches)!=1:raise ValueError('Selected profile changed. Reselect the planar face.')
 if str(BRepAdaptor_Surface(matches[0]).GetType()).split('_')[-1].upper()!='PLANE':raise ValueError('Select a planar profile')
 return matches[0]

def revolve_selected(bodies,op):
 from pattern_geometry import direction
 source=op.get('profile_body');axis=op.get('revolve_axis')
 if source not in bodies or not axis:raise ValueError('Select a profile and a revolve axis')
 face=selected_planar_face(bodies[source],op.get('profile_face'))
 plane=BRepAdaptor_Surface(face).Plane();p=plane.Location();n=plane.Axis().Direction()
 origin=vector(axis['origin']);unit=direction(axis['direction']);normal=[n.X(),n.Y(),n.Z()];point=[p.X(),p.Y(),p.Z()]
 dot=lambda a,b:sum(x*y for x,y in zip(a,b))
 if op.get('project_axis',True):
  distance=dot([a-b for a,b in zip(origin,point)],normal);origin=[a-distance*b for a,b in zip(origin,normal)]
  projection=dot(unit,normal);unit=direction([a-projection*b for a,b in zip(unit,normal)])
 if abs(dot(unit,normal))>1e-6:raise ValueError('The revolve axis must be parallel to the profile plane')
 radial=[unit[1]*normal[2]-unit[2]*normal[1],unit[2]*normal[0]-unit[0]*normal[2],unit[0]*normal[1]-unit[1]*normal[0]]
 tr=gp_Trsf();tr.SetValues(*radial,-dot(radial,origin),*unit,-dot(unit,origin),*normal,-dot(normal,origin))
 bb=bounds(BRepBuilderAPI_Transform(face,tr,True).Shape())
 if bb[0]<-1e-6 and bb[3]>1e-6:raise ValueError('The profile crosses the revolve axis. Select an axis outside the profile.')
 axis=gp_Ax1(gp_Pnt(*origin),gp_Dir(*unit));extent=op.get('extent','partial');angle=360 if extent=='full' else number(op.get('angle',360),.001,360)
 mode=op.get('direction','one');start=0
 if mode=='symmetric':start=-angle/2
 elif mode=='two':
  second=number(op.get('angle_two',0),0,360);start=-second;angle+=second
 elif mode!='one':raise ValueError('Choose a revolve direction')
 if angle>360+1e-6:raise ValueError('The total revolve angle cannot exceed 360 degrees')
 if op.get('flipped'):unit=[-v for v in unit];axis=gp_Ax1(gp_Pnt(*origin),gp_Dir(*unit))
 if start:
  tr=gp_Trsf();tr.SetRotation(axis,math.radians(start));face=TopoDS.Face_s(BRepBuilderAPI_Transform(face,tr,True).Shape())
 revol=BRepPrimAPI_MakeRevol(face,axis,math.radians(angle),True)
 if not revol.IsDone():raise ValueError('Revolve could not create a solid')
 return revol.Shape()

def extrude_face(body,op):
 ex=TopExp_Explorer(body,TopAbs_FACE);matches=[]
 while ex.More():
  f=TopoDS.Face_s(ex.Current())
  if face_descriptor(f)==op.get('face'):matches.append(f)
  ex.Next()
 if len(matches)!=1:raise ValueError('Selected face changed. Reselect the face on this body.')
 f=matches[0];surface=BRepAdaptor_Surface(f)
 if str(surface.GetType()).split('_')[-1].upper()!='PLANE':raise ValueError('Extrude requires a planar face')
 distance=number(op.get('distance',0),-2000,2000)
 if abs(distance)<1e-6:raise ValueError('Enter a nonzero extrusion distance')
 n=surface.Plane().Axis().Direction();sign=-1 if f.Orientation()==TopAbs_REVERSED else 1
 prism=BRepPrimAPI_MakePrism(f,gp_Vec(n.X()*sign*distance,n.Y()*sign*distance,n.Z()*sign*distance)).Shape()
 mode=op.get('mode','auto')
 if mode=='auto':mode='join' if distance>0 else 'cut'
 if mode=='new':return prism,True
 cls={'join':BRepAlgoAPI_Fuse,'cut':BRepAlgoAPI_Cut}.get(mode)
 if cls is None:raise ValueError('Choose Join, Cut or New body')
 result=cls(body,prism);result.Build()
 if not result.IsDone():raise ValueError('Extrusion boolean failed')
 result=result.Shape()
 if abs(volume(result)-volume(body))<1e-7:raise ValueError('Extrusion does not change the selected body; check direction and operation')
 return result,False

BUILD_STATS={}

def build_bodies(ops,base=None):
 import time
 started=time.perf_counter()
 global BUILD_STATS
 from dimension_expressions import resolve_operations
 ops=resolve_operations(ops)
 if not isinstance(ops,list) or not (0 if base else 1)<=len(ops)<=100:raise ValueError('Use 1–100 history operations, or an unchanged imported base')
 ids=[op.get('id') for op in ops]
 if any(not isinstance(ident,str) or not ident for ident in ids) or len(ids)!=len(set(ids)):raise ValueError('History IDs must be unique')
 from geometry_cache import history_keys,restore,retain
 try:keys=history_keys(ops,base);reused,bodies,names=restore(keys)
 except (OSError,RuntimeError,ValueError):keys=[];reused=0;bodies={};names={}
 seen=set(ids[:reused])
 if base and not reused:
  ex=TopExp_Explorer(read_step(base),TopAbs_SOLID);i=1
  while ex.More():
   k='import-'+str(i);bodies[k]=ex.Current();names[k]='Imported body '+str(i);i+=1;ex.Next()
 for index,op in enumerate(ops):
  if index<reused:continue
  ident=op.get('id');label=str(op.get('name') or op.get('type','Operation'))[:100]
  if not isinstance(ident,str) or not ident or ident in seen:raise ValueError('History IDs must be unique')
  seen.add(ident)
  if op.get('suppressed'):continue
  try:
   kind=op['type'];target=op.get('target');before=bodies.get(target)
   if kind=='align_planes':pass  # Solved below together with earlier relationships.
   elif kind=='reducer':
    from parametric_reducer import shape as reducer_shape
    bodies[ident]=reducer_shape(op);names[ident]=label
   elif kind in ['extrude','loft','revolve','text']:
    shape=extrude_to_face(bodies,op) if kind=='extrude' and op.get('extent')=='to_face' else revolve_selected(bodies,op) if kind=='revolve' and op.get('revolve_version')==2 else tool_shape(op);mode=op.get('mode','new')
    if mode=='new':bodies[ident]=shape;names[ident]=label
    elif mode in ['join','cut','intersect']:
     if before is None:raise ValueError('Select an existing target body')
     result={'join':BRepAlgoAPI_Fuse,'cut':BRepAlgoAPI_Cut,'intersect':BRepAlgoAPI_Common}[mode](before,shape).Shape()
     if mode=='cut' and abs(volume(before)-volume(result))<1e-7:raise ValueError('Cut does not intersect the selected body')
     bodies[target]=result
    else:raise ValueError('Unknown result mode')
   else:
    if before is None:raise ValueError('Target body no longer exists; repair this history step')
    if kind=='connect':
     from connect_geometry import connect
     bodies[target]=connect(bodies,op);del bodies[op['other']];names.pop(op['other'],None)
    elif kind=='rename_body':
     new_name=str(op.get('body_name','')).strip()[:100]
     if not new_name:raise ValueError('Enter a body name')
     names[target]=new_name
    elif kind=='delete_body':
     del bodies[target];names.pop(target,None)
    elif kind=='face_extrude':
     result,new_body=extrude_face(before,op)
     if new_body:bodies[ident]=result;names[ident]=label
     else:bodies[target]=result
    elif kind=='move':
       from move_geometry import move_body
       destination=ident if op.get('copy') else target;bodies[destination]=move_body(before,op)
       if op.get('copy'):names[destination]=label
    elif kind=='mirror':
       if op.get('mirror_plane'):
        from construction_geometry import frame
        plane=frame(op['mirror_plane']['origin'],op['mirror_plane']['normal']);origin=plane['origin'];v=plane['normal']
       else:
        axis=op.get('axis','X');v={'X':(1,0,0),'Y':(0,1,0),'Z':(0,0,1)}[axis];offset=number(op.get('offset',0));origin=[offset*n for n in v]
       t=gp_Trsf();t.SetMirror(gp_Ax2(gp_Pnt(*origin),gp_Dir(*v)));bodies[ident]=BRepBuilderAPI_Transform(before,t,True).Shape();names[ident]=label
    elif kind=='pattern':
     if op.get('pattern_type'):
      from pattern_geometry import transforms
      for suffix,transform in transforms(op):
       k=ident+'-'+suffix;bodies[k]=BRepBuilderAPI_Transform(before,transform,True).Shape();names[k]=label+' '+suffix
     else:
      count=op.get('count',2)
      if type(count)!=int or not 2<=count<=30:raise ValueError('Pattern count must be 2–30')
      step=vector(op.get('translation',[20,0,0]));angle=number(op.get('angle',0),-360,360)
      for i in range(1,count):
       k=ident+'-'+str(i);bodies[k]=transformed(before,[v*i for v in step],[0,0,angle*i]);names[k]=label+' '+str(i+1)
    elif kind=='combine':
     tool_ids=op.get('tools',[op.get('tool')])
     if not isinstance(tool_ids,list) or not tool_ids or any(not isinstance(k,str) for k in tool_ids):raise ValueError('Select at least one tool body')
     if len(set(tool_ids))!=len(tool_ids):raise ValueError('Each tool body must be selected only once')
     if any(k==target or k not in bodies for k in tool_ids):raise ValueError('Choose tool bodies different from the target')
     cls={'join':BRepAlgoAPI_Fuse,'cut':BRepAlgoAPI_Cut,'intersect':BRepAlgoAPI_Common}.get(op.get('mode','join'))
     if cls is None:raise ValueError('Unknown combine mode')
     combined_tools=bodies[tool_ids[0]]
     for other in tool_ids[1:]:
      union=BRepAlgoAPI_Fuse(combined_tools,bodies[other]);union.Build()
      if not union.IsDone():raise ValueError('Tool bodies could not be combined')
      combined_tools=union.Shape()
     result=cls(before,combined_tools);result.Build()
     if not result.IsDone():raise ValueError('Combine failed for the selected bodies')
     bodies[target]=result.Shape()
     if not op.get('keep_tool',True):
      for other in tool_ids:del bodies[other];names.pop(other,None)
    elif kind in ['fillet','chamfer']:
     from edge_treatment import treatment
     bodies[target]=treatment(before,op,number)
    else:raise ValueError('Unsupported operation')
   links=[step for step in ops[:index+1] if step.get('type')=='align_planes' and not step.get('suppressed')]
   if links:
    from design_relations import solve
    solve(bodies,links)
   if len(bodies)>100:raise ValueError('At most 100 bodies supported')
   for b in bodies.values():
    if not BRepCheck_Analyzer(b).IsValid() or volume(b)<=1e-7:raise ValueError('Operation did not produce valid solid geometry')
  except Exception as error:raise ValueError(f'Step {index+1} ({label}): {error}') from error
  if keys:
   try:retain(keys[index],bodies,names)
   except (OSError,RuntimeError,ValueError):pass
 BUILD_STATS={'reused_steps':reused,'rebuilt_steps':len(ops)-reused,'build_seconds':round(time.perf_counter()-started,4)}
 if not bodies:raise ValueError('History contains no active bodies')
 return bodies,names

def view(shape,body):
 BRepMesh_IncrementalMesh(shape,.08,False,.15,False);out=[];ex=TopExp_Explorer(shape,TopAbs_FACE)
 while ex.More():
  f=TopoDS.Face_s(ex.Current());loc=TopLoc_Location();tri=BRep_Tool.Triangulation_s(f,loc)
  if tri is None:raise ValueError('Face could not be tessellated')
  vertices=[]
  for i in range(1,tri.NbNodes()+1):
   p=tri.Node(i).Transformed(loc.Transformation());vertices.append([p.X(),p.Y(),p.Z()])
  triangles=[]
  for i in range(1,tri.NbTriangles()+1):
   ids=[j-1 for j in tri.Triangle(i).Get()];triangles.append(ids[::-1] if f.Orientation()==TopAbs_REVERSED else ids)
  props=GProp_GProps();BRepGProp.SurfaceProperties_s(f,props);c=props.CentreOfMass();surface=BRepAdaptor_Surface(f);typ=str(surface.GetType()).split('_')[-1].upper()
  desc={'kind':typ,'area':round(props.Mass(),5),'center':[round(v,5) for v in [c.X(),c.Y(),c.Z()]],'bounds':[round(v,5) for v in bounds(f)]}
  key=hashlib.sha256(json.dumps(desc,sort_keys=True).encode()).hexdigest()[:24]
  normal=None
  if typ=='PLANE':
   n=surface.Plane().Axis().Direction();factor=-1 if f.Orientation()==TopAbs_REVERSED else 1;normal=[factor*n.X(),factor*n.Y(),factor*n.Z()]
  out.append({'id':key,'body':body,'normal':normal,'surface_frame':planar_surface_frame(f),'descriptor':desc,'edge_ids':list(edges(f)),'positions':vertices,'triangles':triangles});ex.Next()
 return out

def quick_view(bodies,names):
 return {'schema':1,'units':'mm','bounds':bounds(compound(bodies.values())),
  'faces':[f for ident,b in bodies.items() for f in view(b,ident)],'edges':[],
  'bodies':[{'id':ident,'name':names[ident],'bounds':bounds(b),'volume':volume(b)} for ident,b in bodies.items()]}

def change_preview(bodies,before_path):
 """Exact solid differences; display-only and never used as saved geometry."""
 if not before_path:return {'added':{'faces':[f for ident,b in bodies.items() for f in view(b,ident)],'volume':sum(volume(b) for b in bodies.values())},'removed':{'faces':[],'volume':0}}
 try:
  before=read_step(before_path);after=compound(bodies.values());result={}
  for label,a,b in [('added',after,before),('removed',before,after)]:
   cut=BRepAlgoAPI_Cut(a,b);cut.Build()
   if not cut.IsDone():raise ValueError('Difference preview unavailable')
   shape=cut.Shape();amount=volume(shape)
   result[label]={'faces':view(shape,label) if amount>1e-6 else [],'volume':amount}
  return result
 except Exception as exc:return {'unavailable':str(exc)[:200]}

def publish_geometry(bodies,names,out):
 out=Path(out);out.mkdir(parents=True,exist_ok=True)
 data=quick_view(bodies,names)
 temp=out/'progress_view.tmp';temp.write_text(json.dumps(data),encoding='utf-8');temp.replace(out/'progress_view.json')
 return data

def read_print_mesh(path):
 import trimesh
 mesh=trimesh.load_mesh(path)
 # OCCT can emit a collapsed triangle at a zero-radius fillet endpoint.
 # Remove only exactly zero-area facets; never fill holes or move vertices.
 keep=mesh.area_faces>0
 if not keep.all():
  before=mesh.volume;mesh.update_faces(keep);mesh.remove_unreferenced_vertices()
  if abs(mesh.volume-before)>1e-9:raise ValueError('Removing collapsed STL triangles changed volume')
  mesh.export(path)
 return mesh

def export(bodies,names,out,prepared=None):
 import trimesh
 out=Path(out);out.mkdir(parents=True,exist_ok=True);shape=compound(bodies.values());writer=STEPControl_Writer();writer.Transfer(shape,STEPControl_AsIs)
 if int(writer.Write(str(out/'model.step')))!=1:raise ValueError('STEP export failed')
 again=read_step(out/'model.step')
 if not BRepCheck_Analyzer(again).IsValid() or abs(volume(again)-volume(shape))>max(.001,volume(shape)*1e-6):raise ValueError('STEP round-trip validation failed')
 faces=[];body_records=[];edge_records=[]
 for index,(ident,b) in enumerate(bodies.items()):
  faces.extend([f for f in prepared['faces'] if f['body']==ident] if prepared else view(b,ident));body_records.append({'id':ident,'name':names[ident],'bounds':bounds(b),'volume':volume(b)})
  edge_records.extend({**row,'body':ident} for row in chain_records(b))
  body_step='body-'+str(index)+'.step';body_stl='body-'+str(index)+'.stl';bw=STEPControl_Writer();bw.Transfer(b,STEPControl_AsIs)
  if int(bw.Write(str(out/body_step)))!=1 or not StlAPI_Writer().Write(b,str(out/body_stl)):raise ValueError('Body export failed')
  bm=read_print_mesh(out/body_stl)
  if not bm.is_watertight or not bm.is_winding_consistent:raise ValueError('Individual body mesh validation failed')
  body_records[-1]['files']={'model.step':body_step,'model.stl':body_stl}
 BRepMesh_IncrementalMesh(shape,.05,False,.1,False)
 if not StlAPI_Writer().Write(shape,str(out/'model.stl')):raise ValueError('STL export failed')
 printable=shape;stl_union=False
 m=read_print_mesh(out/'model.stl');mesh_ok=bool(m.is_watertight and m.is_winding_consistent and m.volume>0 and abs(m.volume-volume(printable))<max(.1,volume(printable)*.005))
 if not mesh_ok and len(bodies)>1:
  # Coincident vertices from separate valid CAD bodies can make a combined STL
  # non-manifold. Keep the STEP/body exports separate; union only the print mesh.
  parts=iter(bodies.values());printable=next(parts)
  for part in parts:
   fused=BRepAlgoAPI_Fuse(printable,part);fused.Build()
   if not fused.IsDone():raise ValueError('Combined print mesh could not be joined; export the individual bodies')
   printable=fused.Shape()
  if not BRepCheck_Analyzer(printable).IsValid():raise ValueError('Combined print solid is invalid')
  BRepMesh_IncrementalMesh(printable,.05,False,.1,False)
  if not StlAPI_Writer().Write(printable,str(out/'model.stl')):raise ValueError('Combined print mesh export failed')
  m=read_print_mesh(out/'model.stl');mesh_ok=bool(m.is_watertight and m.is_winding_consistent and m.volume>0 and abs(m.volume-volume(printable))<max(.1,volume(printable)*.005));stl_union=True
 if not mesh_ok:raise ValueError('STL verification failed; no revision saved')
 data={'schema':1,'units':'mm','bounds':bounds(shape),'faces':faces,'edges':edge_records,'bodies':body_records}
 recipe_path=out/'recipe.json'
 if recipe_path.exists():
  recipe=json.loads(recipe_path.read_text(encoding='utf-8'))
  if not recipe.get('direct_preview'):data['change_preview']=change_preview(bodies,recipe.get('before_step'))
 report={'build':dict(BUILD_STATS),'bounds':data['bounds'],'bodies':len(bodies),'volume':volume(shape),'print_volume':volume(printable),'stl_union':stl_union,'mesh_passed':mesh_ok,'physical_fit_verified':False}
 (out/'view.json').write_text(json.dumps(data));(out/'report.json').write_text(json.dumps(report));return report

def check_protected(s,d,proposal):
 import tempfile
 with tempfile.TemporaryDirectory() as tmp:
  p=Path(tmp);(p/'new.step').write_bytes(s.asset(proposal['revision']['assets']['model.step']));candidate=read_step(p/'new.step')
  for m in d.get('accepted_corrections',[])+d.get('protections',[]):
   (p/'old.step').write_bytes(s.asset(m['asset']));old=read_step(p/'old.step');b=m['bounds']
   from OCP.BRepPrimAPI import BRepPrimAPI_MakeBox
   box=BRepPrimAPI_MakeBox(gp_Pnt(*b[:3]),gp_Pnt(*b[3:])).Shape();before=BRepAlgoAPI_Common(old,box).Shape();after=BRepAlgoAPI_Common(candidate,box).Shape()
   delta=volume(BRepAlgoAPI_Cut(before,after).Shape())+volume(BRepAlgoAPI_Cut(after,before).Shape())
   if delta>max(.0001,volume(before)*1e-7):raise ValueError('Operation changes protected geometry: '+m['text'])

if __name__=='__main__':
 recipe=json.loads(Path(sys.argv[1]).read_text());b,n=build_bodies(recipe['operations'],recipe.get('base_step'));prepared=publish_geometry(b,n,sys.argv[2]);export(b,n,sys.argv[2],prepared)
