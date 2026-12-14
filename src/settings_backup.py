"""Configuration snapshots. Never restore resource ledgers, saves or machine-specific DLLs from a backup."""
import os,re,sys,hashlib,json,zipfile,uuid,time,msvcrt,subprocess
from pathlib import Path
import engine as e
h=e.home
g=e.game
vault=h/'ConfigBackups'
journal=h/'config-restore.pending'
files={'savagewind.ini':g/'savagewind.ini'}
files.update({k:h/k for k in ['mod-profiles.json','merge-choices.json','save-binding.json','outfit-preview.json','live-nav.off','compact-view.flag','intro.done','splash.off','progress-map/config.json','progress-map/itinerary.json']})
files.update({n:g/n for n in ('Co-op/play/savagewind.ini','Co-op/play/split-player2/savagewind.ini')})
def cover(k):
 return re.fullmatch(r'covers/[0-9A-F]{64}\.png',k) is not None
def targets(data):
 result=files.copy()
 for p in (h/'covers').glob('*.png'):
  key='covers/'+p.name
  if cover(key):result[key]=p
 for k in data:
  if cover(k):result[k]=h/k
 return result
def sha(b):return hashlib.sha256(b).hexdigest()
def encode(v):return json.dumps(v,sort_keys=True,ensure_ascii=False,separators=(',',':')).encode()
def plan():
 s=e.read(e.state)
 return {k:s.get(k,v) for k,v in dict(names=[],options={},difficulty=[],capacity=0,monster_hp=False,gameplay_cheats=[]).items()}
def safe(p):
 if p.is_symlink() or p.is_junction() or p.resolve()!=p.absolute() or p.exists() and not p.is_file():raise ValueError('不支持链接或无效路径 '+p.name)
def atomic(p,b):
 safe(p)
 if b is None:
  p.unlink(missing_ok=True);return
 p.parent.mkdir(exist_ok=True,parents=True)
 tmp=p.with_name(uuid.uuid4().hex+'.tmp')
 try:
  with tmp.open('xb') as f:f.write(b);f.flush();os.fsync(f.fileno())
  os.replace(tmp,p)
 finally:tmp.unlink(missing_ok=True)
def snapshot():
 result={}
 for k,p in targets({}).items():
  safe(p)
  if p.is_file():
   if p.stat().st_size>8388608:raise ValueError('文件过大 '+k)
   result[k]=p.read_bytes()
 return result
def read(p):
 safe(p)
 if p.parent!=vault or p.suffix!='.zip':raise ValueError('请选择本机配置备份')
 with zipfile.ZipFile(p) as z:
  entries=z.infolist()
  if sum(i.file_size for i in entries)>134217728 or len(set(z.namelist()))!=len(entries) or any((i.filename not in {*files,'manifest.json'} and not cover(i.filename)) or i.file_size>8388608 for i in entries):raise ValueError('配置包包含异常文件')
  meta=json.loads(z.read('manifest.json'))
  check=meta.pop('sha256')
  if check!=sha(encode(meta)) or meta['version']!=1:raise ValueError('清单校验失败')
  data={k:z.read(k) for k in z.namelist() if k!='manifest.json'}
  if {k:sha(b) for k,b in data.items()}!=meta['files']:raise ValueError('配置校验失败')
  for k,b in data.items():
   if k.endswith('.json'):json.loads(b)
  if meta['build']!=build():raise ValueError('备份与本机游戏版本不同')
  return meta['plan'],data
def build():return (g/'sw-manifest.txt').read_text('utf-8-sig').splitlines()[0]
def create(prefix='手动'):
 vault.mkdir(exist_ok=True)
 dest=vault/(time.strftime('%Y%m%d-%H%M%S')+'-'+prefix+'-'+uuid.uuid4().hex[:6]+'.zip')
 safe(dest)
 data=snapshot()
 meta=dict(version=1,build=build(),plan=plan(),files={k:sha(v) for k,v in data.items()})
 meta['sha256']=sha(encode(meta))
 tmp=dest.with_suffix('.part')
 try:
  with zipfile.ZipFile(tmp,'x',zipfile.ZIP_DEFLATED) as z:
   z.writestr('manifest.json',encode(meta))
   for k,v in data.items():z.writestr(k,v)
  os.replace(tmp,dest)
  try:read(dest)
  except Exception:dest.unlink();raise
 finally:tmp.unlink(missing_ok=True)
 return dest
