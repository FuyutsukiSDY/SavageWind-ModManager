"""Pack loose game resources as a BCML resource BNP without modifying the source."""
import base64, json, os, stat, sys, tempfile
from pathlib import Path
import py7zr

def pack(src,out,name,author,version,desc):
    src=Path(src).resolve(strict=True)
    out=Path(out).absolute()
    if not name.strip() or not version.strip() or out.suffix.lower()!='.bnp':
        raise ValueError("请填写包名、版本，并选择 .bnp 输出文件。")
    if out.resolve().is_relative_to(src):
        raise ValueError("请将 BNP 保存在源目录之外。")
    main='01007EF00011E000/romfs'
    dlc='01007EF00011F001/romfs'
    roots=[]
    def safe(p):
        if p.is_symlink() or getattr(p.lstat(),'st_file_attributes',0)&1024:
            raise ValueError("请移除链接或联接目录 "+str(p))
    for folder,arc in [(main,main),(dlc,dlc),('romfs',main),('aoc1',dlc),('content','content'),('aoc/0010','aoc/0010')]:
        d=src/folder
        if d.is_dir():
            for p in (d,d.parent):
                if p!=src:safe(p)
            roots.append((d,arc))
    if not roots:
        if src.name.lower()=='romfs': roots=[(src,dlc if src.parent.name.upper()==dlc.split('/')[0] else main)]
        elif src.name.lower()=='content':roots=[(src,'content')]
        elif src.name.lower()=='aoc1':roots=[(src,dlc)]
    if not roots:raise ValueError("未找到 romfs、content、aoc1 或标题 ID 目录。")
    platforms={'switch' if arc.startswith('01') else 'wiiu' for _,arc in roots}
    if len(platforms)!=1:raise ValueError("请将 Switch 与 Wii U 分开打包。")
    files={}
    def fail(e):raise e
    for d,arc in roots:
        for parent,dirs,names in os.walk(d,onerror=fail):
            for f in dirs+names:safe(Path(parent)/f)
            for f in names:
                p=Path(parent)/f
                if p.suffix.lower() in ('.exe','.dll','.bat','.cmd','.ps1','.lnk','.bnp','.zip','.rar','.7z','.py','.vbs','.js') or f.lower() in ('desktop.ini','thumbs.db'):
                    raise ValueError('资源目录包含非游戏文件 '+str(p))
                key=arc+'/'+p.relative_to(d).as_posix()
                if key in files:raise ValueError("资源路径重复 "+key)
                files[key]=p
    if not files:raise ValueError('资源目录为空。')
    info=dict(name=name,author=author,version=version,desc=desc,platform=platforms.pop(),priority=100,depends=[],options=dict(single=[],multi=[]),id=base64.b64encode((name+'=='+version).encode()).decode())
    with tempfile.TemporaryDirectory(dir=out.parent) as tmp:
        dest=Path(tmp)/'new.bnp'
        with py7zr.SevenZipFile(dest,'w',filters=[dict(id=py7zr.FILTER_LZMA2,preset=3)]) as z:
            z.writestr(json.dumps(info,ensure_ascii=False).encode(),'info.json')
            for key,p in sorted(files.items()):z.write(p,key)
        with py7zr.SevenZipFile(dest) as z:
            if set(z.getnames())!=set(files)|{'info.json'} or z.testzip()!=None:raise ValueError('BNP 校验失败')
        os.replace(dest,out)
    return str(len(files))+' 个资源文件 · '+info['platform']

import hashlib
def extract_fixed(source, stage):
    import py7zr
    with Path(source).open('rb') as stream:
        if hashlib.file_digest(stream,'sha256').hexdigest()!='a2fc854908550fbace8554b2ef86cbfc851adfb68b3367adf12be7d686a67d16':
            raise ValueError('原 BNP 校验失败')
        stream.seek(0)
        prefix='01007EF00011E000/romfs/'
        with py7zr.SevenZipFile(stream) as archive:
            targets=[n for n in archive.getnames() if n=='logs/shop.aamp' or n.startswith(tuple(prefix+s+'/' for s in ('Actor','Model','UI')))]
            archive.extract(path=stage,targets=targets)
    if sum(p.is_file() for p in Path(stage).rglob('*'))!=968:
        raise ValueError('装备文件解包不完整')
import hashlib
def extract_blue(source, stage):
    import py7zr
    with Path(source).open('rb') as stream:
        if hashlib.file_digest(stream,'sha256').hexdigest()!='46f76a33a915ecdd9452f2abadba29286d83831c28ff0ee820516b9861b03f37':
            raise ValueError('原 BNP 校验失败')
        stream.seek(0)
        prefix='01007EF00011E000/romfs/'
        with py7zr.SevenZipFile(stream) as archive:
            targets=[n for n in archive.getnames() if n=='logs/shop.aamp' or n.startswith(tuple(prefix+s+'/' for s in ('Actor','Model','UI')))]
            archive.extract(path=stage,targets=targets)
    if sum(p.is_file() for p in Path(stage).rglob('*'))!=965:
        raise ValueError('装备文件解包不完整')
if __name__=='__main__':
    if sys.argv[1]=='--extract-blue':extract_blue(sys.argv[2],sys.argv[3]);sys.exit(0)
    if sys.argv[1]=='--extract-fixed':extract_fixed(sys.argv[2],sys.argv[3]);sys.exit(0)
    sys.stdout.reconfigure(encoding='utf-8')
    try: print(pack(*json.loads(Path(sys.argv[1]).read_text('utf-8-sig'))))
    except Exception as e: print(str(e));sys.exit(1)
