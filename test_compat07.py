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
 def test_catalog_upgrade(self):
    build='0123456789abcdef'
    (e.game/ID).write_text(build)
    e.write(e.home/'dll-catalog.json',{'native':{STOCK:{'id':build}}})
    self.assertTrue(e.reconcile_compat07(e.read(e.state)))
    self.assertEqual(e.read(e.state)['live'],{'other':'keep'})
 def test_unknown_upgrade(self):
    (e.game/ID).write_text('0123456789abcdef')
    e.write(e.home/'dll-catalog.json',{'native':{}})
    self.assertFalse(e.reconcile_compat07(e.read(e.state)))
    self.assertEqual(e.read(e.state),self.old)
    with patch('trio_rebuild.verify_stock',return_value={}):
        self.assertTrue(e.reconcile_compat07(e.read(e.state)))
 def test_budget_layouts(self):
    from autodll import port
    first='48894640b90000f000ba00002801'
    second='48c7060000f00048894640488d83e074b3ff'
    end='4889489048b9000030000000100048894898488b86e8000000'
    for layout in (first,second):
        self.assertEqual(port(bytes.fromhex(layout+end),'budget').hex(),
            layout.replace('0000f000','00008001')+end.replace('0000300000001000','0000600000002000'))
    with self.assertRaises(ValueError):port(bytes.fromhex(first+second+end),'budget')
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

class CompatibleRecipes(unittest.TestCase):
 def test_v2_manifest(self):
    import json,hashlib
    root=Path(__file__).resolve().parent/'src/trio07'
    recipes=json.loads((root/'v2.json').read_bytes())
    self.assertEqual(set(recipes),{'solo','relic','trio'})
    self.assertEqual(recipes['solo']['pairs'],recipes['relic']['pairs'])
    manifest=json.loads((root/'v2-checksums.json').read_bytes())
    used=set()
    for key,profile in recipes.items():
        self.assertEqual(profile['budget'],key!='solo')
        self.assertEqual(len(profile['pairs']),9 if key=='trio' else 6)
        for stem,(original,result,delta) in profile['pairs'].items():
            self.assertRegex(stem,r'^main_[0-9]+$')
            self.assertNotEqual(original,result)
            self.assertEqual(delta,'v2-'+result[:20]+'.delta')
            raw=(root/delta).read_bytes()
            self.assertTrue(raw.startswith(b'BSDIFF40'))
            self.assertEqual(hashlib.sha256(raw).hexdigest(),manifest[delta])
            used.add(delta)
    self.assertEqual(used,set(manifest))
    self.assertEqual(len(used),13)
 def test_v2_matching(self):
    import trio_rebuild as t
    with tempfile.TemporaryDirectory() as d,patch.object(t,'portable_object',lambda b:b):
        cache=Path(d)
        data=b'local-main_258.obj\x00'
        path=cache/'12345678.o'
        recipe={'pairs':{'main_258':[t.sha(data),'after','delta']},'budget':False}
        self.assertEqual(t.match_v2(cache,recipe)[1]['missing'],['main_258'])
        path.write_bytes(data+b'different')
        self.assertEqual(t.match_v2(cache,recipe)[1]['different'],['main_258'])
        path.write_bytes(data)
        result,error=t.match_v2(cache,recipe)
        self.assertIsNone(error)
        self.assertEqual(result['pairs'],{path.name:recipe['pairs']['main_258']})
        (cache/'duplicate.o').write_bytes(data)
        with self.assertRaises(ValueError):t.match_v2(cache,recipe)

class TunedRecipes(unittest.TestCase):
 def test_tuned(self):
    import trio_rebuild as t,json
    root=Path(t.__file__).parent/'trio07'
    targets=json.loads((root/'tuned.json').read_bytes())
    self.assertEqual(set(targets),set('x86_64_v3 znver1 znver2 znver3 znver4 znver5 haswell skylake alderlake'.split()))
    for target,recipes in targets.items():
        self.assertEqual(set(recipes),{'solo','relic','trio'})
        for variant,recipe in recipes.items():
            pairs=recipe['pairs']
            self.assertEqual(len(pairs),9 if variant=='trio' else 6)
            index=[(stem+'.o',stem,row[0]) for stem,row in pairs.items()]
            with patch.object(t,'object_index',return_value=index) as scan:
                aliases,res=t.match_cpu(root,None,variant,{})
                scan.assert_called_once()
                self.assertIn(target,aliases.split('/'))
                self.assertEqual(res['budget'],recipe['budget'])
                for stem,(before,after,name) in pairs.items():
                    self.assertEqual(name,'cpu-'+t.sha((root/name).read_bytes())[:20]+'.delta')
                    self.assertEqual(res['pairs'][stem+'.o'][:2],[before,after])
            with patch.object(t,'object_index',return_value=index[1:]):
                self.assertIsNone(t.match_cpu(root,None,variant,{}))

 def test_conflicting_results(self):
    import trio_rebuild as t,json
    with tempfile.TemporaryDirectory() as d:
        root=Path(d)
        entries={k:{'solo':{'pairs':{'main_1':['hash',k,'x']},'budget':False}} for k in ['a','b']}
        (root/'tuned.json').write_text(json.dumps(entries))
        with patch.object(t,'object_index',return_value=[('file.o','main_1','hash')]):
            with self.assertRaises(ValueError):t.match_cpu(root,None,'solo',{})

if __name__=='__main__':unittest.main()
