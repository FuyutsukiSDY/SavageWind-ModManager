"""Management of ZIP/BNP packages owned by this manager. Native mods stay untouched."""
import json, os, shutil, sys, tempfile, uuid, msvcrt, stat
from pathlib import Path

def guard(p):
    if p.is_symlink() or (p.exists() and p.stat(follow_symlinks=False).st_file_attributes & stat.FILE_ATTRIBUTE_REPARSE_POINT):
        raise ValueError('遇到链接，已停止：'+str(p))
def managed(p):
    return (p.is_file() and p.suffix.lower()=='.bnp') or (p.is_dir() and ((p/'extracted').is_dir() or (p.name.endswith('.swmm') and (p/'swmm-package.json').is_file())))
def library(home):
    root=home.parent; dest=root/'mods'; old=home/'Library'; link=home/'library.txt'
    for p in (home,dest,old,link):guard(p)
    dest.mkdir(exist_ok=True)
    custom=(root/link.read_text('utf-8-sig').strip()).resolve() if link.exists() else dest
    sources=[]
    if old.is_dir():sources.append((old,False))
    if custom not in (dest.resolve(),old.resolve()):
        if not custom.is_dir():raise ValueError('原共享库找不到：'+str(custom))
        if dest.resolve().is_relative_to(custom) or custom.is_relative_to(dest.resolve()):raise ValueError('模组库路径嵌套')
        sources.append((custom,True))
    items=[];names=set()
    for folder,shared in sources:
        for p in folder.iterdir():
            if not managed(p):continue
            guard(p);n=p.name.casefold()
            if n in names or (dest/p.name).exists():raise ValueError('模组库有重名，请分别保留或重命名后重试：'+p.name)
            names.add(n);items.append((p,shared))
    if (home/'pending.json').exists() and items:raise ValueError('有未完成的模组切换，请先用原管理器恢复再迁移。')
    done=[]
    try:
        with tempfile.TemporaryDirectory(dir=home,prefix='library-stage-') as stage:
            for p,shared in items:
                if shared:
                    s=Path(stage)/p.name
                    if p.is_dir():
                        for base,dirs,files in os.walk(p):
                            for k in dirs+files:guard(Path(base)/k)
                        shutil.copytree(p,s)
                    else:shutil.copy2(p,s)
                    s.rename(dest/p.name)
                else:p.rename(dest/p.name)
                done.append((p,shared))
            if custom!=dest.resolve() or not link.exists():
                t=Path(stage)/'new-library.txt';t.write_text('mods','utf8');os.replace(t,link)
    except Exception:
        for p,shared in reversed(done):
            dst=dest/p.name
            if shared:
                # Return our fresh copy to a temporary directory for cleanup.
                with tempfile.TemporaryDirectory(dir=home) as t:dst.rename(Path(t)/p.name)
            else:dst.rename(p)
        raise
    return dest
def remove(home,name):
    dest=home.parent/'mods'
    if not name or Path(name).name!=name or name in ('.','..') or ':' in name:raise ValueError('无效模组名')
    p=dest/name
    for x in (home,dest,p):guard(x)
    if p.resolve().parent!=dest.resolve() or not managed(p):raise ValueError('仅可移除模组库中的 ZIP 模组或 BNP')
    state=json.loads((home/'state.json').read_bytes())
    if (home/'pending.json').exists() or name.casefold() in {n.casefold() for n in state['names']}:raise ValueError('请先停用并应用，再删除。')
    trash=home/'RemovedMods';guard(trash);trash.mkdir(exist_ok=True)
    slot=trash/uuid.uuid4().hex;slot.mkdir();p.rename(slot/p.name)
if __name__=='__main__':
    h=Path(__file__).resolve().parent
    try:
        with (h/'lock').open('a+b') as f:
            f.seek(0);msvcrt.locking(f.fileno(),msvcrt.LK_NBLCK,1)
            if sys.argv[1:]==['prepare']:library(h)
            elif len(sys.argv)==3 and sys.argv[1]=='remove':remove(h,sys.argv[2])
            else:raise ValueError('无效操作')
    except Exception as e:(h/'library-error.txt').write_text(str(e),'utf-8-sig');sys.exit(1)
