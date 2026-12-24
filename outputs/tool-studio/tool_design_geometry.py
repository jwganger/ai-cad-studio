"""Isolated, deterministic holder construction and verification."""
import json,sys
from pathlib import Path
from tool_holder_template import verify,coupon,cq
from tool_geometry import validate_tool,mesh_view
from tool_accessory import placed

def main(recipe,out):
 out.mkdir(parents=True,exist_ok=True)
 h=cq.importers.importStep(recipe['holder_step']).val();b=cq.importers.importStep(recipe['battery_step']).val()
 r,checks=verify(h,b,recipe['spec'],recipe['strategy'],recipe['clearance'],recipe['protected'],recipe.get('locks',[]))
 (out/'checks.json').write_text(json.dumps(checks))
 if not checks['passed']:return
 report=validate_tool(r,out);view=mesh_view(r,report['step_hash']);view['bounds']=report['bounds']
 (out/'view.json').write_text(json.dumps(view));(out/'report.json').write_text(json.dumps(report))
 bv=mesh_view(placed(b,recipe['spec']['battery_position']),'battery')
 (out/'assembly.json').write_text(json.dumps({'faces':view['faces']+bv['faces']}))
 try:
  section=coupon(r,recipe['spec']);folder=out/'fit-test';folder.mkdir();cr=validate_tool(section,folder)
  cv=mesh_view(section,cr['step_hash']);cv['bounds']=cr['bounds']
  (folder/'view.json').write_text(json.dumps(cv));(folder/'report.json').write_text(json.dumps(cr))
 except Exception as error:(out/'coupon-error.txt').write_text(str(error)[:500])

if __name__=='__main__':main(json.loads(Path(sys.argv[1]).read_text(encoding='utf-8-sig')),Path(sys.argv[2]))
