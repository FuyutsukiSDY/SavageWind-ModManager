from pathlib import Path,PureWindowsPath
import zipfile,os,sys,shutil,tempfile
def install(p,lib,swmm=False):
    from swmm_mod import add
    home=Path(__file__).resolve().parent
    if swmm or p.suffix.lower() not in ('.bnp','.zip'):return add(p,lib,home)
    with tempfile.TemporaryDirectory(dir=lib.parent,prefix='.sw-import-') as d:
        stage=Path(d)/'content'
        if p.suffix.lower()=='.bnp':
            with p.open('rb') as f:
                if not f.read(6).startswith((b'7z\xbc\xaf\x27\x1c',b'PK\x03\x04')):raise ValueError('不是有效的 BNP 压缩包')
            name=p.name
            shutil.copyfile(p,stage)
        else:
            with zipfile.ZipFile(p) as z:
                entries=[i for i in z.infolist() if not i.is_dir()]
                roots={tuple(x.filename.split('/')[:x.filename.split('/').index('extracted')]) for x in entries if 'extracted' in x.filename.split('/')}
                if not roots:return add(p,lib,home)
                if len(roots)!=1:raise ValueError('ZIP 必须包含一套 extracted 模组')
                root,=roots;name=root[-1] if root else p.stem
                if sum(i.file_size for i in entries)>shutil.disk_usage(lib).free-512*1024**2:raise ValueError('磁盘空间不足')
                for i in entries:
                    parts=i.filename.split('/')
                    if any(not x or x.endswith((' ','.')) or PureWindowsPath(x).is_reserved() or any(c in x for c in '\\:*?"<>|') for x in parts):raise ValueError('无效路径')
                    if tuple(parts[:len(root)])!=root:continue
                    dest=stage.joinpath(*parts[len(root):]);dest.parent.mkdir(parents=True,exist_ok=True)
                    with z.open(i) as src,dest.open('xb') as dst:shutil.copyfileobj(src,dst)
        if (lib/name).exists():raise ValueError('已有同名模组，未覆盖。')
        stage.rename(lib/name)
if __name__=='__main__':
    try:install(Path(sys.argv[1]),Path(os.environ['SW_CUSTOM_LIBRARY']),sys.argv[2:]==['--swmm'])
    except Exception as e:
        Path('import-error.txt').write_text(str(e),encoding='utf8');sys.exit(1)
