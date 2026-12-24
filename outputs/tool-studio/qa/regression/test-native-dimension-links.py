import sys,math
sys.path.insert(0,'outputs/tool-studio')
from dimension_expressions import resolve
from manual_geometry import build_bodies,volume
from parametric_reducer import DEFAULTS
identity=[[1,0,0,0],[0,1,0,0],[0,0,1,0],[0,0,0,1]]
move={'transform':identity,'transform_recipe':{'base':identity,'steps':[{'kind':'translate','local':True,'axis':[1,0,0],'pivot':[0,0,0],'amount':'wall * 2'},{'kind':'rotate','local':True,'axis':[0,0,1],'pivot':[0,0,0],'amount':'90'}]}}
a=resolve(move,{'wall':5});b=resolve(move,{'wall':6})
assert abs(a['transform'][0][3]-10)<1e-8 and abs(b['transform'][0][3]-12)<1e-8
assert abs(b['transform'][1][0]-1)<1e-8
ops=[dict(id='r',type='reducer',parameters=DEFAULTS),dict(id='box',type='extrude',profile='rectangle',width=10,height=10,length=1,expressions={'length':'wall_thickness * 2'})]
bodies,_=build_bodies(ops);assert abs(volume(bodies['box'])-1000)<1e-5
ops[0]['parameters']={**DEFAULTS,'wall_thickness':'6'}
bodies,_=build_bodies(ops);assert abs(volume(bodies['box'])-1200)<1e-5
print('PASS native extrusion and local move/rotation recompute from parameter changes')
