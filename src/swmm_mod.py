"""Portable SWMM import and Wii U conversion. Only publish a fully prepared package."""
from pathlib import Path
import json,os,re,shutil,subprocess,tempfile,zipfile
EXT=set("zip 7z rar tar gz tgz bz2 tbz2 xz txz zst lzma cab iso bnp txt json pack sarc ssarc bactorpack sbactorpack bfres sbfres blarc sblarc byml sbyml bgdata bgsvdata bxml sbxml baslist bmodellist bphysics bgparamlist bdrop bshop brecipe bitemico sbitemico bntx bfstm bfwav bars bfsar msbt smubin mubin hkrb hkcl hksc hkrg bfevfl sbfevfl bfsha sbfsha bfarc sbfarc bflim bflyt bflan evfl bcamanim beventpack sbeventpack bstftex sstats stats bmscdef bmscinfo sbquestpack bquestpack sbmapopen sbreviewtex bfotf bfttf bffnt mp4 swmmpack".split())
MARK='swmm-package.json'
def runner(home,game,dump,work):
    work.mkdir(parents=True,exist_ok=True);exe=work/'swmm.exe'
    shutil.copyfile(home/'SWMM/swmm.exe',exe)
    config=work/'config';config.mkdir()
    s=(home/'SWMM/settings.yml').read_text('utf8')
    for k,v in {'DATA':work/'data','ROOT':dump,'CONTENT':dump/'romfs','DLC':dump/'aoc1','OUT':work/'overlay','EXE':game/'savagewind.exe'}.items():s=s.replace('@'+k+'@',json.dumps(str(v),ensure_ascii=False))
    (config/'settings.yml').write_text(s,'utf8')
    def run(*args):
        p=subprocess.run([exe,'--portable',*args],cwd=work,input=b'',stdout=subprocess.PIPE,stderr=subprocess.STDOUT,creationflags=subprocess.CREATE_NO_WINDOW)
        msg=p.stdout.decode('utf8','replace')
        if p.returncode:raise ValueError('SWMM 处理失败：'+msg[-1900:])
        return msg
    return run
def add(p,lib,home):
    if p.suffix.lower()[1:] not in EXT:raise ValueError('SWMM 不支持此扩展名')
    dst=lib/(p.name+'.swmm')
    if dst.exists():raise ValueError('已有同名 SWMM 模组，未覆盖。')
    with tempfile.TemporaryDirectory(dir=home,prefix='convert-') as td:
        tmp=Path(td);stage=tmp/'package';stage.mkdir();jobs=[]
        if p.suffix.lower()=='.swmmpack':
            with zipfile.ZipFile(p) as z:
                index=json.loads(z.read('modpack.json'))
                if index.get('format')!=1:raise ValueError('不支持此 SWMM 整合包版本')
                for i,m in enumerate(index['mods']):
                    if not m['enabled']:continue
                    path=m['file']
                    if not re.fullmatch(r'mods/[^/\\:]+\.zip',path,re.I):raise ValueError('无效整合包成员')
                    dest=tmp/(str(i)+'.zip')
                    with z.open(path) as src,dest.open('xb') as f:shutil.copyfileobj(src,f)
                    jobs.append((dest,[o['name'] for o in m.get('options',[])]))
        else:jobs=[(p,None)]
        if not jobs:raise ValueError('包中没有启用的模组')
        parts=[];notes=[]
        for i,(source,options) in enumerate(jobs):
            # Each SWMM instance starts with no profile or cached mods.
            work=tmp/str(i);run=runner(home,home.parent,home.parent/'extracted',work)
            log=run('install',source);out=list((work/'data/mods').glob('*.zip'))
            if len(out)!=1:raise ValueError('SWMM 未生成唯一的可安装模组包')
            if options is not None:
                status=run('status');info=json.loads(status[status.index('{'):]);lst=info['mods']
                if len(lst)!=1 or sorted(lst[0]['options'])!=sorted(options):raise ValueError('整合包自选组件与 SWMM 默认项不同，已停止以免漏装。')
            n=f'{i:03}.zip';shutil.copyfile(out[0],stage/n);parts.append(n);notes.append(log[-4000:])
        (stage/MARK).write_text(json.dumps(dict(files=parts,source=p.name,wiiu=any('converted from wii u' in n.lower() for n in notes),report=notes),ensure_ascii=False),'utf8')
        stage.rename(dst)
def normalized(folder):
    meta=json.loads((folder/MARK).read_bytes());names=meta['files']
    if not names or names!=[f'{i:03}.zip' for i in range(len(names))]:raise ValueError('SWMM 模组清单无效')
    for n in names:
        p=folder/n
        if p.is_symlink() or p.is_junction() or not p.is_file():raise ValueError('缺少 SWMM 模组文件')
        yield p
