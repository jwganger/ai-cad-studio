import copy,json,sys,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
import cadquery as cq
from battery_contours import build
from geometry import bounds

class PhotoBattery(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.recipe=json.loads((Path(__file__).resolve().parents[2]/'work/photo-reconstruction/recipe.json').read_text())
        cls.parts=build(cls.recipe)

    def test_confirmed_dimensions_survive_features(self):
        b=bounds(self.parts[0])
        self.assertAlmostEqual(b[3]-b[0],79.2,places=5)
        self.assertAlmostEqual(b[4]-b[1],121.28,places=5)

    def test_connected_solid_and_open_terminal_channels(self):
        shape=self.parts[0]
        self.assertTrue(shape.isValid());self.assertEqual(len(shape.Solids()),1)
        y=(967-784)*121.28/910+5;z=(690-380)*44.958/355
        for i in range(5):
            x=79.2/2+(i-2)*6.5
            self.assertFalse(shape.isInside(cq.Vector(x,y,z),1e-5))
        self.assertTrue(shape.isInside(cq.Vector(79.2/2+3.25,y,z),1e-5))

    def test_front_cowl_is_above_main_housing(self):
        black=self.parts[1]
        self.assertTrue(black.isInside(cq.Vector(12,100,37),1e-5))
        self.assertFalse(black.isInside(cq.Vector(12,30,37),1e-5))

    def test_invalid_landmark_rejected(self):
        r=copy.deepcopy(self.recipe);r['housing_profile']['body_outline_px'][0][0]=float('nan')
        with self.assertRaises(ValueError):build(r)

    def test_side_shoulder_dips_without_removing_roof(self):
        shape=self.parts[0];y=lambda u:(967-u)*121.28/910;z=lambda v:(690-v)*44.958/355
        self.assertFalse(shape.isInside(cq.Vector(1,y(500),z(486)),1e-5))
        self.assertTrue(shape.isInside(cq.Vector(1,y(220),z(486)),1e-5))
        self.assertTrue(shape.isInside(cq.Vector(9,y(500),z(486)),1e-5))

    def test_rail_step_is_local_recess(self):
        shape=self.parts[0];y=(967-445)*121.28/910;z=(690-380)*44.958/355
        tx=(79.2-50.04)/2
        self.assertFalse(shape.isInside(cq.Vector(tx+1,y,z),1e-5))
        self.assertTrue(shape.isInside(cq.Vector(tx+5,y,z),1e-5))

    def test_bottom_wells_are_blind_and_label_is_recessed(self):
        shape=self.parts[0]
        for x in [8,79.2-8]:
            for y in [9,121.28-9]:
                self.assertFalse(shape.isInside(cq.Vector(x,y,3),1e-5))
                self.assertTrue(shape.isInside(cq.Vector(x,y,6),1e-5))
        self.assertFalse(shape.isInside(cq.Vector(39.6,60,.5),1e-5))
        self.assertTrue(shape.isInside(cq.Vector(39.6,60,2),1e-5))

    def test_front_button_slopes_down_with_nose(self):
        red=self.parts[3];levels=[]
        for y in [108,118]:
            section=red.intersect(cq.Solid.makeBox(.2,.2,20,cq.Vector(22.5,y,25)))
            self.assertGreater(section.Volume(),0)
            levels.append(bounds(section)[5])
        self.assertAlmostEqual(levels[0]-levels[1],5,places=3)

    def test_rear_groove_exits_edge_and_has_adjacent_rib(self):
        shape=self.parts[0];roof=(690-440)*44.958/355
        self.assertFalse(shape.isInside(cq.Vector(32.6,17,roof-1),1e-5))
        self.assertFalse(shape.isInside(cq.Vector(32.6,.1,21),1e-5))
        self.assertTrue(shape.isInside(cq.Vector(24,.1,21),1e-5))
        self.assertTrue(shape.isInside(cq.Vector(40,20,roof+1),1e-5))
        self.assertFalse(shape.isInside(cq.Vector(40,15,roof+1),1e-5))
        self.assertFalse(shape.isInside(cq.Vector(49,18,roof+1),1e-5))

if __name__=='__main__':unittest.main()
