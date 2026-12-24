import sys,tempfile,json
from pathlib import Path
sys.path.insert(0,'outputs/tool-studio')
from tool_fillet import main,apply,cq,edges,face_key,validate_tool
box=cq.Solid.makeBox(20,30,10);edge=next(iter(edges(box.wrapped)))
r=apply(box,[edge],1)
assert r.isValid() and r.Volume()<box.Volume()
try:apply(box,[edge],100)
except ValueError:pass
else:raise AssertionError('Invalid radius accepted')
try:apply(box,['stale'],1)
except ValueError:pass
else:raise AssertionError('Stale edge accepted')
try:apply(box,[edge],1,['face:'+face_key(f) for f in box.Faces()])
except ValueError:pass
else:raise AssertionError('Protected face changed')
with tempfile.TemporaryDirectory() as t:
 report=validate_tool(r,Path(t));assert report['mesh']['passed']
print('PASS: real fillet volume change, invalid radius, stale edge, protected faces, STEP/STL validation')

with tempfile.TemporaryDirectory() as t:
 out=Path(t);cq.exporters.export(box,str(out/'base.step'))
 loaded=cq.importers.importStep(str(out/'base.step')).val();keys=list(edges(loaded.wrapped))
 (out/'recipe.json').write_text(json.dumps({'base_step':str(out/'base.step'),'edges':keys[:2],'radius':.5}))
 main(out/'recipe.json',out)
 assert json.loads((out/'report.json').read_text())['mesh']['passed']
 assert json.loads((out/'view.json').read_text())['faces']
 print('PASS: multiple-edge recipe generates validated preview assets')
