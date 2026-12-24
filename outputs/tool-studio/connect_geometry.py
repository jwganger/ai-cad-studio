"""Hollow, coaxial transition between two selected annular end faces."""
import math
from OCP.TopAbs import TopAbs_WIRE,TopAbs_EDGE,TopAbs_SOLID
from OCP.TopExp import TopExp_Explorer
from OCP.TopoDS import TopoDS
from OCP.BRepAdaptor import BRepAdaptor_Curve
from OCP.GeomAbs import GeomAbs_Circle
from OCP.gp import gp_Pnt,gp_Dir,gp_Ax2,gp_Circ
from OCP.BRepBuilderAPI import BRepBuilderAPI_MakeEdge,BRepBuilderAPI_MakeWire
from OCP.BRepOffsetAPI import BRepOffsetAPI_ThruSections
from OCP.BRepAlgoAPI import BRepAlgoAPI_Cut,BRepAlgoAPI_Fuse

def connect(bodies,op):
 from manual_geometry import selected_planar_face,planar_surface_frame,volume
 first,second=op.get('target'),op.get('other')
 if first==second or second not in bodies:raise ValueError('Select ends on two different bodies')
 def end(body,ident):
  face=selected_planar_face(body,ident);frame=planar_surface_frame(face);circles=[]
  wires=TopExp_Explorer(face,TopAbs_WIRE)
  while wires.More():
   edges=TopExp_Explorer(wires.Current(),TopAbs_EDGE);curves=[]
   while edges.More():
    curve=BRepAdaptor_Curve(TopoDS.Edge_s(edges.Current()))
    if curve.GetType()!=GeomAbs_Circle:raise ValueError('Connect needs circular hollow end faces')
    c=curve.Circle();curves.append((list(c.Location().Coord()),c.Radius(),abs(curve.LastParameter()-curve.FirstParameter())));edges.Next()
   if not curves:raise ValueError('Empty end boundary')
   center,radius,_=curves[0]
   if any(math.dist(c,center)>1e-5 or abs(r-radius)>1e-5 for c,r,_ in curves) or abs(sum(a for _,_,a in curves)-2*math.pi)>1e-5:raise ValueError('Select a complete circular rim')
   circles.append((radius,center));wires.Next()
  if len(circles)!=2:raise ValueError('Select the flat ring at the open end, not a filled disk or curved wall')
  circles.sort();inner,outer=circles
  if math.dist(inner[1],outer[1])>1e-5:raise ValueError('End boundaries must be concentric')
  n=[v*(-1 if frame['reversed'] else 1) for v in frame['normal']]
  return outer[1],inner[0],outer[0],n
 a,ai,ao,an=end(bodies[first],op.get('first_face'));b,bi,bo,bn=end(bodies[second],op.get('second_face'))
 gap=math.dist(a,b)
 if gap<1e-5:raise ValueError('The selected ends need a gap to connect')
 axis=[(y-x)/gap for x,y in zip(a,b)]
 if sum(x*y for x,y in zip(an,axis))<.99999 or sum(x*y for x,y in zip(bn,axis))>-.99999:raise ValueError('Choose facing, aligned circular ends')
 def loft(r1,r2):
  builder=BRepOffsetAPI_ThruSections(True,True,1e-7)
  for center,radius in [(a,r1),(b,r2)]:
   edge=BRepBuilderAPI_MakeEdge(gp_Circ(gp_Ax2(gp_Pnt(*center),gp_Dir(*axis)),radius)).Edge()
   builder.AddWire(BRepBuilderAPI_MakeWire(edge).Wire())
  builder.Build()
  if not builder.IsDone():raise ValueError('Could not build connecting transition')
  return builder.Shape()
 bridge=BRepAlgoAPI_Cut(loft(ao,bo),loft(ai,bi)).Shape()
 result=BRepAlgoAPI_Fuse(bodies[first],bridge).Shape();result=BRepAlgoAPI_Fuse(result,bodies[second]).Shape()
 solids=TopExp_Explorer(result,TopAbs_SOLID);count=0
 while solids.More():count+=1;solids.Next()
 if count!=1:raise ValueError('Connection did not join both bodies into one solid')
 expected=volume(bodies[first])+volume(bodies[second])+math.pi*gap/3*(ao*ao+ao*bo+bo*bo-ai*ai-ai*bi-bi*bi)
 if abs(volume(result)-expected)>max(.001,expected*1e-6):raise ValueError('Connection overlaps existing geometry; choose the facing open ends')
 return result
