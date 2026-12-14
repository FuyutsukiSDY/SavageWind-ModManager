from pathlib import Path
import hashlib
import json
import os
import subprocess

ORIGINAL='a2fc854908550fbace8554b2ef86cbfc851adfb68b3367adf12be7d686a67d16'
DATA=Path(__file__).resolve().parent
def adapt(standard,home,game,old,sources,selected,work,native=False):
    library=Path(os.environ.get('SW_CUSTOM_LIBRARY',str(game/'mods')))
    matches=[]
    if not native:
        for name in selected:
            if Path(name).name!=name:raise ValueError('无效的 BNP 文件名')
            p=library/name
            if p.stat().st_size==241531604:
                with p.open('rb') as f:
                    if hashlib.file_digest(f,'sha256').hexdigest()==ORIGINAL:matches.append(name)
    if not matches:return standard(home,game,old,sources,selected,work,native)
    if len(matches)!=1:raise ValueError('同一份蓝色全服装重复启用')
    others=[n for n in selected if n not in matches]
    for name in others:
        p=library/name
        if p.stat().st_size==240945032:
            with p.open('rb') as f:
                if hashlib.file_digest(f,'sha256').hexdigest()=='46f76a33a915ecdd9452f2abadba29286d83831c28ff0ee820516b9861b03f37':
                    raise ValueError('请在蓝色全服装原版和修复版中只启用一份。')
    out=standard(home,game,old,sources,others,work,False) if others else {}
    stage=work/'blue-stage';stage.mkdir()
    rom='01007EF00011E000/romfs/'
    extract=subprocess.run([home/'gameplay/makebnp.exe','--extract-fixed',library/matches[0],stage],
                           capture_output=True,creationflags=subprocess.CREATE_NO_WINDOW)
    if extract.returncode:
        raise ValueError('蓝色全服装解包失败：'+extract.stderr.decode('utf8','replace')[-950:])
    paths={}
    def base(k):
        key='extracted/romfs/'+k
        if key in out:return out[key]
        if key in sources:return sources[key]
        if key in old['live']:return home/'original'/key if old['original'][key] else None
        return game/key
    required=['Actor/ActorInfo.product.sbyml','System/Resource/ResourceSizeTable.product.srsizetable',
              'Actor/Pack/Npc_TripMaster_03.sbactorpack','Actor/Pack/Npc_TripMaster_08.sbactorpack']
    for k in required:
        p=base(k)
        if not p or not p.is_file():raise ValueError('当前底包缺少 '+k)
        paths[k]=str(p)
    for lang in json.loads((DATA/'messages.json').read_bytes()):
        k=f'Pack/Bootup_{lang}.pack';p=base(k)
        if p and p.is_file():paths[k]=str(p)
    root=stage/rom
    req=stage/'request.json'
    req.write_text(json.dumps(dict(data=str(DATA),out=str(root),base=paths,shop=str(stage/'logs/shop.aamp'))),'utf8')
    proc=subprocess.run([home/'pouch_resources.exe','--fixed',req],capture_output=True,creationflags=subprocess.CREATE_NO_WINDOW)
    if proc.returncode:raise ValueError('蓝色全服装合并失败 '+proc.stderr.decode('utf8','replace')[-1100:])
    out.update({'extracted/romfs/'+p.relative_to(root).as_posix():p for p in root.rglob('*') if p.is_file()})
    return out

