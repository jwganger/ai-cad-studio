import unittest
from manual_geometry import tool_shape, build_bodies, bounds, volume
from OCP.BRepCheck import BRepCheck_Analyzer

class TextTests(unittest.TestCase):
 def op(self,**kw):
  return dict(type='text',text='HO',text_layout=2,font='Arial',font_size=8,frame_width=60,frame_height=20,length=1,**kw)
 def test_height_and_alignment(self):
  b=bounds(tool_shape(self.op()))
  self.assertAlmostEqual(b[4],20,places=5)
  self.assertAlmostEqual(b[4]-b[1],8.15,delta=.3) # round glyph overshoot is font-defined
  centered=bounds(tool_shape(self.op(align='center',vertical_align='middle')))
  self.assertAlmostEqual((centered[1]+centered[4])/2,10,places=5)
 def test_engraving_removes_material(self):
  base=dict(id='plate',type='extrude',width=80,height=40,length=4)
  text=self.op(id='label',reverse=True,mode='cut',target='plate',origin=[5,5,4])
  bodies,_=build_bodies([base,text])
  self.assertLess(volume(bodies['plate']),80*40*4)
  self.assertTrue(BRepCheck_Analyzer(bodies['plate']).IsValid())
  b=bounds(tool_shape(self.op(reverse=True)))
  self.assertAlmostEqual(b[2],-1);self.assertAlmostEqual(b[5],0)
 def test_multiline_styles_and_holes(self):
  op=self.op(bold='true',italic='true',flip_horizontal='true',flip_vertical='true',character_spacing=20)
  op['text']='B8\nO0'
  shape=tool_shape(op)
  self.assertTrue(BRepCheck_Analyzer(shape).IsValid())
  self.assertGreater(volume(shape),0)
 def test_legacy_default_unchanged(self):
  op=dict(type='text',text='Old',font_size=8,length=1)
  legacy=tool_shape(op);explicit=tool_shape(dict(op,text_layout=1))
  self.assertEqual(bounds(legacy),bounds(explicit))
  self.assertAlmostEqual(volume(legacy),volume(explicit))
 def test_invalid_text(self):
  for update in [dict(text=' '),dict(font_size=float('nan')),dict(frame_width=0),dict(font='invalid')]:
   op=self.op();op.update(update)
   with self.assertRaises(ValueError):tool_shape(op)

if __name__=='__main__':unittest.main(verbosity=2)
