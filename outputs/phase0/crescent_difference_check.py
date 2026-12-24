import cadquery as cq,json,time,sys
from pathlib import Path
sys.path.insert(0,str(Path('outputs/phase0').resolve()))
from normalization_checks import normalize
s=normalize(cq.importers.importStep('work/fusion-exports/DCB115 Hanger.step').val())[0]
r=cq.importers.importStep('work/crescent-sewn/UNAPPROVED.step').val()
rows={}
for name,a,b in [('removed',s,r),('added',r,s)]:
 t=time.perf_counter();d=a.cut(b);rows[name]={'valid':d.isValid(),'solids':len(d.Solids()),'volume_mm3':d.Volume(1e-10),'elapsed':time.perf_counter()-t};print(name,rows[name],flush=True);Path('outputs/phase0/crescent-difference-results.json').write_text(json.dumps(rows,indent=2))
