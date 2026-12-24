import sys,json,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
import battery_contours
from geometry import bounds,vol
class Contours(unittest.TestCase):
 @classmethod
 def setUpClass(cls):
  cls.r=json.loads((Path(__file__).resolve().parents[2]/'work/battery-contour-review/contour-recipe.json').read_text());cls.parts=battery_contours.build(cls.r)
 def test_connected_editable_solid(self):
  shape=self.parts[0];self.assertTrue(shape.isValid());self.assertEqual(len(shape.Solids()),1)
 def test_recorded_width_and_published_envelope(self):
  b=bounds(self.parts[0]);self.assertAlmostEqual(b[3]-b[0],79.2,places=5);self.assertAlmostEqual(b[4]-b[1],124.46,places=5);self.assertAlmostEqual(b[5]-b[2],44.958,places=5)
 def test_contours_are_not_boxes(self):
  self.assertTrue(any(f.geomType()!='PLANE' for f in self.parts[1].Faces()));self.assertGreater(vol(self.parts[3]),0)
 def test_invalid_profile_rejected(self):
  r=json.loads(json.dumps(self.r));r['housing_profile']['sections'][1]['z']=-1
  with self.assertRaises(ValueError):battery_contours.build(r)
if __name__=='__main__':unittest.main()
