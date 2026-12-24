import sys,tempfile,json,unittest
from pathlib import Path
ROOT=Path.cwd();sys.path.insert(0,str(ROOT/'outputs/tool-studio'));sys.path.insert(0,str(ROOT/'outputs/phase3'))
from tool_edit import apply,build
from tool_geometry import cq,vol,mesh_view
from tool_visual import atlas
from tool_assist import validate_plan

def feature(kind='box',origin=None,size=None):return dict(id='test',name='test',kind=kind,origin=origin or [0,0,0],size=size or [2,2,2],rotation=[0,0,0],profile=[],rounding=0,color='#303030',source_ids=['ref'],operation='add')
def op(kind,**kw):return dict(kind=kind,feature=feature(),bounds=[0,0,0,2,2,2],translation=[0,0,0],scale=[1,1,1],rotation=[0,0,0],edges=[],radius=0,**kw) if not kw else {**op(kind),**kw}
class Edits(unittest.TestCase):
 def test_add_cut_move_resize_slope_round(self):
  base=cq.Solid.makeBox(10,10,10);cut=op('cut',feature=feature(origin=[2,0,8]));removed=apply(base,[cut]);self.assertAlmostEqual(vol(base)-vol(removed),8)
  self.assertAlmostEqual(vol(apply(removed,[op('add',feature=cut['feature'])])),1000)
  moved=apply(base,[op('transform_region',bounds=[0,0,8,10,10,10],translation=[1,0,0])]);self.assertTrue(moved.isInside(cq.Vector(10.5,5,9)))
  resized=apply(base,[op('transform_region',bounds=[0,0,8,10,10,10],scale=[.8,.8,1])]);self.assertLess(vol(resized),1000)
  slope=feature('profile',size=[2,2,10]);slope['profile']=[[0,0],[2,0],[0,2]];self.assertLess(vol(apply(base,[op('cut',feature=slope)])),1000)
  from edge_topology import edges
  edge=next(iter(edges(base.wrapped)));self.assertLess(vol(apply(base,[op('round',edges=[edge],radius=.5)])),1000)
 def test_scope_and_render(self):
  base=cq.Solid.makeBox(10,10,10)
  with tempfile.TemporaryDirectory() as tmp:
   out=Path(tmp);cq.exporters.export(base,str(out/'base.step'))
   recipe={'base_step':str(out/'base.step'),'operations':[op('cut')],'target_bounds':[0,0,0,3,3,3]}
   build(recipe,out);view=json.loads((out/'view.json').read_text());self.assertGreater(len(atlas(view)),1000)
   recipe['target_bounds']=[7,7,7,9,9,9]
   with self.assertRaisesRegex(ValueError,'confirmed target'):build(recipe,out)
 def test_bad_plan(self):
  p={'question':'','operations':[op('cut')],'source_ids':['invented'],'target_bounds':[0,0,0,1,1,1]}
  with self.assertRaisesRegex(ValueError,'cite'):validate_plan(p,[{'id':'ref'}],[0,0,0,10,10,10])
if __name__=='__main__':unittest.main()
