"""Opt-in integration test: pass the absolute SW 0.7 game directory. Writes only to temp."""
import sys,tempfile,json,shutil
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parent/'src'))
import trio_rebuild as t, autodll as a

def check(game):
    home=game/'ModManager'
    blob=(game/a.key).read_bytes()
    original=a.sha(blob)
    ident=(game/(a.key+'.id')).read_text().strip()
    with tempfile.TemporaryDirectory() as d:
        root=Path(d)
        shutil.copytree(home/'trio07',root/'trio07')
        (root/'dll-catalog.json').write_text('{"native":{},"mods":{}}')
        with tempfile.TemporaryDirectory() as scratch:
            try:t.verify_stock(root,game,Path(scratch),blob[:-1],ident)
            except ValueError:pass
            else:raise AssertionError('modified stock accepted')
        def generate(request):
            with tempfile.TemporaryDirectory() as scratch:
                sources={}
                live={a.key:request}
                note=a.integrate(root,game,{'live':{},'original':{}},sources,live,Path(scratch))
                if a.key not in live:raise AssertionError(note)
                output=sources[a.key].read_bytes()
                assert a.sha(output)==live[a.key]!=original
                assert ident.encode()+b'\0' in output
                return live[a.key]
        for request,(variant,_) in t.SOURCES.items():
            result=generate(request)
            with patch.object(t,'link_recipe',side_effect=AssertionError('cache missed')):
                assert generate(request)==result
            if variant=='trio':
                (root/'dll-builds'/original/'trio.dll').write_bytes(b'corrupt')
                assert generate(request)==result
            print(variant,result,flush=True)
        assert a.sha((game/a.key).read_bytes())==original

if __name__=='__main__':check(Path(sys.argv[1]).resolve())

