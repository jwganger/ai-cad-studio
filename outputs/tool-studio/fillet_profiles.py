"""Validated radius laws for a single Fillet selection set."""
from OCP.TColgp import TColgp_Array1OfPnt2d
from OCP.gp import gp_Pnt2d


def profile(group,number):
 mode=group.get('radius_type','constant')
 if mode in ('constant','chord'):return mode,number(group.get('radius',1),.01,100)
 if mode=='asymmetric':
  if not isinstance(group.get('flip',False),bool):raise ValueError('Choose a valid Flip setting')
  return mode,(number(group.get('radius',1),.01,100),number(group.get('radius2',group.get('radius',1)),.01,100),group.get('flip',False))
 if mode!='variable':raise ValueError('Choose a supported fillet radius type')
 points=group.get('radius_points')
 if not isinstance(points,list) or not 2<=len(points)<=100:raise ValueError('Variable fillet needs start, end, and optional intermediate radius points')
 values=[]
 for point in points:
  if not isinstance(point,dict):raise ValueError('Use position and radius for each radius point')
  values.append((number(point.get('position'),0,1),number(point.get('radius'),0,100)))
 values.sort()
 if values[0][0]!=0 or values[-1][0]!=1:raise ValueError('Variable fillet must include start at 0 and end at 1')
 if any(b[0]-a[0]<1e-8 for a,b in zip(values,values[1:])):raise ValueError('Radius points must have different positions')
 if not any(radius>0 for _,radius in values):raise ValueError('At least one radius must be positive')
 return mode,values


def add(builder,edge,law):
 mode,values=law
 if mode=='constant':builder.Add(values,edge);return
 if len(values)==2:builder.Add(values[0][1],values[-1][1],edge);return
 points=TColgp_Array1OfPnt2d(1,len(values))
 for index,(position,radius) in enumerate(values,1):points.SetValue(index,gp_Pnt2d(position,radius))
 builder.Add(points,edge)


def style(group,number):
 continuity=group.get('continuity','g1');weight=number(group.get('tangency_weight',1),.1,2)
 if continuity not in ('g1','g2'):raise ValueError('Choose Tangent (G1) or Curvature (G2)')
 if group.get('radius_type')=='asymmetric' and continuity!='g1':raise ValueError('Asymmetric fillets require Tangent (G1) continuity')
 return continuity,weight