def write_config(data):
 for k,p in targets(data).items():
  b=data.get(k)
  if k=='progress-map/config.json' and b:
   settings=json.loads(b)
   if settings.get('install_dir')!=str(g):
    settings['install_dir']=str(g);b=encode(settings)
  if b!=(p.read_bytes() if p.is_file() else None):atomic(p,b)
def validate(s):
 if not isinstance(s['names'],list) or not isinstance(s['options'],dict) or s['capacity'] not in (0,100,200) or type(s['monster_hp'])!=bool:raise ValueError('无效方案')
 for n in s['names']:
  if Path(n).name!=n or n in ('','.','..') or ':' in n or not (e.mods/n).exists():raise ValueError('缺少模组 '+n)
 if set(s['gameplay_cheats'])-{'jump','parry','rush','guardians'}:raise ValueError('无法识别的玩法选项')
 if set(s['difficulty'])-{v['id'] for v in e.read(h/'difficulty/catalog.json')}:raise ValueError('无法识别的高难度选项')
def apply(s):
 validate(s)
 request=dict(options=s['options'],capacity=s['capacity'] or 100,rebuild=True)
 e.apply(s['names'],s['monster_hp'],frozenset(s['gameplay_cheats']),s['difficulty'],request)
 if plan()!=s:raise ValueError('方案未完整应用')
def rollback():
 if journal.read_bytes().startswith(b'{'):return undo_full(json.loads(journal.read_bytes()))
 e.recover()
 old,data=read(vault/journal.read_text('utf8'))
 write_config(data)
 if plan()!=old:apply(old)
 journal.unlink()
def restore(p,expected):
 s,data=read(p)
 if sha(p.read_bytes())!=expected:raise ValueError('备份已经改变，请重新选择')
 validate(s)
 previous=create('恢复前')
 atomic(journal,previous.name.encode())
 try:
  rebuild=plan()!=s or snapshot().get('merge-choices.json')!=data.get('merge-choices.json')
  write_config(data)
  if rebuild:apply(s)
  journal.unlink()
 except BaseException:
  rollback();raise
 return previous
import shutil
# Original game snapshots use a separate ZIP64 file; configuration archives stay small.
def official():
 rows=(g/'sw-manifest.txt').read_text('utf-8-sig').splitlines()
 if len(rows)<3 or rows[0]!="savagewind-update-manifest 1" or not rows[1].startswith('version '):raise ValueError('游戏版本记录缺失')
 files={}
 for row in rows[2:]:
  tag,digest,size,key=row.split(' ',3)
  if tag!='f' or not re.fullmatch('[0-9a-f]{64}',digest) or not allowed_key(key) or key in files:raise ValueError('游戏清单无效')
  files[key]=digest
 return rows[1],files
def allowed_key(k):
 return bool(k and not any(x in k for x in (':','\\','\0')) and all(n not in ('','.','..') and n.rstrip(' .')==n for n in k.split('/')) and k.split('/')[0].lower() not in ('save','mods','modmanager','save-profiles','co-op','savagewind.ini'))
def stock():
 version,program=official()
 s=e.read(e.state);base=s['original'];live=s['live']
 if not set(live)<=set(base):raise ValueError('缺少原版记录')
 game=g/'extracted'
 if not game.is_dir() or game.resolve()!=game:raise ValueError('请先解包游戏')
 result={k:(g/k,v) for k,v in program.items()}
 result['sw-manifest.txt']=(g/'sw-manifest.txt',None)
 for d,dirs,names in os.walk(game,onerror=lambda err:(_ for _ in ()).throw(err)):
  for sub in dirs:
   p=Path(d)/sub
   if p.is_symlink() or p.is_junction():raise ValueError('解包目录包含链接 '+str(p))
  for name in names:
   p=Path(d)/name;k=p.relative_to(g).as_posix()
   if k not in base:result[k]=(p,None)
 for k,v in base.items():
  if not k.startswith('extracted/') or not allowed_key(k):raise ValueError('原版路径无效')
  if v:result[k]=(e.path(h/'original',k),v)
 if not any(k.startswith('extracted/romfs/') for k in result):raise ValueError('原版资源缺失')
 total=0
 for p,_ in result.values():
  if p.is_symlink() or not p.is_file() or (not p.is_relative_to(game) and p.resolve()!=p):raise ValueError('缺少原始文件 '+str(p))
  total+=p.stat().st_size
 return version,result,total
