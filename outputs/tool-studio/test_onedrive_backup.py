"""Offline, disposable recovery tests. No production files or OneDrive writes."""
from pathlib import Path
from unittest.mock import patch
import unittest,tempfile,json,zipfile
import onedrive_backup as b
from restore_onedrive import restore

class Recovery(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.tmp=Path(temp.name)
        self.src=self.tmp/'working copy'
        self.src.mkdir()
        self.dest=self.tmp/'disconnected backup'
        self.index=self.dest/'Latest.json'
        patcher=patch.multiple(b,inv=self.src,state=self.tmp)
        patcher.start()
        self.addCleanup(patcher.stop)

    def backup(self,label,full=False):
        with patch.object(b,'stamp',label):
            return b.run('Inventory',self.dest,self.tmp,full)

    def test_history_and_exclusions(self):
        (self.src/'.env.local').write_text('local')
        (self.src/'profile.dpapi').write_bytes(b'private')
        (self.src/'piece.step').write_text('first')
        (self.src/'sample.py').write_text('password = "'+'x'*24+'"')
        self.assertEqual(self.backup('first')['redacted'],1)
        self.assertEqual(self.backup('again')['written'],0)
        (self.src/'piece.step').write_text('second')
        self.assertEqual(self.backup('second')['written'],1)
        out=self.tmp/'recovered'
        restore(self.index,out)
        self.assertEqual((out/'piece.step').read_text(),'second')
        self.assertNotIn('x'*24,(out/'sample.py').read_text())
        self.assertEqual(len(list(out.iterdir())),2)
        with self.assertRaises(FileExistsError):restore(self.index,out)
        restore(self.dest/'History/first.json',self.tmp/'earlier')
        self.assertEqual((self.tmp/'earlier/piece.step').read_text(),'first')

    def test_corrupt_bundle_and_unsafe_path(self):
        (self.src/'part.stl').write_bytes(b'part')
        self.backup('first')
        archive=next((self.dest/'Bundles').iterdir())
        archive.write_bytes(b'broken')
        with self.assertRaises(IOError):restore(self.index)
        self.assertEqual(self.backup('repair',True)['written'],1)
        restore(self.index)
        data=json.loads(self.index.read_bytes())
        data['files']['../escape']=data['files'].pop('part.stl')
        self.index.write_text(json.dumps(data))
        with self.assertRaises(ValueError):restore(self.index,self.tmp/'unsafe')

if __name__=='__main__':unittest.main()

