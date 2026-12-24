import sys
sys.path.insert(0,'outputs/tool-studio')
from manual_geometry import *
from parametric_reducer import DEFAULTS
base={'id':'reducer','type':'reducer','parameters':DEFAULTS}
bodies,_=build_bodies([base]);body=bodies['reducer'];ex=TopExp_Explorer(body,TopAbs_FACE)
while ex.More():
 f=TopoDS.Face_s(ex.Current());a=BRepAdaptor_Surface(f)
 if str(a.GetType()).endswith('Cylinder') and abs(a.Cylinder().Radius()-40)<1e-6:face=f;break
 ex.Next()
op={'id':'tab','type':'extrude','profile':'rectangle','width':10,'height':10,'origin':[47,-5,120],'rotation':[90,0,90],'length':0,'extent':'to_face','to_body':'reducer','to_face':face_descriptor(face),'to_point':[40,0,125]}
result,_=build_bodies([base,op]);tab=result['tab'];assert 700<volume(tab)<730
assert any(face_description(TopoDS.Face_s(f))['kind']=='CYLINDER' for f in []) is False
ex=TopExp_Explorer(tab,TopAbs_FACE);curved=False
while ex.More():
 if face_description(TopoDS.Face_s(ex.Current()))['kind']=='CYLINDER':curved=True
 ex.Next()
assert curved,'End cap was flattened'
joined,_=build_bodies([base,{**op,'mode':'join','target':'reducer'}]);assert abs(volume(joined['reducer'])-volume(body)-volume(tab))<.01
box={'id':'box','type':'extrude','profile':'rectangle','width':20,'height':20,'length':20};bs,_=build_bodies([box]);ex=TopExp_Explorer(bs['box'],TopAbs_FACE)
while ex.More():
 f=TopoDS.Face_s(ex.Current())
 if face_description(f)['center'][2]==20:top=f;break
 ex.Next()
plane={'id':'pad','type':'extrude','profile':'rectangle','width':5,'height':5,'origin':[5,5,30],'length':0,'extent':'to_face','to_body':'box','to_face':face_descriptor(top),'to_point':[10,10,20]}
bs,_=build_bodies([box,plane]);assert abs(volume(bs['pad'])-250)<1e-5
try:build_bodies([base,{**op,'to_face':'missing'}])
except ValueError:pass
else:raise AssertionError('Invalid face allowed')
print('PASS curved cylinder termination, planar termination, Join and stale face rejection')
import json
from pathlib import Path
Path('work/to-face-fixture.json').write_text(json.dumps([base,op]))
