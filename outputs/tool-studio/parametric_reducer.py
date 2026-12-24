"""Concentric hollow reducer with named dimensions and safe arithmetic formulas."""
import ast,math,operator,re,keyword
DEFAULTS={'small_diameter':'60','large_diameter':'80','wall_thickness':'5','small_length':'50','transition_length':'50','large_length':'50','small_chamfer':'0','large_chamfer':'0'}
DERIVED={'small_inner':'small_diameter - 2 * wall_thickness','large_inner':'large_diameter - 2 * wall_thickness','upper_z':'small_length + transition_length','total_height':'upper_z + large_length'}
def evaluate(parameters):
 if not isinstance(parameters,dict) or not set(DEFAULTS).issubset(parameters):raise ValueError('Provide all reducer parameters')
 if len(parameters)>64:raise ValueError('Use at most 64 parameters')
 for name in parameters:
  if not isinstance(name,str) or not re.fullmatch(r'[A-Za-z][A-Za-z0-9_]{0,47}',name) or keyword.iskeyword(name) or name in DERIVED:raise ValueError('Invalid or reserved parameter name: '+str(name))
 expressions={**parameters,**DERIVED};values={};visiting=set()
 def resolve(name):
  if name in values:return values[name]
  if name not in expressions:raise ValueError('Unknown parameter: '+name)
  if name in visiting:raise ValueError('Circular formula involving '+name)
  text=str(expressions[name])
  if len(text)>160:raise ValueError('Formula is too long: '+name)
  visiting.add(name)
  def calc(node):
   if isinstance(node,ast.Constant) and type(node.value) in (int,float):return node.value
   if isinstance(node,ast.Name):return resolve(node.id)
   if isinstance(node,ast.UnaryOp) and isinstance(node.op,(ast.UAdd,ast.USub)):return calc(node.operand)*(1 if isinstance(node.op,ast.UAdd) else -1)
   if isinstance(node,ast.BinOp) and type(node.op) in (ast.Add,ast.Sub,ast.Mult,ast.Div):return {ast.Add:operator.add,ast.Sub:operator.sub,ast.Mult:operator.mul,ast.Div:operator.truediv}[type(node.op)](calc(node.left),calc(node.right))
   raise ValueError('Use numbers, parameter names, +, -, *, / and parentheses')
  try:value=float(calc(ast.parse(text,mode='eval').body))
  except (SyntaxError,ZeroDivisionError,OverflowError) as exc:raise ValueError('Invalid formula for '+name) from exc
  if not math.isfinite(value) or abs(value)>10000:raise ValueError('Parameter out of range: '+name)
  visiting.remove(name);values[name]=value;return value
 for name in expressions:resolve(name)
 for name in ['small_diameter','large_diameter','wall_thickness','small_length','transition_length','large_length','small_inner','large_inner']:
  if values[name]<=0:raise ValueError(name+' must be greater than zero')
 for name in ['small_chamfer','large_chamfer']:
  if not 0<=values[name]<values['wall_thickness']:raise ValueError(name+' must be nonnegative and smaller than wall_thickness')
 return values

def shape(operation):
 from OCP.gp import gp_Ax2,gp_Pnt,gp_Dir
 from OCP.BRepPrimAPI import BRepPrimAPI_MakeCylinder,BRepPrimAPI_MakeCone
 from OCP.BRepAlgoAPI import BRepAlgoAPI_Fuse,BRepAlgoAPI_Cut
 from manual_geometry import edges,number
 from edge_treatment import treatment
 v=evaluate(operation['parameters']);origin=operation.get('origin',[0,0,0])
 def axis(z):return gp_Ax2(gp_Pnt(origin[0],origin[1],origin[2]+z),gp_Dir(0,0,1))
 def envelope(a,b):
  lower=BRepPrimAPI_MakeCylinder(axis(0),a,v['small_length']).Shape()
  mid=(BRepPrimAPI_MakeCylinder(axis(v['small_length']),a,v['transition_length']) if abs(a-b)<1e-9 else BRepPrimAPI_MakeCone(axis(v['small_length']),a,b,v['transition_length'])).Shape()
  upper=BRepPrimAPI_MakeCylinder(axis(v['upper_z']),b,v['large_length']).Shape()
  return BRepAlgoAPI_Fuse(BRepAlgoAPI_Fuse(lower,mid).Shape(),upper).Shape()
 result=BRepAlgoAPI_Cut(envelope(v['small_diameter']/2,v['large_diameter']/2),envelope(v['small_inner']/2,v['large_inner']/2)).Shape()
 for end,z,radius in [('small',0,v['small_diameter']/2),('large',v['total_height'],v['large_diameter']/2)]:
  size=v[end+'_chamfer']
  if not size:continue
  ids=[key for key,(_,row) in edges(result).items() if row.get('circle') and abs(row['circle']['radius']-radius)<1e-6 and abs(row['circle']['center'][2]-origin[2]-z)<1e-6]
  if not ids:raise ValueError('Could not locate the '+end+' outside rim')
  result=treatment(result,{'type':'chamfer','edges':ids,'radius':size},number)
 return result

def infer(operations):
 from manual_geometry import build_bodies,edges
 if len(operations)!=3 or [o['type'] for o in operations]!=['extrude','extrude','connect']:raise ValueError('Automatic setup currently supports two straight hollow extrusions joined with Connect. Remove later features with Undo before converting, or open an existing parametric reducer.')
 bodies,names=build_bodies(operations[:2]);tubes=[]
 for op in operations[:2]:
  if op.get('mode','new')!='new':raise ValueError('Setup needs separate hollow extrusions')
  rings=[row['circle'] for _,row in edges(bodies[op['id']]).values() if row.get('circle')]
  if not rings or any(abs(abs(c['normal'][2])-1)>1e-6 for c in rings):raise ValueError('Reducer must be aligned with Z')
  radii=sorted(set(round(c['radius'],6) for c in rings));zs=sorted(set(round(c['center'][2],6) for c in rings))
  if len(radii)!=2 or len(zs)!=2:raise ValueError('Each extrusion must have one circular bore and two flat ends')
  center=rings[0]['center'][:2]
  if any(math.dist(c['center'][:2],center)>1e-5 for c in rings):raise ValueError('Circles must be concentric')
  tubes.append((zs,radii,center))
 tubes.sort();(z1,r1,c1),(z2,r2,c2)=tubes
 if math.dist(c1,c2)>1e-5 or z2[0]<=z1[1] or abs((r1[1]-r1[0])-(r2[1]-r2[0]))>1e-5:raise ValueError('Setup needs concentric tubes with matching wall thickness and a gap')
 params={**DEFAULTS,'small_diameter':str(2*r1[1]),'large_diameter':str(2*r2[1]),'wall_thickness':str(r1[1]-r1[0]),'small_length':str(z1[1]-z1[0]),'transition_length':str(z2[0]-z1[1]),'large_length':str(z2[1]-z2[0])}
 return {'id':operations[2]['target'],'type':'reducer','name':'Parametric reducer','component_id':operations[1].get('component_id','component-1'),'origin':[*c1,z1[0]],'parameters':params}
