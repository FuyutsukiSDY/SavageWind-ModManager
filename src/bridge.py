from pathlib import Path
import json, os, subprocess, _winapi

def merge(home,game,old,sources,selected,work,native=False,packages=()):
    from optional_bnp_set import match_profile
    matched=None if native else match_profile(home,game,old,sources,selected)
    if matched is not None:return matched
    tree={}
    for k in set(old['live']) | set(sources):
        parts=k.split('/')
        if parts[:2] not in (['extracted','romfs'],['extracted','aoc1']):continue
        row=tree
        for part in parts[1:-1]:row=row.setdefault(part,{})
        row[parts[-1]]=sources[k] if k in sources else (game/'ModManager/original'/k if old['original'][k] else None)
    def project(src,dst,changes):
        dst.mkdir()
        for name in set(changes)|({p.name for p in src.iterdir()} if src.is_dir() else set()):
            value=changes.get(name,src/name)
            target=dst/name
            if isinstance(value,dict):project(src/name,target,value)
            elif value is None:continue
            elif value.is_dir():_winapi.CreateJunction(str(value),str(target))
            else:os.link(value,target)
    dump=work/'extracted'
    dump.mkdir()
    for n in ('romfs','aoc1'):project(game/'extracted'/n,dump/n,tree.get(n,{}))
    for name in selected:
        if Path(name).name!=name:raise ValueError('无效文件名')
    if not native:
        direct=work/'parameter-output'
        proc=subprocess.run([home/'SWMM/deepmerge.exe',dump,direct,*[(__import__('pathlib').Path(__import__('os').environ.get('SW_CUSTOM_LIBRARY',str(game/'mods'))))/name for name in selected]],capture_output=True,creationflags=subprocess.CREATE_NO_WINDOW)
        if proc.returncode==0:
            return {'extracted/'+p.relative_to(direct).as_posix():p for p in direct.rglob('*') if p.is_file()}
        if proc.returncode!=10:
            raise ValueError('参数合并失败：'+proc.stderr.decode('utf8','replace')[-900:])
    from swmm_mod import runner,normalized
    run=runner(home,game,dump,work)
    # Convert ordinary BNP logs relative to clean stock, then apply their
    # normalized changes to the projected base. Leave direct AAMP above intact.
    if selected and not native:
        from workshop import Session
        clean=work/'normalization'
        clean.mkdir()
        sess=Session(home,old,Path(os.environ.get('SW_CUSTOM_LIBRARY',str(game/'mods'))),clean)
        packages=[p for n in selected for p in sess.files(n)]+list(packages)
        selected=[]
    lib=Path(os.environ.get('SW_CUSTOM_LIBRARY',str(game/'mods')))
    for name in selected:
        if Path(name).name!=name:raise ValueError('无效文件名')
        for p in (normalized(lib/name) if native else [lib/name]):run('install',p)
    for package in packages:run('install',package)
    run('remerge')
    merged=work/'data/profiles/Default/merged'
    output={}
    for tid,target in [('01007EF00011E000','romfs'),('01007EF00011F001','aoc1')]:
        folder=merged/tid/'romfs'
        for p in folder.rglob('*'):
            if p.is_file():output['extracted/'+target+'/'+p.relative_to(folder).as_posix()]=p
    if not output:raise ValueError('SWMM 没有生成游戏资源，请检查 BNP 格式。')
    return output


merge_packaged = merge

if (Path(__file__).parent/'blue_outfit_patch_v3/blue_outfit.py').is_file():
    _standard_merge = merge
    def merge(home,game,old,sources,selected,work,native=False):
        from blue_outfit_patch_v3.blue_outfit import adapt
        return adapt(_standard_merge,home,game,old,sources,selected,work,native)
