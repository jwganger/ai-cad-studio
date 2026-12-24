import tempfile, unittest
from pathlib import Path
from OCP.BRepPrimAPI import BRepPrimAPI_MakeBox
from OCP.gp import gp_Pnt
from studio_checks import check, references, analyse
from tool_store import ReleaseStore, create, save, read
from studio_operator import command

def box(x,y,z,w,d,h):
    return BRepPrimAPI_MakeBox(gp_Pnt(x,y,z),w,d,h).Shape()

class Checks(unittest.TestCase):
    def test_flat_patch(self):
        r=check(box(0,0,0,10,10,2),box(2,1,2,10,10,2),travel=5,steps=2)
        self.assertAlmostEqual(r['area'],72)
        self.assertTrue(r['bearing'])
        self.assertEqual([s['gap'] for s in r['samples']],[0,2.5,5])
        self.assertIsNone(r['first_hit'])

    def test_obstruction_between_endpoints(self):
        r=check(box(0,0,4,10,10,2),box(0,0,0,10,10,2),travel=8,steps=2)
        self.assertEqual(r['first_hit'],1)
        self.assertAlmostEqual(r['samples'][1]['overlap'],200)
        self.assertTrue(r['intersection'])
        self.assertEqual(r['area'],0)

    def test_side_contact_is_not_bottom_support(self):
        r=check(box(0,0,0,10,10,2),box(10,0,0,10,10,2),'-X',1,1)
        self.assertEqual(r['area'],0)
        self.assertAlmostEqual(r['samples'][1]['overlap'],20)

    def test_history_and_references(self):
        with tempfile.TemporaryDirectory() as tmp:
            store=ReleaseStore(Path(tmp))
            try:
                p=create(store,{'name':'Fixture'})
                p.update(current='A',revisions=[{'id':'A','assets':{}}])
                save(store,p,p['serial'])
                req=dict(project=p['id'],revision='A')
                with self.assertRaises(ValueError):analyse(store,dict(req,revision='invalid'))
                item=dict(name='Body',note='manual',w=12,d=10,h=7,kind='Box',quality='Measured')
                rows=references(store,dict(req,action='add',item=item))
                self.assertEqual(rows,references(store,dict(req,action='add',item=item)))
                self.assertEqual(rows,references(store,dict(req,action='list')))
                with self.assertRaises(ValueError):references(store,dict(req,action='add',item=dict(item,w=-1)))
                self.assertEqual([],references(store,dict(req,action='remove',key=rows[0]['key'])))
                test=dict(req,command='record_fit',result='partial',note='Fixture only',request_id='one')
                command(store,test)
                command(store,test)
                self.assertEqual(len(command(store,dict(req,command='fit_history'))),1)
                self.assertEqual(read(store,p['id'])['current'],'A')
            finally:store.close()

