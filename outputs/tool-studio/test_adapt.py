import sys,copy,json,unittest
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'outputs/tool-studio'))
from tool_adapt_geometry import cq,analyze,check_candidate,bounds
from tool_adapt import validate_plan

def box(x,y,z,origin=(0,0,0)):
 return cq.Solid.makeBox(x,y,z,cq.Vector(*origin))

class AdaptTests(unittest.TestCase):
 @classmethod
 def setUpClass(cls):
  # Open-ended C channel, with a plate captured below the retaining lips.
  cls.h=box(20,30,2).fuse(box(2,30,8,(0,0,2)),box(2,30,8,(18,0,2)),box(4,30,2,(0,0,8)),box(4,30,2,(16,0,8))).clean()
  cls.b=box(14,15,3,(3,5,3))
  cls.analysis=analyze(cls.h)
  cls.plan={'editable_regions':[[7,0,0,13,4,2]],'protected_regions':[[0,0,0,2,30,10]],'material_checks':[{'name':n,'center':p,'minimum_thickness':1} for n,p in [('back',[5,10,1]),('left lip',[2,10,9]),('right lip',[18,10,9])]],'insertion_exit_direction':[0,-1,0],'retention_direction':[0,0,1]}
  f={'kind':'box','size':[2,2,.5],'origin':[9,0,1.5],'rotation':[0,0,0],'rounding':0,'profile':[]}
  cls.c={'operations':[{'kind':'cut','feature':f}],'battery_position':{'rotation':[0,0,0],'translation':[0,0,0]}}
 def check(self,h=None,p=None,c=None,analysis=None):
  return check_candidate(h or self.h,self.b,analysis or self.analysis,p or self.plan,c or self.c,.3)[1]
 def test_valid_local_edit(self):
  r=self.check();self.assertTrue(r['passed'],r['issues'])
 def test_protected_support(self):
  p=copy.deepcopy(self.plan);p['protected_regions'].append([8,0,0,12,3,2]);self.assertIn('Changed protected',str(self.check(p=p)['issues']))
 def test_insertion_collision(self):
  h=self.h.fuse(box(16,2,6,(2,0,2))).clean();self.assertIn('insertion/removal',str(self.check(h=h,analysis=analyze(h))['issues']))
 def test_battery_overlap(self):
  c=copy.deepcopy(self.c);c['battery_position']['translation']=[0,0,-2];self.assertIn('when seated',str(self.check(c=c)['issues']))
 def test_clearance(self):
  c=copy.deepcopy(self.c);c['battery_position']['translation']=[0,0,-.9];self.assertIn('clearance',str(self.check(c=c)['issues']))
 def test_analytic_mount_detection(self):
  h=box(30,30,4).cut(cq.Solid.makeCylinder(2,4,cq.Vector(8,8,0)));a=analyze(h);self.assertEqual(len(a['mounts']),1);self.assertAlmostEqual(a['mounts'][0]['radius'],2,places=3)
 def test_screw_hole_damage(self):
  a=copy.deepcopy(self.analysis);a['mounts']=[{'bounds':[8,0,0,12,3,2]}];self.assertIn('protected mounting',str(self.check(analysis=a)['issues']))
 def test_unknown_face(self):
  p={'question':'','candidates':[{}],'features':[{'part':'holder','face_ids':['bad'],'confidence':'high'}]}
  with self.assertRaisesRegex(ValueError,'unknown CAD faces'):validate_plan(p,{'holder':self.analysis})

if __name__=='__main__':unittest.main(verbosity=2)
