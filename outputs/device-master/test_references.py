import unittest,io,tempfile,sys
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parent))
import references as r
from PIL import Image,ImageDraw
class Fake:
 def __init__(self):self.count=0
 def get(self,url):
  self.count+=1
  if url.endswith('.jpg'):
   im=Image.new('RGB',(100,100),'white');draw=ImageDraw.Draw(im);draw.rectangle((0 if 'left' in url else 60,0,40 if 'left' in url else 99,99),fill='black');out=io.BytesIO();im.save(out,'JPEG');return out.getvalue()
  return b'<h1>BAUER Item 73219</h1><img src="https://hftpd.b-cdn.net/73219_left.jpg"><img src="https://hftpd.b-cdn.net/73219_right.jpg"><img src="https://hftpd.b-cdn.net/57007_left.jpg">'
class Tests(unittest.TestCase):
 def setUp(self):self.ident=r.identity('Bauer','2501c-b','73219',True)
 def test_exact_identity(self):self.assertEqual(self.ident['model'],'2501C-B')
 def test_requires_confirmation(self):
  with self.assertRaises(r.IntegrityError):r.identity('Bauer','2501c-b','73219',False)
 def test_rejects_private_or_unapproved_sources(self):
  for u in ['http://127.0.0.1','https://localhost/','https://go.harborfreight.com.evil.test/','https://user:pass@go.harborfreight.com/','https://go.harborfreight.com:8767/']:
   with self.assertRaises(r.IntegrityError):r.safe(u)
 def test_item_boundaries(self):self.assertFalse(r.belongs('https://hftpd.b-cdn.net/173219.jpg','73219'));self.assertTrue(r.belongs('https://hftpd.b-cdn.net/73219_W3.jpg','73219'))
 def test_wrong_variants_excluded(self):
  d=r.collect(self.ident,Fake());self.assertEqual(len(d['images']),2);self.assertTrue(all('73219' in x['url'] for x in d['images']));self.assertFalse(d['geometry_verified']);self.assertFalse(d['complete'])
 def test_invalid_image_rejected(self):
  class Bad(Fake):
   def get(self,url):return b'not an image' if url.endswith('.jpg') else super().get(url)
  d=r.collect(self.ident,Bad());self.assertFalse(d['images']);self.assertTrue(d['errors'])
 def test_duplicate_view_not_counted(self):
  class Dup(Fake):
   def get(self,url):return super().get(url.replace('right','left'))
  d=r.collect(self.ident,Dup());self.assertEqual(len(d['images']),1);self.assertFalse(d['multiple_images'])
 def test_request_cap(self):
  f=r.Fetcher();f.count=r.MAX_REQUESTS
  with self.assertRaises(r.IntegrityError):f.get('https://go.harborfreight.com/')
 def test_cache_and_immutable_provenance(self):
  with tempfile.TemporaryDirectory() as folder:
   s=r.ReleaseStore(Path(folder)/'data');f=Fake();first=r.save(s,self.ident,f);calls=f.count;second=r.save(s,self.ident,f);self.assertTrue(second['cached']);self.assertEqual(f.count,calls);self.assertEqual(first['project'],second['project']);self.assertTrue(s.asset(first['images'][0]['original_asset']));self.assertTrue(s.verify())
   with self.assertRaises(Exception):s.db.execute("UPDATE events SET payload='{}' WHERE kind='device_identity'")
   s.close()
if __name__=='__main__':unittest.main(verbosity=2)
