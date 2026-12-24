import sys
sys.path.insert(0,'outputs/tool-studio')
from manual_geometry import build_bodies,volume,bounds
base={'id':'box','type':'extrude','profile':'rectangle','width':20,'height':20,'length':10}
for depth in [-5,5]:
 op={'id':'pad','type':'extrude','profile':'circle','width':4,'origin':[10,10,10],'length':depth,'mode':'cut' if depth<0 else 'join','target':'box'}
 bodies,_=build_bodies([base,op]);assert abs(volume(bodies['box'])-(4000+depth*3.141592653589793*4))<1e-6
try:build_bodies([{**base,'length':0}]);raise AssertionError('Zero accepted')
except ValueError:pass
print('PASS positive Join, negative Cut, zero distance rejected')
