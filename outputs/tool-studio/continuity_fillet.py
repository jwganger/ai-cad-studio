"""Fusion-verified weighted G1 and G2 profiles on square-ended right-angle corners."""
import math
from OCP.gp import gp_Pnt,gp_Vec,gp_Trsf
from OCP.Geom import Geom_BezierCurve,Geom_BSplineCurve
from OCP.TColgp import TColgp_Array1OfPnt
from OCP.TColStd import TColStd_Array1OfReal,TColStd_Array1OfInteger
from OCP.BRepBuilderAPI import BRepBuilderAPI_MakeEdge,BRepBuilderAPI_MakeWire,BRepBuilderAPI_MakeFace,BRepBuilderAPI_Transform
from OCP.BRepPrimAPI import BRepPrimAPI_MakePrism
from OCP.BRepAlgoAPI import BRepAlgoAPI_Cut
from OCP.BRepCheck import BRepCheck_Analyzer
from OCP.BRepGProp import BRepGProp
from OCP.GProp import GProp_GProps
from conical_fillet import corner_geometry

def curve(radius,continuity,weight):
 if continuity=='g1':
  poles=TColgp_Array1OfPnt(1,3);weights=TColStd_Array1OfReal(1,3)
  for i,(x,y,w) in enumerate([(0,radius,1),(0,0,weight/math.sqrt(2)),(radius,0,1)],1):poles.SetValue(i,gp_Pnt(x,y,0));weights.SetValue(i,w)
  return Geom_BezierCurve(poles,weights)
 if continuity!='g2':raise ValueError('Choose Tangent (G1) or Curvature (G2)')
 first=radius*(1-math.pi*weight/16);second=radius*(.75-5*math.pi*weight/48)
 poles=TColgp_Array1OfPnt(1,6)
 for i,(x,y) in enumerate([(0,radius),(0,first),(0,second),(second,0),(first,0),(radius,0)],1):poles.SetValue(i,gp_Pnt(x,y,0))
 knots=TColStd_Array1OfReal(1,3);multiplicities=TColStd_Array1OfInteger(1,3)
 for i,(k,m) in enumerate([(0,5),(.5,1),(1,5)],1):knots.SetValue(i,k);multiplicities.SetValue(i,m)
 return Geom_BSplineCurve(poles,knots,multiplicities,4)

def apply(shape,edge,radius,continuity,weight):
 frame=corner_geometry(shape,edge)
 if frame is None:raise ValueError('This continuity or tangency weight currently requires a straight edge between perpendicular flat faces')
 p0,_,length,direction,u,v=frame;origin=gp_Pnt(0,0,0);a=gp_Pnt(0,radius,0);b=gp_Pnt(radius,0,0)
 wire=BRepBuilderAPI_MakeWire();wire.Add(BRepBuilderAPI_MakeEdge(origin,a).Edge());wire.Add(BRepBuilderAPI_MakeEdge(curve(radius,continuity,weight)).Edge());wire.Add(BRepBuilderAPI_MakeEdge(b,origin).Edge())
 local=BRepPrimAPI_MakePrism(BRepBuilderAPI_MakeFace(wire.Wire()).Face(),gp_Vec(0,0,length)).Shape()
 placement=gp_Trsf();placement.SetValues(*(value for i in range(3) for value in [u[i],v[i],direction[i],p0[i]]));cutter=BRepBuilderAPI_Transform(local,placement,True).Shape()
 outside=BRepAlgoAPI_Cut(cutter,shape).Shape();props=GProp_GProps();BRepGProp.VolumeProperties_s(outside,props)
 if abs(props.Mass())>1e-6:raise ValueError('Fillet extends beyond the adjacent faces; reduce the radius')
 result=BRepAlgoAPI_Cut(shape,cutter);result.Build()
 if not result.IsDone() or not BRepCheck_Analyzer(result.Shape()).IsValid():raise ValueError('Fillet failed; reduce the radius or tangency weight')
 return result.Shape()
