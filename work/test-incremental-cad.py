import sys,os,json,time,tempfile,copy
sys.path.insert(0,'outputs/tool-studio')
import manual_geometry as g,geometry_cache as cache
with tempfile.TemporaryDirectory() as tmp:
 cache.ROOT=__import__('pathlib').Path(tmp)
 ops=json.load(open('work/circle-cut-fixture.json'))['operations']
 os.environ['STUDIO_DISABLE_SOLID_CACHE']='1';t=time.perf_counter();full,names=g.build_bodies(ops);cold=time.perf_counter()-t
 del os.environ['STUDIO_DISABLE_SOLID_CACHE'];g.build_bodies(ops[:-1]);t=time.perf_counter();fast,fastnames=g.build_bodies(ops);warm=time.perf_counter()-t
 assert g.BUILD_STATS['reused_steps']==len(ops)-1,g.BUILD_STATS
 assert names==fastnames
 for k in full:
  assert abs(g.volume(full[k])-g.volume(fast[k]))<1e-6
  
  old=g.edges(full[k]);new=g.edges(fast[k]);
  if set(old)!=set(new):
   a=next(v[1] for key,v in old.items() if key not in new);nearest=min((v[1] for v in new.values()),key=lambda b:sum(sum((x-y)**2 for x,y in zip(p,q)) for p,q in zip(a['points'],b['points'])));print('DIFF',k,a,nearest);raise AssertionError('Edge IDs differ')
 print('User circle cut: full %.3fs, incremental %.3fs, %.1fx faster'%(cold,warm,cold/warm));print(g.BUILD_STATS)
 g.build_bodies(ops);assert g.BUILD_STATS['rebuilt_steps']==0
 # Earlier feature edits invalidate their suffix; expression changes invalidate dependents.
 recipe=[{'id':'box','type':'extrude','profile':'rectangle','width':20,'height':20,'length':20},{'id':'hole','type':'extrude','profile':'circle','width':4,'origin':[10,10,20],'length':-10,'mode':'cut','target':'box'}]
 g.build_bodies(recipe);edited=copy.deepcopy(recipe);edited[1]['width']=6;g.build_bodies(edited);assert g.BUILD_STATS['reused_steps']==1
 edited[0]['height']=25;g.build_bodies(edited);assert g.BUILD_STATS['reused_steps']==0
 invalid=copy.deepcopy(recipe);invalid[1]['length']=0
 try:g.build_bodies(invalid);raise AssertionError('Invalid op accepted')
 except ValueError:pass
 # Damaged cache falls back safely.
 keys=cache.history_keys(recipe,None);(cache.ROOT/keys[-1]/'0.brep').write_text('broken');g.build_bodies(recipe);assert g.BUILD_STATS['reused_steps']==1
 print('PASS matching topology, volumes, full reuse, changed suffix, invalid operation rejection, corrupted cache fallback')