def space(total):
 free=shutil.disk_usage(h).free
 if free<total+268435456:raise ValueError('剩余空间不足，预计需要 %.2f GiB，可用 %.2f GiB'%(total/2**30,free/2**30))
 return '约 %.2f GiB，当前可用 %.2f GiB'%(total/2**30,free/2**30)
def pump(inp,out=None):
 digest=hashlib.sha256()
 while True:
  block=inp.read(1048576)
  if not block:break
  digest.update(block)
  if out is not None:out.write(block)
 return digest.hexdigest()
def full_create():
 version,index,total=stock();space(total+len(index)*512)
 cfg=create('完整备份')
 dest=cfg.with_suffix('.game');tmp=dest.with_suffix('.part')
 try:
  hashes={}
  with zipfile.ZipFile(tmp,'x',allowZip64=True) as z:
   for k,(p,expected) in sorted(index.items()):
    with p.open('rb') as inp,z.open(k,'w',force_zip64=True) as out:
     digest=pump(inp,out)
    if expected and digest!=expected:raise ValueError('原版校验不一致 '+k)
    hashes[k]=digest
   z.writestr('winter-index.json',encode(dict(version=version,config=sha(cfg.read_bytes()),hashes=hashes)))
  with zipfile.ZipFile(tmp) as z:
   for k,digest in hashes.items():
    with z.open(k) as stream:
     if pump(stream)!=digest:raise ValueError('回读失败 '+k)
  atomic(cfg.with_suffix('.proof'),sha(encode(dict(version=version,config=sha(cfg.read_bytes()),hashes=hashes))).encode())
  os.replace(tmp,dest)
  return dest
 except BaseException:
  cfg.unlink(missing_ok=True);cfg.with_suffix('.proof').unlink(missing_ok=True);raise
 finally:tmp.unlink(missing_ok=True)
def full_index(p,z):
 version,program=official()
 safe(p.with_suffix('.game'));safe(p.with_suffix('.proof'))
 if z.getinfo('winter-index.json').file_size>64*1024**2:raise ValueError('索引过大')
 raw=z.read('winter-index.json')
 if sha(raw)!=p.with_suffix('.proof').read_text('ascii'):raise ValueError('完整备份索引损坏')
 meta=json.loads(raw);table=meta['hashes']
 if meta['version']!=version or meta['config']!=sha(p.read_bytes()):raise ValueError('游戏版本或配套配置不一致')
 if len(z.infolist())!=len(table)+1 or set(z.namelist())!=set(table)|{'winter-index.json'}:raise ValueError('完整备份条目不一致')
 if any(table.get(k)!=v for k,v in program.items()) or table.get('sw-manifest.txt')!=e.digest(g/'sw-manifest.txt'):raise ValueError('程序版本校验不一致')
 for k in table:
  if not allowed_key(k) or not (k in program or k=='sw-manifest.txt' or k.startswith('extracted/')):raise ValueError('备份路径无效')
 return table
def full_preview(p):
 read(p)
 with zipfile.ZipFile(p.with_suffix('.game')) as z:
  table=full_index(p,z)
  return p.with_suffix('.proof').read_text('ascii')+'\n将恢复纯净原版及配套设置，停用当前模组和高难度选项。存档、绑定和模组库不删除。原方案可另选“恢复配置”重新应用。\n共 %d 个文件，%.2f GiB。'%(len(table),sum(i.file_size for i in z.infolist())/2**30)
def undo_full(info):
 folder=h/info['dir']
 if not re.fullmatch('recover-[0-9a-f]{32}',info['dir']) or folder.resolve()!=folder:raise ValueError('回滚路径错误')
 _,program=official()
 safe(folder/'state.json')
 _,data=read(vault/info['previous'])
 for k,exists in reversed(info['rows']):
  if not allowed_key(k) or not (k.startswith('extracted/') or k in program):raise ValueError('回滚路径无效')
  dst=g/k;safe(dst)
  if exists:safe(folder/k);e.install(folder/k,dst)
  else:dst.unlink(missing_ok=True)
 write_config(data)
 atomic(e.state,(folder/'state.json').read_bytes())
 journal.unlink()
 shutil.rmtree(folder,ignore_errors=True)
