"""Elliptical asymmetric fillet on a straight perpendicular corner."""
import math
from OCP.gp import gp_Pnt,gp_Vec,gp_GTrsf,gp_Mat,gp_Trsf
from OCP.GC import GC_MakeArcOfCircle
from OCP.BRepBuilderAPI import BRepBuilderAPI_MakeEdge,BRepBuilderAPI_MakeWire,BRepBuilderAPI_MakeFace,BRepBuilderAPI_GTransform,BRepBuilderAPI_Transform
from OCP.BRepPrimAPI import BRepPrimAPI_MakePrism
from OCP.BRepAlgoAPI import BRepAlgoAPI_Cut
from OCP.BRepCheck import BRepCheck_Analyzer
from OCP.BRepGProp import BRepGProp
from OCP.GProp import GProp_GProps
from OCP.TopExp import TopExp_Explorer
from OCP.TopAbs import TopAbs_FACE,TopAbs_EDGE
from OCP.TopoDS import TopoDS
from conical_fillet import corner_geometry,add,dot,unit


def apply(shape,edge,first,second,flip=False):
 frame=corner_geometry(shape,edge)
 if frame is None:raise ValueError('Asymmetric fillet currently requires a straight edge between perpendicular flat faces')
 p0,_,length,direction,_,_=frame
 adjacent=[];faces=TopExp_Explorer(shape,TopAbs_FACE)
 while faces.More():
  face=TopoDS.Face_s(faces.Current());edges=TopExp_Explorer(face,TopAbs_EDGE)
  while edges.More():
   if edges.Current().IsSame(edge):
    props=GProp_GProps();BRepGProp.SurfaceProperties_s(face,props)
    adjacent.append((props.CentreOfMass().Coord(),props.Mass()));break
   edges.Next()
  faces.Next()
 adjacent.sort(key=lambda row:tuple(round(v,7) for v in [*row[0],row[1]]))
 axes=[]
 for center,_ in adjacent:
  delta=add(center,p0,-1);axes.append(unit(add(delta,direction,-dot(delta,direction))))
 if flip:axes.reverse()
 u,v=axes
 origin=gp_Pnt(0,0,0);a=gp_Pnt(1,0,0);b=gp_Pnt(0,1,0);mid=gp_Pnt(1-1/math.sqrt(2),1-1/math.sqrt(2),0)
 wire=BRepBuilderAPI_MakeWire();wire.Add(BRepBuilderAPI_MakeEdge(origin,a).Edge())
 wire.Add(BRepBuilderAPI_MakeEdge(GC_MakeArcOfCircle(a,mid,b).Value()).Edge());wire.Add(BRepBuilderAPI_MakeEdge(b,origin).Edge())
 local=BRepPrimAPI_MakePrism(BRepBuilderAPI_MakeFace(wire.Wire()).Face(),gp_Vec(0,0,length)).Shape()
 scale=gp_GTrsf();scale.SetVectorialPart(gp_Mat(first,0,0,0,second,0,0,0,1));local=BRepBuilderAPI_GTransform(local,scale,True).Shape()
 placement=gp_Trsf();placement.SetValues(*(value for i in range(3) for value in [u[i],v[i],direction[i],p0[i]]))
 cutter=BRepBuilderAPI_Transform(local,placement,True).Shape()
 outside=BRepAlgoAPI_Cut(cutter,shape).Shape();props=GProp_GProps();BRepGProp.VolumeProperties_s(outside,props)
 if abs(props.Mass())>1e-6:raise ValueError('Asymmetric fillet extends beyond the adjacent faces; reduce the offsets')
 result=BRepAlgoAPI_Cut(shape,cutter);result.Build()
 if not result.IsDone() or not BRepCheck_Analyzer(result.Shape()).IsValid():raise ValueError('Asymmetric fillet failed; reduce the offsets')
 return result.Shape()
