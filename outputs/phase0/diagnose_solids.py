import cadquery as cq
from OCP.BRepCheck import BRepCheck_Analyzer
from OCP.BOPAlgo import BOPAlgo_ArgumentAnalyzer
from OCP.BRepAlgoAPI import BRepAlgoAPI_Cut
import json
from pathlib import Path

rows=[]
for p in [Path('work/fusion-exports/DCB115 Hanger.step'),Path('work/fusion-exports/Milwaukee Packout Cleat.step'),Path('work/real-samples/Dewalt Foldable Hose Hanger Bracket.step')]:
    s=cq.importers.importStep(str(p)).val()
    a=BRepCheck_Analyzer(s.wrapped)
    bad=[]
    for typ, parts in [('solid',s.Solids()),('shell',s.Shells()),('face',s.Faces()),('wire',s.Wires()),('edge',s.Edges())]:
        for i,part in enumerate(parts):
            if not a.IsValid(part.wrapped):
                res=a.Result(part.wrapped)
                bad.append({'type':typ,'index':i,'status':[str(x) for x in res.Status()] if res else [],'center':part.Center().toTuple()})
    r={'file':str(p),'valid':s.isValid(),'bad':bad}
    if s.isValid():
        dest=p.with_suffix('.diagnostic.brep')
        s.exportBrep(str(dest))
        t=cq.Shape.importBrep(str(dest))
        op=BRepAlgoAPI_Cut(s.wrapped,t.wrapped)
        op.SetRunParallel(False)
        op.Build()
        d=cq.Shape.cast(op.Shape())
        r['serial_cut']={'done':op.IsDone(),'valid':d.isValid(),'solids':len(d.Solids()),'volume':d.Volume()}
    rows.append(r)
    print(json.dumps(r),flush=True)
Path('work/solid-diagnostics.json').write_text(json.dumps(rows,indent=2))