def full_restore(p,expected):
 _,data=read(p)
 if full_preview(p).splitlines()[0]!=expected:raise ValueError('备份已改变')
 old=e.read(e.state)
 with zipfile.ZipFile(p.with_suffix('.game')) as z:
  table=full_index(p,z);changes=[];need=0
  keys=set(table)|set(old['live'])
  if len({k.casefold() for k in keys})!=len(keys):raise ValueError('重复资源路径')
  for k in sorted(keys):
   if k not in table and (not k.startswith('extracted/') or not allowed_key(k) or old['original'][k]!=None):raise ValueError('缺少原始资源 '+k)
   dst=g/k
   if dst.is_symlink() or dst.is_junction():raise ValueError('不支持链接')
   now=e.digest(dst)
   if now==table.get(k):
    if now:
     with z.open(k) as f:
      if pump(f)!=now:raise ValueError('备份文件已损坏 '+k)
    continue
   safe(dst)
   if k not in table and now!=old['live'][k]:raise ValueError('模组新增文件已被外部修改 '+k)
   if now:need+=dst.stat().st_size
   if k in table:
    need+=z.getinfo(k).file_size
    with z.open(k) as f:
     if pump(f)!=table[k]:raise ValueError('损坏的资源 '+k)
   changes.append((k,now))
  space(need)
  prev=create('恢复前')
  folder=h/('recover-'+uuid.uuid4().hex);folder.mkdir()
  info=dict(dir=folder.name,previous=prev.name,rows=[(k,bool(v)) for k,v in changes])
  try:
   shutil.copyfile(e.state,folder/'state.json')
   for k,v in changes:
    if v:
     q=folder/k;q.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(g/k,q)
     if e.digest(q)!=v:raise ValueError('回滚副本校验失败')
   atomic(journal,encode(info))
   for k,v in changes:
    dst=g/k;safe(dst)
    if e.digest(dst)!=v:raise ValueError('恢复时文件已变化 '+k)
    if k not in table:dst.unlink();continue
    dst.parent.mkdir(exist_ok=True,parents=True)
    tmp=folder/'file.tmp'
    with z.open(k) as inp,tmp.open('wb') as out:
     if pump(inp,out)!=table[k]:raise ValueError('文件损坏 '+k)
    os.replace(tmp,dst)
    if e.digest(dst)!=table[k]:raise ValueError('恢复回读失败 '+k)
   write_config(data)
   e.write(e.state,dict(names=[],options={},live={},original={},capacity=0,gameplay_cheats=[],difficulty=[],monster_hp=False))
   journal.unlink()
  except BaseException:
   if journal.exists():undo_full(info)
   raise
  finally:
   if not journal.exists():shutil.rmtree(folder,ignore_errors=True)
 return prev



def main():
 if b'"savagewind.exe"' in subprocess.check_output(['tasklist','/FI','IMAGENAME eq savagewind.exe','/FO','CSV','/NH']).lower():raise ValueError('请先退出游戏')
 with (h/'lock').open('a+b') as f:
  f.seek(0);msvcrt.locking(f.fileno(),msvcrt.LK_NBLCK,1)
  mode=sys.argv[1]
  if journal.exists():
   if mode!='recover':raise ValueError('请先恢复中断操作')
   rollback();return '已回滚中断的配置恢复'
  if e.pending.exists():raise ValueError('请先完成中断的模组操作')
  if mode=='size':return space(stock()[2])
  if mode=='full':return '已完成原版和配置备份。'+str(full_create())
  if mode=='save':return '已校验并保存\n'+str(create())
  p=vault/sys.argv[2]
  if mode=='fullpreview':return full_preview(p)
  if mode=='fullrestore':return '已恢复原版和配置。恢复前快照 '+str(full_restore(p,sys.argv[3]))
  if mode=='preview':
   s,data=read(p);validate(s)
   return sha(p.read_bytes())+'\n'+(' + '.join(s['names']) or '原版')+'\n配置文件 %d 份　高难度 %d 项　容量 %s'%(len(data),len(s['difficulty']),s['capacity'] or '默认')
  if mode=='restore':return '已恢复。恢复前快照\n'+str(restore(p,sys.argv[3]))
  raise ValueError('未知命令')
if __name__=='__main__':
 try:print(main())
 except Exception as ex:
  print('未完成配置操作。'+str(ex));sys.exit(1)

