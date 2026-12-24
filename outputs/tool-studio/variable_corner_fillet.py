"""Variable circular sections on a straight, square-ended convex corner.

Uses a natural radius spline and tilted circular sections. This avoids
OCCT's endpoint-smoothed radius law and coincident tube/wedge Booleans.
Native surface comparisons are retained in the parity audit.
"""
import math
from scipy.interpolate import CubicSpline
from OCP.gp import gp_Pnt,gp_Trsf
from OCP.GC import GC_MakeArcOfCircle
from OCP.BRepBuilderAPI import BRepBuilderAPI_MakeEdge,BRepBuilderAPI_MakeWire,BRepBuilderAPI_MakePolygon,BRepBuilderAPI_Transform
from OCP.BRepOffsetAPI import BRepOffsetAPI_ThruSections
from OCP.BRepAlgoAPI import BRepAlgoAPI_Cut
from OCP.BRepCheck import BRepCheck_Analyzer
from OCP.BRepGProp import BRepGProp
from OCP.GProp import GProp_GProps
from conical_fillet import corner_geometry,add,unit


def apply(shape,edge,values):
 if len(values)<3 or min(r for _,r in values)<=0:return None
 if max(r for _,r in values)-min(r for _,r in values)<1e-8:return None
 frame=corner_geometry(shape,edge)
 if frame is None:return None
 p0,_,length,direction,u,v=frame
 placement=gp_Trsf();placement.SetValues(*(value for i in range(3) for value in [u[i],v[i],direction[i],p0[i]]))
 # Construct in one canonical frame: OCCT's loft seam matching otherwise
 # changes its choice after a rigid rotation of the same source corner.
 p0=(0,0,0);direction=(0,0,1);u=(1,0,0);v=(0,1,0)
 xs=[p*length for p,_ in values];law=CubicSpline(xs,[r for _,r in values],bc_type='natural')
 positions=set(length*i/60 for i in range(61))
 for a,b in zip(xs,xs[1:]):positions.update(a+(b-a)*i/8 for i in range(9))
 distinct=[]
 for z in sorted(positions):
  if not distinct or z-distinct[-1]>length*1e-10:distinct.append(z)
 samples=[(z,float(law(z)),float(law(z,1))) for z in distinct]
 if any(r<=0 for _,r,_ in samples):raise ValueError('The radius transition crosses zero; adjust the radius points')
 # Planar end caps lie beyond the source solid. The circular profiles inside
 # the solid retain the actual endpoint slope and the complete radius law.
 extended=[]
 for z,r,slope,sign in [(0,samples[0][1],samples[0][2],-1),(length,samples[-1][1],samples[-1][2],1)]:
  extent=min(length*.1,r/(2*max(abs(slope),1e-8)))
  outer=r+sign*extent*slope
  extended.extend([(z+sign*extent,outer,slope),(z+sign*extent*1.5,outer,0),(z+sign*extent*2,outer,0)])
 cutter=BRepOffsetAPI_ThruSections(True,False,1e-6);wedge=BRepOffsetAPI_ThruSections(True,False,1e-6)
 for z,r,slope in sorted(samples+extended):
  origin=add(p0,direction,z);a=add(origin,u,r);b=add(origin,v,r)
  offset=slope*r/(1+2*slope*slope);c=r-slope*offset
  center=add(add(add(origin,direction,-offset),u,c),v,c)
  chord_center=add(add(origin,u,r/2),v,r/2)
  radial=unit(add(chord_center,center,-1));radius=r*math.sqrt((1+slope*slope)/(1+2*slope*slope))
  mid=add(center,radial,radius);wire=BRepBuilderAPI_MakeWire()
  wire.Add(BRepBuilderAPI_MakeEdge(gp_Pnt(*origin),gp_Pnt(*a)).Edge())
  wire.Add(BRepBuilderAPI_MakeEdge(GC_MakeArcOfCircle(gp_Pnt(*a),gp_Pnt(*mid),gp_Pnt(*b)).Value()).Edge())
  wire.Add(BRepBuilderAPI_MakeEdge(gp_Pnt(*b),gp_Pnt(*origin)).Edge());cutter.AddWire(wire.Wire())
  if 0<=z<=length:
   polygon=BRepBuilderAPI_MakePolygon()
   for point in [origin,a,b]:polygon.Add(gp_Pnt(*point))
   polygon.Close();wedge.AddWire(polygon.Wire())
 cutter.Build();wedge.Build()
 if not cutter.IsDone() or not wedge.IsDone():raise ValueError('The radius transition cannot form a solid; adjust the radius points')
 cutter_shape=BRepBuilderAPI_Transform(cutter.Shape(),placement,True).Shape()
 wedge_shape=BRepBuilderAPI_Transform(wedge.Shape(),placement,True).Shape()
 outside=BRepAlgoAPI_Cut(wedge_shape,shape).Shape();props=GProp_GProps();BRepGProp.VolumeProperties_s(outside,props)
 if abs(props.Mass())>1e-5:raise ValueError('Variable fillet extends beyond the adjacent faces; reduce the radii')
 if not BRepCheck_Analyzer(cutter_shape).IsValid():raise ValueError('The variable fillet overlaps itself; adjust the radius points')
 result=BRepAlgoAPI_Cut(shape,cutter_shape);result.Build()
 if not result.IsDone() or not BRepCheck_Analyzer(result.Shape()).IsValid():raise ValueError('Variable fillet failed; adjust the radius points')
 return result.Shape()
