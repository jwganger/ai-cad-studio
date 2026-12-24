"""Resolve saved dimensional formulas without executing code."""
import ast,copy,math,operator,re

def values(operations):
 from parametric_reducer import evaluate
 result={}
 for op in operations:
  if op.get('type')=='reducer' and not op.get('suppressed'):result.update(evaluate(op['parameters']))
 return result

def evaluate(text,parameters):
 if not isinstance(text,str) or not 0<len(text)<=160:raise ValueError('Invalid dimension formula')
 def calc(n):
  if isinstance(n,ast.Constant) and type(n.value) in (int,float):return n.value
  if isinstance(n,ast.Name):
   if n.id not in parameters:raise ValueError('Unknown parameter: '+n.id)
   return parameters[n.id]
  if isinstance(n,ast.UnaryOp) and type(n.op) in (ast.UAdd,ast.USub):return calc(n.operand)*(1 if isinstance(n.op,ast.UAdd) else -1)
  if isinstance(n,ast.BinOp) and type(n.op) in (ast.Add,ast.Sub,ast.Mult,ast.Div):return {ast.Add:operator.add,ast.Sub:operator.sub,ast.Mult:operator.mul,ast.Div:operator.truediv}[type(n.op)](calc(n.left),calc(n.right))
  raise ValueError('Use numbers, parameter names, +, -, *, / and parentheses')
 try:n=float(calc(ast.parse(text.strip(),mode='eval').body))
 except (SyntaxError,ZeroDivisionError,OverflowError) as e:raise ValueError('Invalid dimension formula: '+text) from e
 if not math.isfinite(n) or abs(n)>10000:raise ValueError('Dimension is outside -10000 to 10000')
 return n

def resolve(record,parameters):
 record=copy.deepcopy(record)
 for key,item in list(record.items()):
  if isinstance(item,dict) and 'expressions' in item:record[key]=resolve(item,parameters)
  elif isinstance(item,list):record[key]=[resolve(v,parameters) if isinstance(v,dict) else v for v in item]
 expressions=record.get('expressions',{})
 if not isinstance(expressions,dict) or len(expressions)>100:raise ValueError('Invalid dimension bindings')
 for path,text in expressions.items():
  if not isinstance(path,str) or not re.fullmatch(r'[A-Za-z][A-Za-z0-9_]*(?:\.[A-Za-z0-9_]+)*',path):raise ValueError('Invalid dimension path')
  target=record;parts=path.split('.')
  for key in parts[:-1]:target=target[int(key)] if isinstance(target,list) else target[key]
  key=int(parts[-1]) if isinstance(target,list) else parts[-1]
  if not isinstance(target[key],(int,float)):raise ValueError('Formula must refer to a numeric dimension')
  target[key]=evaluate(text,parameters)
 if record.get('transform_recipe'):
  import numpy as np
  recipe=record['transform_recipe'];matrix=np.asarray(recipe['base'],dtype=float)
  if matrix.shape!=(4,4) or not np.isfinite(matrix).all() or len(recipe['steps'])>100:raise ValueError('Invalid movement formula')
  for step in recipe['steps']:
   axis=np.asarray(step['axis'],dtype=float);pivot=np.asarray(step['pivot'],dtype=float)
   if axis.shape!=(3,) or pivot.shape!=(3,) or not np.isfinite(axis).all() or not np.isfinite(pivot).all() or abs(np.linalg.norm(axis)-1)>1e-5:raise ValueError('Invalid movement axis')
   if step.get('local'):
    axis=matrix[:3,:3]@axis;pivot=matrix[:3,:3]@pivot+matrix[:3,3]
   amount=evaluate(step['amount'],parameters);change=np.eye(4)
   if step['kind']=='rotate':
    x,y,z=axis;a=math.radians(amount);cross=np.array([[0,-z,y],[z,0,-x],[-y,x,0]])
    rotation=np.eye(3)*math.cos(a)+(1-math.cos(a))*np.outer(axis,axis)+math.sin(a)*cross
    change[:3,:3]=rotation;change[:3,3]=pivot-rotation@pivot
   else:
    change[:3,3]=axis*amount
    if 'second' in step:
     second=np.asarray(step['second']);second=matrix[:3,:3]@second if step.get('local') else second
     change[:3,3]+=second*evaluate(step['amount2'],parameters)
   matrix=change@matrix
  record['transform']=matrix.tolist()
 return record

def resolve_operations(operations):
 parameters=values(operations)
 return [resolve(op,parameters) for op in operations]
