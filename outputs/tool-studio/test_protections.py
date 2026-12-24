import unittest,tempfile
from pathlib import Path
from tool_memory import cq,check,remember
from tool_adapt_geometry import analyze

class Protections(unittest.TestCase):
 def test_mount_void_and_support_survive_all_edit_paths_and_scale(self):
  with tempfile.TemporaryDirectory() as tmp:
   class Store:
    def __init__(self):self.data={}
    def asset(self,key):return self.data[key]
    def put(self,shape):
     key=str(len(self.data));p=Path(tmp)/(key+'.step');cq.exporters.export(shape,str(p));self.data[key]=p.read_bytes();return key
   s=Store();base=cq.Solid.makeBox(40,30,5).cut(cq.Solid.makeCylinder(2,5,cq.Vector(8,8,0)))
   holes=analyze(base)['mounts'];self.assertEqual(len(holes),1)
   asset=s.put(base);d={'protections':[{'id':'mount','text':'Screw hole and support','asset':asset,'bounds':holes[0]['bounds']}]}
   bad=base.cut(cq.Solid.makeBox(8,8,5,cq.Vector(5,5,0)))
   good=base.cut(cq.Solid.makeBox(3,3,2,cq.Vector(30,20,3)))
   for kind in ['correct','fillet','accessory_cut','adapt','restore']:
    with self.assertRaisesRegex(ValueError,'protected geometry'):check(s,d,{'kind':kind,'revision':{'assets':{'model.step':s.put(bad)}}})
    check(s,d,{'kind':kind,'revision':{'assets':{'model.step':s.put(good)}}})
   scaled={'kind':'scale','scale':{'factor':2},'revision':{'assets':{'model.step':s.put(base.scale(2))}}}
   check(s,d,scaled);remember(s,d,scaled);self.assertEqual(d['protections'][0]['asset'],scaled['revision']['assets']['model.step'])
   check(s,d,{'kind':'correct','revision':scaled['revision']})

if __name__=='__main__':unittest.main()
