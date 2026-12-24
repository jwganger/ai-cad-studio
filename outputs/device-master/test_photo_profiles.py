import unittest,tempfile
from pathlib import Path
from PIL import Image,ImageDraw
import photo_profiles as p
class Profiles(unittest.TestCase):
 def fixture(self,d,name,width,height):
  image=Image.new('RGB',(width+40,height+40),'white');ImageDraw.Draw(image).rectangle((20,20,width+20,height+20),fill='black');path=Path(d)/name;image.save(path);return p.extract(path)
 def test_known_scale(self):
  with tempfile.TemporaryDirectory() as d:
   result=p.scale(self.fixture(d,'front.png',200,100),80);self.assertEqual(result['mm_per_pixel'],.4);self.assertEqual(result['height_mm'],40);self.assertFalse(result['critical_fit_verified'])
 def test_two_view_constraint_and_independent_residual(self):
  with tempfile.TemporaryDirectory() as d:
   f=self.fixture(d,'front.png',200,100);s=self.fixture(d,'side.png',300,100);r=p.paired(f,s,80,125,40)
   self.assertEqual(r['inferred_length_mm'],120);self.assertEqual(r['comparison_residuals_mm']['length_vs_published_mm'],-5);self.assertFalse(r['critical_fit_verified']);self.assertEqual(len(p.section_constraints(r)),32)
 def test_blank_and_clipped_rejected(self):
  with tempfile.TemporaryDirectory() as d:
   path=Path(d)/'bad.png'
   for color in ['white','black']:
    Image.new('RGB',(100,100),color).save(path)
    with self.assertRaises(ValueError):p.extract(path)
 def test_invalid_scale_rejected(self):
  with tempfile.TemporaryDirectory() as d:
   f=self.fixture(d,'front.png',200,100)
   for value in [0,-1,float('nan'),float('inf')]:
    with self.assertRaises(ValueError):p.scale(f,value)
if __name__=='__main__':unittest.main()
