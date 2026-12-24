import sys,unittest,tempfile,copy,json,math
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
import release_store,video_shape
import subprocess
class VideoShapeTests(unittest.TestCase):
 def setUp(self):
  self.anchors=[{'value_mm':80,'confirmed':0}];self.frames=[{'seconds':1}]
  self.answer={'subject':'Synthetic battery','summary':'Synthetic proportions','anchor_index':0,'anchor_parameter':'body_width','anchor_explanation':'visible width','ratios':dict(zip(video_shape.PARAMS,[1,1.4,.7,.6,1,.25])),'body_corner_ratio':.1,'top_offset_x_ratio':0,'top_offset_y_ratio':0,'evidence':[{'parameter':p,'frame_seconds':1,'visible_basis':'synthetic view','uncertainty_fraction':.04 if p=='body_width' else .2} for p in video_shape.PARAMS],'unknowns':['rails'],'question':''}
 def recipe(self):return video_shape.recipe(self.answer,self.anchors,self.frames)
 def test_scale_and_provenance(self):
  r=self.recipe();self.assertEqual(r['dimensions']['body_width'],80);self.assertEqual(r['dimensions']['body_depth'],112);self.assertEqual(self.anchors[0]['confirmed'],0)
 def test_inferred_uncertainty_required(self):
  self.answer['evidence'][1]['uncertainty_fraction']=.01
  with self.assertRaises(ValueError):self.recipe()
 def test_reference_uncertainty_preserved(self):self.assertEqual(self.recipe()['evidence'][0]['uncertainty_fraction'],.04)
 def test_unknown_frame_rejected(self):
  self.answer['evidence'][0]['frame_seconds']=9
  with self.assertRaises(ValueError):self.recipe()
 def test_nan_rejected(self):
  self.answer['ratios']['body_height']=float('nan')
  with self.assertRaises(ValueError):self.recipe()
 def test_duplicate_evidence_rejected(self):
  self.answer['evidence'][1]=self.answer['evidence'][0]
  with self.assertRaises(ValueError):self.recipe()
 def test_missing_evidence_rejected(self):
  self.answer['evidence'].pop()
  with self.assertRaises(ValueError):self.recipe()
 def test_invalid_scale_index(self):
  self.answer['anchor_index']=.5
  with self.assertRaises(ValueError):self.recipe()
 def test_cad_roundtrip_and_clearance(self):
  with tempfile.TemporaryDirectory() as d:
   recipe_path=Path(d)/'recipe.json';recipe_path.write_text(json.dumps(self.recipe()));subprocess.run([sys.executable,str(Path(__file__).with_name('video_geometry.py')),str(recipe_path),d],check=True);report=json.loads((Path(d)/'report.json').read_text());self.assertTrue(report['passed']);self.assertFalse(report['production_ready']);self.assertLess(report['checks']['battery_collision_mm3'],.001);self.assertLess(report['checks']['removal_collision_mm3'],.001)
   import cadquery as cq
   solid=cq.importers.importStep(str(Path(d)/'model.step')).val();self.assertTrue(solid.isValid());self.assertAlmostEqual(solid.BoundingBox().xlen,80,places=5);self.assertAlmostEqual(solid.BoundingBox().ylen,112,places=5)
 def test_dewalt_style_has_open_latch_and_sliding_clearance(self):
  with tempfile.TemporaryDirectory() as d:
   r=self.recipe();r['holder_style']={'source_name':'Synthetic style reference'};p=Path(d)/'recipe.json';p.write_text(json.dumps(r));subprocess.run([sys.executable,str(Path(__file__).with_name('video_geometry.py')),str(p),d],check=True)
   report=json.loads((Path(d)/'report.json').read_text());self.assertEqual(report['design_assumptions']['mounting_pattern_mm'],[65,55]);self.assertFalse(report['production_ready'])
   for value in report['checks'].values():self.assertLess(value,.001)
   import cadquery as cq
   holder=cq.importers.importStep(str(Path(d)/'cradle.step')).val();self.assertEqual(len(holder.Solids()),1)
   cx=40;cy=56;z=80*.7+80*.25+.8
   for x in [cx-32.5,cx+32.5]:
    for y in [cy-27.5,cy+27.5]:self.assertFalse(holder.isInside(cq.Vector(x,y,z+1)))
   self.assertFalse(holder.isInside(cq.Vector(cx,cy+35,z+1)))
if __name__=='__main__':unittest.main(verbosity=2)

