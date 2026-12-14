from pathlib import Path
import hashlib,json,subprocess,os,zipfile
DATA=Path(__file__).resolve().parent
def adapt(previous,home,game,old,sources,selected,work,native=False):
    if native:return previous(home,game,old,sources,selected,work,native)
    lib=Path(os.environ.get('SW_CUSTOM_LIBRARY',str(game/'mods')))
    size,expected=json.loads((DATA/'identity.json').read_bytes())
    found=[]
    for name in selected:
        if Path(name).name!=name:raise ValueError('无效的 BNP 名称')
        file=lib/name
        if file.stat().st_size==size:
            with file.open('rb') as f:
                if hashlib.file_digest(f,'sha256').hexdigest()==expected:found.append(name)
    if not found:return previous(home,game,old,sources,selected,work,native)
    if len(found)>1:raise ValueError('同一份三项联合适配包只需启用一次')
    remain=[n for n in selected if n not in found]
    out=previous(home,game,old,sources,remain,work,False) if remain else {}
    file=lib/found[0]
    with zipfile.ZipFile(file) as z:spec=json.loads(z.read('manifest.json'))
    paths={}
    needed=set(spec['packs'])|{'Pack/TitleBG.pack','Pack/Bootup.pack','Pack/Bootup_CNzh.pack','System/Resource/ResourceSizeTable.product.srsizetable','Actor/ActorInfo.product.sbyml'}
    for rel in needed:
        key='extracted/romfs/'+rel
        p=out.get(key,sources.get(key,(home/'original'/key if old['original'].get(key) else None) if key in old['live'] else game/key))
        if p and p.is_file():paths[rel]=str(p)
        elif rel not in spec['fallback']:raise ValueError('当前底包缺少 '+rel)
    target=work/'wiiu-three';target.mkdir()
    req=work/'wiiu-three.json';req.write_text(json.dumps(dict(base=paths,out=str(target),package=str(file))),'utf8')
    res=subprocess.run([home/'pouch_resources.exe','--three',req],capture_output=True,creationflags=subprocess.CREATE_NO_WINDOW)
    if res.returncode:raise ValueError('三项联合适配失败：'+res.stderr.decode('utf8','replace')[-900:])
    out.update({'extracted/romfs/'+p.relative_to(target).as_posix():p for p in target.rglob('*') if p.is_file()})
    return out
