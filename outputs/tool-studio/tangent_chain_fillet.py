"""Stop constant-radius fillets at cylindrical end faces instead of following a chain."""
import math
from OCP.BRepAdaptor import BRepAdaptor_Curve,BRepAdaptor_Surface
from OCP.BRep import BRep_Tool
from OCP.GeomAbs import GeomAbs_Line,GeomAbs_Plane,GeomAbs_Cylinder
from OCP.TopAbs import TopAbs_FACE,TopAbs_EDGE,TopAbs_VERTEX,TopAbs_REVERSED,TopAbs_IN,TopAbs_SOLID
from OCP.TopExp import TopExp_Explorer
from OCP.TopoDS import TopoDS
from OCP.gp import gp_Pnt,gp_Vec,gp_Trsf
from OCP.BRepBuilderAPI import BRepBuilderAPI_MakeEdge,BRepBuilderAPI_MakeWire,BRepBuilderAPI_MakeFace,BRepBuilderAPI_Transform
from OCP.BRepPrimAPI import BRepPrimAPI_MakePrism
from OCP.BRepAlgoAPI import BRepAlgoAPI_Cut
from OCP.BRepCheck import BRepCheck_Analyzer
from OCP.BRepGProp import BRepGProp
from OCP.GProp import GProp_GProps
from continuity_fillet import curve
from conical_fillet import add,dot,unit


def members(shape,kind):
 ex=TopExp_Explorer(shape,kind)
 while ex.More():yield ex.Current();ex.Next()


def apply(shape,edge,radius):
 c=BRepAdaptor_Curve(edge)
 if c.GetType()!=GeomAbs_Line:raise ValueError('Tangent Chain off on curved edges is not yet supported')
 p0=c.Value(c.FirstParameter()).Coord();p1=c.Value(c.LastParameter()).Coord();length=math.dist(p0,p1);direction=unit(add(p1,p0,-1))
 faces=[TopoDS.Face_s(f) for f in members(shape,TopAbs_FACE)]
 adjacent=[f for f in faces if any(e.IsSame(edge) for e in members(f,TopAbs_EDGE))]
 normals=[]
 for f in adjacent:
  s=BRepAdaptor_Surface(f)
  if s.GetType()!=GeomAbs_Plane:raise ValueError('Tangent Chain off currently requires two flat adjoining faces')
  n=s.Plane().Axis().Direction().Coord();normals.append(tuple((-1 if f.Orientation()==TopAbs_REVERSED else 1)*x for x in n))
 if len(normals)!=2 or abs(dot(*normals))>1e-8:raise ValueError('Tangent Chain off for this corner angle is not yet supported')
 u,v=[tuple(-x for x in n) for n in normals]
 # Only outer support-plane corners: an unbounded subtraction could otherwise cut unrelated geometry.
 for vertex in members(shape,TopAbs_VERTEX):
  point=BRep_Tool.Pnt_s(TopoDS.Vertex_s(vertex)).Coord()
  if min(dot(add(point,p0,-1),u),dot(add(point,p0,-1),v)) < -1e-6:raise ValueError('Tangent Chain off for this concave or recessed corner is not yet supported')
 extensions=[]
 for point in [p0,p1]:
  caps=[f for f in faces if not any(f.IsSame(a) for a in adjacent) and any(math.dist(BRep_Tool.Pnt_s(TopoDS.Vertex_s(vertex)).Coord(),point)<1e-6 for vertex in members(f,TopAbs_VERTEX))]
  if len(caps)!=1:raise ValueError('Tangent Chain off at this multi-face junction is not yet supported')
  surface=BRepAdaptor_Surface(caps[0]);extension=0
  if surface.GetType()==GeomAbs_Plane:
   if abs(dot(surface.Plane().Axis().Direction().Coord(),direction))<1-1e-8:raise ValueError('Tangent Chain off with an angled end face is not yet supported')
  elif surface.GetType()==GeomAbs_Cylinder:
   cylinder=surface.Cylinder();axis=cylinder.Axis().Direction().Coord();center=cylinder.Location().Coord();r=cylinder.Radius()
   offset=add(center,point,-1);radial=add(offset,axis,-dot(offset,axis))
   if not any(abs(dot(axis,a))>1-1e-8 and math.dist(radial,tuple(r*x for x in b))<1e-6 for a,b in [(u,v),(v,u)]):raise ValueError('Tangent Chain off needs a tangent cylindrical end face')
   if radius>=r-1e-7:raise ValueError('Reduce the radius below the adjoining end-face radius')
   extension=r
  else:raise ValueError('Tangent Chain off with this end surface is not yet supported')
  extensions.append(extension)
 origin=gp_Pnt(0,0,0);a=gp_Pnt(0,radius,0);b=gp_Pnt(radius,0,0)
 wire=BRepBuilderAPI_MakeWire();wire.Add(BRepBuilderAPI_MakeEdge(origin,a).Edge());wire.Add(BRepBuilderAPI_MakeEdge(curve(radius,'g1',1)).Edge());wire.Add(BRepBuilderAPI_MakeEdge(b,origin).Edge())
 def prism(start,span):
  local=BRepPrimAPI_MakePrism(BRepBuilderAPI_MakeFace(wire.Wire()).Face(),gp_Vec(0,0,span)).Shape();placement=gp_Trsf();placement.SetValues(*(value for i in range(3) for value in [u[i],v[i],direction[i],start[i]]))
  return BRepBuilderAPI_Transform(local,placement,True).Shape()
 # Validate all of the selected span, including small holes or recesses that point probes could miss.
 outside=BRepAlgoAPI_Cut(prism(p0,length),shape).Shape();props=GProp_GProps();BRepGProp.VolumeProperties_s(outside,props)
 if abs(props.Mass())>1e-6:raise ValueError('Fillet extends beyond the adjacent faces; reduce the radius')
 cutter=prism(add(p0,direction,-extensions[0]),length+sum(extensions));cut=BRepAlgoAPI_Cut(shape,cutter);cut.Build()
 if not cut.IsDone() or not BRepCheck_Analyzer(cut.Shape()).IsValid() or len(list(members(cut.Shape(),TopAbs_SOLID)))!=1:raise ValueError('Fillet failed; reduce the radius')
 return cut.Shape()
