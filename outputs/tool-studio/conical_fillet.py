"""Exact two-radius transition on a straight, square-ended convex corner.

Fusion uses a cone here; OCCT's two-radius fillet overload uses a smoothed
radius law. Return None outside this verified construction's domain.
"""
import math
from OCP.BRepAdaptor import BRepAdaptor_Curve, BRepAdaptor_Surface
from OCP.GeomAbs import GeomAbs_Line, GeomAbs_Plane
from OCP.TopAbs import TopAbs_FACE, TopAbs_EDGE, TopAbs_REVERSED
from OCP.TopExp import TopExp_Explorer
from OCP.TopoDS import TopoDS
from OCP.gp import gp_Pnt, gp_Dir, gp_Ax2
from OCP.BRepBuilderAPI import BRepBuilderAPI_MakePolygon
from OCP.BRepOffsetAPI import BRepOffsetAPI_ThruSections
from OCP.BRepPrimAPI import BRepPrimAPI_MakeCone
from OCP.BRepAlgoAPI import BRepAlgoAPI_Cut
from OCP.BRepClass3d import BRepClass3d_SolidClassifier
from OCP.TopAbs import TopAbs_IN
from OCP.BRepCheck import BRepCheck_Analyzer
from OCP.BRepGProp import BRepGProp
from OCP.GProp import GProp_GProps


def dot(a,b):return sum(x*y for x,y in zip(a,b))
def add(a,b,scale=1):return tuple(x+scale*y for x,y in zip(a,b))
def unit(a):
 length=math.sqrt(dot(a,a));return tuple(x/length for x in a)


def corner_geometry(shape,edge):
 curve=BRepAdaptor_Curve(edge)
 if curve.GetType()!=GeomAbs_Line:return None
 p0=curve.Value(curve.FirstParameter()).Coord();p1=curve.Value(curve.LastParameter()).Coord()
 length=math.dist(p0,p1);direction=unit(add(p1,p0,-1));normals=[];caps=[False,False]
 explorer=TopExp_Explorer(shape,TopAbs_FACE)
 while explorer.More():
  face=TopoDS.Face_s(explorer.Current());surface=BRepAdaptor_Surface(face)
  adjacent=False;candidate=TopExp_Explorer(face,TopAbs_EDGE)
  while candidate.More():
   if candidate.Current().IsSame(edge):adjacent=True;break
   candidate.Next()
  if surface.GetType()==GeomAbs_Plane:
   plane=surface.Plane();normal=plane.Axis().Direction().Coord()
   if face.Orientation()==TopAbs_REVERSED:normal=tuple(-v for v in normal)
   if adjacent:normals.append(normal)
   elif abs(dot(normal,direction))>1-1e-8:
    for i,p in enumerate([p0,p1]):
     if plane.Distance(gp_Pnt(*p))<1e-7:caps[i]=True
  elif adjacent:return None
  explorer.Next()
 # Restrict to the perpendicular-face fixture verified directly in Fusion.
 if len(normals)!=2 or abs(dot(*normals))>1e-8 or not all(caps):return None
 u=tuple(-v for v in normals[0]);v=tuple(-v for v in normals[1])
 middle=add(p0,direction,length/2);probe=add(add(middle,u,1e-4),v,1e-4)
 if BRepClass3d_SolidClassifier(shape,gp_Pnt(*probe),1e-8).State()!=TopAbs_IN:return None
 return p0,p1,length,direction,u,v


def apply(shape,edge,r0,r1):
 if min(r0,r1)<=0 or abs(r1-r0)<1e-8:return None
 frame=corner_geometry(shape,edge)
 if frame is None:return None
 p0,p1,length,direction,u,v=frame
 if r1<r0:p0,p1=p1,p0;r0,r1=r1,r0;direction=tuple(-x for x in direction)
 slope=(r1-r0)/length
 apex=add(p0,direction,-r0/slope)
 axis=unit(add(add(direction,u,slope),v,slope))
 angle=math.asin(slope/math.sqrt(1+2*slope*slope))
 height=(length+r0/slope+2*max(r0,r1))*math.sqrt(1+2*slope*slope)
 cone=BRepPrimAPI_MakeCone(gp_Ax2(gp_Pnt(*apex),gp_Dir(*axis)),0,height*math.tan(angle),height).Shape()
 loft=BRepOffsetAPI_ThruSections(True,True)
 for p,r in [(p0,r0),(p1,r1)]:
  polygon=BRepBuilderAPI_MakePolygon()
  for point in [p,add(p,u,r),add(p,v,r)]:polygon.Add(gp_Pnt(*point))
  polygon.Close();loft.AddWire(polygon.Wire())
 loft.Build()
 outside=BRepAlgoAPI_Cut(loft.Shape(),shape).Shape()
 props=GProp_GProps();BRepGProp.VolumeProperties_s(outside,props)
 if abs(props.Mass())>1e-6:raise ValueError('Variable fillet extends beyond the adjacent faces; reduce the radii')
 cutter=BRepAlgoAPI_Cut(loft.Shape(),cone);cutter.Build()
 result=BRepAlgoAPI_Cut(shape,cutter.Shape());result.Build()
 if not result.IsDone() or not BRepCheck_Analyzer(result.Shape()).IsValid():raise ValueError('Variable fillet failed; reduce the radii')
 return result.Shape()
