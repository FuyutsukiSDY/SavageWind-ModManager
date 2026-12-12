"""Savage Wind Co-op bridge. Only consume the manager's committed local game tree."""
import hashlib,json,msvcrt,os,shutil,subprocess,sys,tempfile,urllib.request,zipfile
from pathlib import Path
home=Path(__file__).resolve().parent
game=home.parent
coop=game/'Co-op'
local=coop/'local'
overlay=local/'overlay'
pin=json.loads((home/'coop-files.json').read_bytes())
url='https://github.com/Jaumjvrs/SavageWind-Coop/releases/download/v0.6.2/SavageWind-Coop.zip'
def require(ok,msg):
    if not ok:raise ValueError(msg)
def sha(f):
    with f.open('rb') as s:return hashlib.file_digest(s,'sha256').hexdigest()
def check_game():
    ident=(game/'extracted/swgame.dll.id').read_text().strip()
    require(ident in ('82b4531e3d8307d8','4b84ee9f4e2915de'),'未适配当前游戏构建 '+ident+'。需要 SW 0.7.1-beta.1。')
    require((game/'extracted/swgame.dll').is_file(),'缺少本机游戏 DLL。')
    return ident
def check_folder(d):
    require(not d.is_symlink() and not d.is_junction(),'联机路径不支持目录链接 '+str(d))
def verify(folder):
    check_folder(folder)
    for name,digest in pin['files'].items():
        f=folder/name
        require(f.is_file() and sha(f)==digest,'联机文件缺失、版本不同或已更改：'+name+'。请保留原目录，使用作者的 0.6.2 版。')
def install(source):
    require(not coop.exists(),'已存在 Co-op 目录，不会覆盖。请先检查现有版本。')
    with tempfile.TemporaryDirectory(dir=home) as tmp:
        tmp=Path(tmp)
        if source:
            archive=Path(source)
        else:
            archive=tmp/'coop.zip'
            print('正在下载作者发布的 Co-op 0.6.2…',flush=True)
            with urllib.request.urlopen(url,timeout=35) as r, archive.open('xb') as out:
                while buf:=r.read(262144):
                    out.write(buf)
                    require(out.tell()<=100*1024**2,'联机包过大')
        with archive.open('rb') as stream:
            require(hashlib.file_digest(stream,'sha256').hexdigest()==pin['zip'],'联机包校验失败，请选择原版 0.6.2 的 SavageWind-Coop.zip。')
            stream.seek(0)
            with zipfile.ZipFile(stream) as z:z.extractall(tmp)
        verify(tmp/'Co-op')
        (tmp/'Co-op').rename(coop)
    print('已安装 Co-op 0.6.2，首次启动会生成联机资源。')
def profile():
    require(not (home/'pending.json').exists(),'请先应用模组以恢复未完成的切换。')
    s=json.loads((home/'state.json').read_bytes()) if (home/'state.json').exists() else {}
    live=s.get('live',{})
    for k,d in live.items():
        require(k.startswith('extracted/') and '..' not in k and ':' not in k and '\\' not in k,'无效资源记录')
        f=game/k
        require((sha(f) if f.is_file() else None)==d,'资源已变化，请先重新应用模组：'+k)
    values={k:s.get(k,[]) for k in ['names','difficulty','gameplay_cheats']}
    values.update(options=s.get('options',{}),version='0.6.2',protocol=125,build=check_game(),dll=sha(game/'extracted/swgame.dll'))
    files=dict(live)
    for key in ['Pack/TitleBG.pack','Pack/Bootup.pack','Actor/ActorInfo.product.sbyml','System/Resource/ResourceSizeTable.product.srsizetable']:
        k='extracted/romfs/'+key
        if k not in files:files[k]=sha(game/k)
    values['resources']=hashlib.sha256(json.dumps(files,sort_keys=True).encode()).hexdigest()
    values['fingerprint']=hashlib.sha256(json.dumps(values,sort_keys=True).encode()).hexdigest()
    return values
def valid(path):
    return all((path/n).is_file() and (path/n).stat().st_size for n in ['coop_mods_stamp.txt','coop_overlay_version.txt','coop_astree.dat','Actor/Pack/Dm_CoopLinkE.sbactorpack','Actor/Pack/Dm_CoopSword.sbactorpack','Actor/ActorInfo.product.sbyml']) and (path/'coop_mods_stamp.txt').read_text().strip()=='none'
def prepare(force):
    verify(coop)
    print('正在校验已应用的模组、组件和 DLL…',flush=True)
    data=profile()
    key=data['fingerprint']
    check_folder(local);local.mkdir(exist_ok=True);check_folder(overlay)
    mark=overlay/'manager-profile.sha256'
    if not force and mark.is_file() and mark.read_text()==key and valid(overlay):
        print('已复用联机资源 · '+key[:16]);return
    print('开始生成联机资源…',flush=True)
    with tempfile.TemporaryDirectory(dir=local,prefix='manager-build-') as temp:
        temp=Path(temp);stage=temp/'overlay'
        cmd=[coop/'py/python.exe','-I','-X','utf8','-u',coop/'build_overlay.py','--play','--game',game/'extracted/romfs','--out',stage]
        with subprocess.Popen(cmd,cwd=coop,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,encoding='utf8',errors='replace',creationflags=subprocess.CREATE_NO_WINDOW) as proc, (local/'manager-build.log').open('w',encoding='utf8') as log:
            for line in proc.stdout:
                log.write(line)
                if line.startswith('PROGRESS '):print('生成联机资源 '+line.split()[1]+'%',flush=True)
        require(proc.returncode==0 and valid(stage),'生成失败，保留原联机资源。详见 Co-op/local/manager-build.log')
        (stage/mark.name).write_text(key)
        previous=temp/'previous'
        if overlay.exists():
            if not mark.exists():
                previous=local/('before-manager-'+temp.name)
            overlay.rename(previous)
        try:stage.rename(overlay)
        except Exception:
            if previous.exists():previous.rename(overlay)
            raise
    print('联机资源已就绪 · '+key[:16])
def main():
    action=sys.argv[1]
    lock=(home/'lock').open('a+b');msvcrt.locking(lock.fileno(),msvcrt.LK_NBLCK,1)
    check_game()
    if action=='install':install(sys.argv[2] if len(sys.argv)>2 else '')
    elif action=='verify':verify(coop);print('Co-op 0.6.2 文件校验通过，协议 125。')
    elif action in ('prepare','rebuild'):prepare(action=='rebuild')
    elif action in ('export','compare'):
        data=profile();p=Path(sys.argv[2])
        if action=='export':
            require(p.suffix.lower()=='.json','请选择 JSON 文件。')
            with p.open('x',encoding='utf8') as f:json.dump(data,f,ensure_ascii=False,indent=2)
            print('已导出配置 · '+data['fingerprint'][:16])
        else:
            require(p.stat().st_size<2000000,'配置文件过大')
            other=json.loads(p.read_bytes())
            labels=dict(names='模组与顺序',difficulty='高难度',gameplay_cheats='作弊',options='组件',version='联机版本',protocol='协议',build='游戏构建',dll='DLL',resources='资源')
            diff=[label for k,label in labels.items() if data[k]!=other.get(k)]
            print('不同项 · '+'、'.join(diff) if diff else '已登记配置一致，仍需实际联机验证。')
    else:raise ValueError('未知操作')
if __name__=='__main__':
    try:main()
    except Exception as e:
        print('操作未完成 · '+str(e))
        if sys.argv[1:2]==['install']:print('也可以从作者发布页下载 SavageWind-Coop.zip，再选择「从 ZIP 安装」。')
        sys.exit(1)
