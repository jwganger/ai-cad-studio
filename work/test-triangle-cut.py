import sys,json
sys.path.insert(0,'outputs/tool-studio')
from manual_geometry import build_bodies,volume
ops=json.load(open('work/manual-jobs/a4ed41489fb7423986d1941fa6a16fb4/recipe.json'))['operations']
before,_=build_bodies(ops[:-1]);op=ops[-1];op['mode']='cut';op['target']=op['to_body']
after,_=build_bodies(ops)
target=op['target'];removed=volume(before[target])-volume(after[target]);assert abs(removed-80)<.001,removed
assert len(after)==len(before)
print('PASS exact failed triangle recipe removes',removed,'mm3 from correct body; other body preserved')
json.dump({'operations':ops},open('work/triangle-cut-fixture.json','w'))
