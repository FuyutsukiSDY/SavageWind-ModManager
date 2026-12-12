"""Build gate for the 0.7.1 compatibility CPU upgrade. No game files required."""
import sys,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parent/'src'))
import engine as e
DLL='extracted/swgame.dll'
ID=DLL+'.id'
STOCK='44de09fa728a3ae1ecd01731666ae62a20cad28f03631253668f82c4d8d4265a'
class Upgrade(unittest.TestCase):
 def setUp(self):
    tmp=tempfile.TemporaryDirectory()
    self.addCleanup(tmp.cleanup)
    g=Path(tmp.name)
    h=g/'ModManager'
    paths=patch.multiple(e,game=g,home=h,base=h/'original',state=h/'state.json',pending=h/'pending.json')
    paths.start();self.addCleanup(paths.stop)
    (g/'extracted').mkdir()
    (h/'original/extracted').mkdir(parents=True)
    (g/'sw-manifest.txt').write_text('version 0.7.1-beta.1\n')
    (g/ID).write_text('4b84ee9f4e2915de\n')
    (g/DLL).write_bytes(b'sample')
    (e.base/DLL).write_bytes(b'previous')
    original=e.digest
    mock=patch.object(e,'digest',lambda p:STOCK if p==g/DLL and p.read_bytes()==b'sample' else original(p))
    mock.start();self.addCleanup(mock.stop)
    self.old={'original':{DLL:'old',ID:'old-id'},'live':{DLL:'patched','other':'keep'},'names':['mod'],'difficulty':['map01']}
    e.write(e.state,self.old)
 def test_upgrade(self):
    self.assertTrue(e.reconcile_compat07(e.read(e.state)))
    b,=e.home.glob('backup-4b84-*')
    self.assertEqual(e.read(b/'state.json'),self.old)
    self.assertEqual((b/'swgame.dll').read_bytes(),b'previous')
    self.assertEqual((e.game/DLL).read_bytes(),b'sample')
    self.assertEqual(e.read(e.state),dict(self.old,original={},live={'other':'keep'}))
    self.assertFalse(e.reconcile_compat07(e.read(e.state)))
 def test_protection(self):
    for name,content in [(DLL,b'unknown'),(ID,b'different'),('sw-manifest.txt',b'version 0.7.2'),('ModManager/pending.json',b'{}')]:
        p=e.game/name
        prior=p.read_bytes() if p.exists() else None
        p.write_bytes(content)
        self.assertFalse(e.reconcile_compat07(e.read(e.state)))
        self.assertEqual(e.read(e.state),self.old)
        if prior is None:p.unlink()
        else:p.write_bytes(prior)
    self.assertFalse(list(e.home.glob('backup-4b84-*')))
if __name__=='__main__':unittest.main()
