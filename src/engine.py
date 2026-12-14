from pathlib import Path
import os, sys, json, hashlib, shutil, tempfile, subprocess, msvcrt, uuid
home=Path(__file__).resolve().parent
game=home.parent
mods=(__import__('pathlib').Path(__import__('os').environ.get('SW_CUSTOM_LIBRARY',str(game/'mods'))))
state=home/'state.json'
base=home/'original'
pending=home/'pending.json'
def read(p): return json.loads(p.read_text('utf-8'))
def write(p,obj):
 t=p.with_suffix('.tmp');t.write_text(json.dumps(obj,ensure_ascii=False),'utf-8');os.replace(t,p)
def digest(p):
 if not p.exists(): return None
 with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def path(root,k):
 p=root/k
 if not k.startswith('extracted/') or any(x in ('','.','..') or ':' in x or '\\' in x for x in k.split('/')):raise ValueError('无效资源路径 '+k)
 for q in (p,*p.parents):
  if q==root:break
  if q.is_symlink() or q.is_junction():raise ValueError('遇到链接 '+str(q))
 if not p.resolve().is_relative_to(root.resolve()):raise ValueError(k)
 return p
def install(src,dst):
 if src is None:
  dst.unlink(missing_ok=True);return
 dst.parent.mkdir(parents=True,exist_ok=True)
 t=dst.parent/('.mod-'+uuid.uuid4().hex)
 try:shutil.copy2(src,t);os.replace(t,dst)
 finally:t.unlink(missing_ok=True)
def publish(old,new,sources):
 # Never use a directory scan or a cache index as the list of files to remove.
 live=new['live'];previous=old['live'];original=new['original']
 keys=sorted(set(previous)|set(live))
 if len(set(k.casefold() for k in keys))!=len(keys):raise ValueError('新旧清单路径大小写不同，请先恢复原版')
 changes=[];prior={};targets={}
 for k in keys:
  dst=path(game,k);now=digest(dst)
  if k not in original:
   if k in previous:raise ValueError('原始记录缺失 '+k)
   original[k]=now
   if now is not None:
    backup=path(base,k);install(dst,backup)
    if digest(backup)!=now:raise IOError('原版备份校验失败 '+k)
  if now!=previous.get(k,original[k]):raise ValueError('游戏文件已被手动修改，已停止：'+k)
  want=live.get(k,original[k]);targets[k]=want
  if now==want:continue
  src=sources[k] if k in sources else (path(base,k) if want else None)
  if (digest(src) if src is not None else None)!=want:raise ValueError('资源校验失败 '+k)
  prior[k]=now;changes.append((k,src))
 undo=home/'undo'
 if undo.is_symlink() or undo.is_junction():raise ValueError('回滚目录不能使用链接')
 if undo.exists():shutil.rmtree(undo)
 for k,_ in changes:
  dst=path(game,k)
  if prior[k] is not None:install(dst,path(undo,k))
  if digest(path(undo,k))!=prior[k]:raise IOError('回滚备份校验失败 '+k)
 new['switch_summary']=dict(checked=len(keys),written=len(changes),restored=sum(k not in live for k,_ in changes),reused=new.pop('_reused',0),full=new.pop('_full',False))
 write(pending,{'before':old,'keys':list(prior),'prior':prior})
 try:
  for k,src in changes:
   if digest(path(game,k))!=prior[k]:raise IOError('切换期间资源发生变化 '+k)
   install(src,path(game,k))
  for k in keys:
   if digest(path(game,k))!=targets[k]:raise IOError('切换后校验失败 '+k)
  write(state,new);pending.unlink()
 except BaseException:recover();raise
 if undo.exists():shutil.rmtree(undo,ignore_errors=True)

def recover():
 if not pending.exists():return
 j=read(pending);old=j['before'];prior=j.get('prior')
 if prior is not None and set(prior)!=set(j['keys']):raise ValueError('切换记录不完整，已保留恢复资料')
 undo=home/'undo'
 if undo.is_symlink() or undo.is_junction():raise ValueError('回滚目录不能使用链接')
 plan=[]
 for k in j['keys']:
  p=path(undo,k);original=old['original']
  expected=prior[k] if prior is not None else old['live'].get(k,original.get(k,digest(p)))
  if digest(p)!=expected:raise IOError('回滚备份缺失或损坏，已保留恢复资料 '+k)
  plan.append((path(game,k),p if expected is not None else None,expected))
 for dst,src,expected in plan:
  install(src,dst)
  if digest(dst)!=expected:raise IOError('恢复校验失败 '+str(dst))
 write(state,old);pending.unlink()


def cpu_hp_site(data,identity):
 import struct
 if identity!=b'6b368760feeef2a0' or data.count(identity)!=1:return None
 # Resolve the guest gauge updater via the recompiler's guest-PC and host-function tables.
 try:
  u16=lambda i:struct.unpack_from('<H',data,i)[0]
  u32=lambda i:struct.unpack_from('<I',data,i)[0]
  u64=lambda i:struct.unpack_from('<Q',data,i)[0]
  q=lambda v:struct.pack('<Q',v)
  nt=u32(60)
  if data[nt:nt+4]!=b'PE\x00\x00' or u16(nt+4)!=0x8664 or u16(nt+24)!=0x20b:return None
  base=u64(nt+48);sec=nt+24+u16(nt+20)
  sections=[(u32(i+12),u32(i+20),u32(i+16),u32(i+36)) for i in range(sec,sec+40*u16(nt+6),40)]
  def off(v):
   return next(f+v-base-r for r,f,n,c in sections if base+r<=v<base+r+n)
  pc=q(0x7000e1bdd4)
  if data.count(pc)!=1:return None
  at=data.index(pc);i=at
  while i>=8 and u64(i-8)>>32==0x70:i-=8
  tbl=q(next(base+r+i-f for r,f,n,c in sections if f<=i<f+n))
  if data.count(tbl)!=1:return None
  host=off(u64(off(u64(data.index(tbl)+8))+at-i))
  if not any(f<=host<f+n and c&0x20000000 for r,f,n,c in sections):return None
  sig=bytes.fromhex('4d8bae983600000fb6481e48898ea00000000fb6401c488986c0000000f68642010000c0')
  window=data[host:host+3072]
  return host+window.index(sig)+7 if window.count(sig)==1 else None
 except (ValueError,struct.error,StopIteration,IndexError,OverflowError):return None

# These Bootup packs declare 60 entries for both FlagSp and ValueSp in
# each of PorchSword, PorchBow and PorchShield. Other packs can be smaller.
RELICS_MODIFIER_PACKS = {
    '4fd4cb9d998acf2e8f17bf213c0e6b7638b2ece006c3bdd202a4f239119019f0',
    '9a54a202d465d5c8e43cd39427f5fad8dc83c346b965aa167c8699634e8e0e16',
    '9f39581dc4d674a26221e1a58dc9f09f170c4285ab9e525323ff9758539ce74c',
    '6187cd39f38276f2fd0f98e9592b2fa1be257d2122299a19d3734779c22d4cd3',
}
POEM_BOOTUP = '70d9ab99ff4ccf6a1a23b430d8ec2e04c4f8203faa00c4912def46a2ff76e590'

def modifier_limit_sites(image):
    """Resolve three cases of the 1.9 pouch serialization switch in the recompiled DLL."""
    import struct
    anchor = struct.pack('<Q', 0x7000d92c94)
    if image.count(anchor) != 1:
        raise ValueError('武器保存函数布局未识别')
    middle = image.index(anchor) - 2
    sites = []
    helpers = set()
    # Each case dispatches to a jump stub, which enters the translated CMP.
    for offset, guest_pc, guest_reg, limit in (
        (-40, 0x7000d92c64, 24, 19), (0, 0x7000d92c94, 27, 13),
        (20, 0x7000d92ca0, 22, 19),
    ):
        case = middle + offset
        dispatch = b'\x48\xb9' + struct.pack('<Q',guest_pc) + bytes.fromhex('4889c24829ca74')
        if not image.startswith(dispatch, case):
            raise ValueError('武器保存分支未识别')
        stub = case + 18 + struct.unpack_from('<b',image,case+17)[0]
        if image[stub:stub+1] == b'\xeb':
            body = stub + 2 + struct.unpack_from('<b',image,stub+1)[0]
        elif image[stub:stub+1] == b'\xe9':
            body = stub + 5 + struct.unpack_from('<i',image,stub+1)[0]
        else:
            raise ValueError('武器保存分支入口不符')
        prefix = bytes.fromhex('488b4c2428488b442428488b90') + struct.pack('<I',guest_reg*8) + b'\x41\xb8'
        if not image.startswith(prefix,body):
            raise ValueError('武器保存计数器不符')
        site = body + len(prefix)
        if not image.startswith(struct.pack('<IB',limit,0xe8),site):
            raise ValueError('武器词条上限与原版不符')
        helpers.add(site + 9 + struct.unpack_from('<i',image,site+5)[0])
        sites.append(site)
    if len(helpers) != 1 or len(set(sites)) != 3:
        raise ValueError('武器词条比较函数不符')
    # Normal play uses optimized host comparisons; the dispatch code above
    # also exists for debugging. Require all six sites before changing any.
    import re
    optimized=[]
    tail=bytes.fromhex('488b86d0000000488b8ee8000000')
    lo=max(0,middle-0x5000)
    for encoded in ('83fa14','4183f80e','4183f914'):
        cmp=bytes.fromhex(encoded)
        pattern=re.compile(re.escape(cmp+b'\x0f\x8d')+b'.{4}'+re.escape(tail),re.S)
        matches=list(pattern.finditer(image,lo,middle))
        if len(matches)!=1:
            raise ValueError('快速路径词条上限未唯一识别')
        optimized.append(matches[0].start()+len(cmp)-1)
    if max(optimized)-min(optimized)>0x600:
        raise ValueError('快速路径词条分支布局不符')
    return [(site,59) for site in sites]+[(site,60) for site in optimized]

def fix_relics_modifiers(sources, live, scratch, modern, old, base_boot=None):
    import struct
    key='extracted/swgame.dll'
    boot = base_boot or live.get('extracted/romfs/Pack/Bootup.pack')
    if boot not in RELICS_MODIFIER_PACKS and boot != POEM_BOOTUP:
        return ''
    source = sources.get(key)
    native_only = source is None
    if native_only:
        if boot != POEM_BOOTUP:
            return ''
        source = path(base if key in old['live'] else game,key)
    image=bytearray(source.read_bytes())
    initial = hashlib.sha256(image).hexdigest()
    if not modern and boot==POEM_BOOTUP and initial in ('47052242cb248710dd0136618bd073345e8ac704de3aff6bbdd0e49ce3b7ae25','adff6ec45759da261c37853dbd499bbb6b5e2c0c63ba929a6ac98b76c9c261a0'):
        return '已启用后页词条保存修复（近战、弓、盾各 60 格）'
    if native_only and key in old['live'] and initial != old['original'].get(key):
        raise ValueError('原版 DLL 备份校验失败')
    try:
        sites=modifier_limit_sites(image)
    except (ValueError,IndexError,struct.error) as error:
        return '后页词条修复未启用（'+str(error)+'）'
    for site,value in sites:
        image[site]=value
    target=scratch/'relics-pouch.dll'
    target.write_bytes(image)
    result=hashlib.sha256(image).hexdigest()
    if modern:
        proofs=home/'dll-ports'
        previous=proofs/(initial+'.json')
        if not native_only and not previous.is_file():
            raise ValueError('缺少适配记录，无法安装词条补丁')
        proofs.mkdir(exist_ok=True)
        record=[initial] if native_only else read(previous)
        write(proofs/(result+'.json'),record+['relics-modifiers-60'])
    sources[key]=target
    live[key]=result
    return '已启用后页词条保存修复（近战、弓、盾各 60 格）'


def reconcile_compat07(old):
 """Recognize a verified stock CPU build after a game upgrade, under the engine lock."""
 dll='extracted/swgame.dll'
 ident=dll+'.id'
 expected='44de09fa728a3ae1ecd01731666ae62a20cad28f03631253668f82c4d8d4265a'
 if pending.exists() or not any(k in old[m] for k in (dll,ident) for m in ('live','original')):return False
 if 'version 0.7.1-beta.1' not in (game/'sw-manifest.txt').read_text('utf-8-sig').splitlines():return False
 tag=path(game,ident)
 if not tag.is_file():return False
 import re
 ident_bytes=tag.read_bytes().strip()
 if not re.fullmatch(rb'[0-9a-f]{16}',ident_bytes):return False
 build_id=ident_bytes.decode()
 current=digest(path(game,dll))
 if not current:return False
 tag_hash=digest(tag)
 if current==old['live'].get(dll,old['original'].get(dll)) and old['live'].get(ident,old['original'].get(ident,tag_hash))==tag_hash:return False
 if (build_id,current)!=('4b84ee9f4e2915de',expected):
  catalog=home/'dll-catalog.json'
  if not catalog.is_file():return False
  native=read(catalog)['native']
  if current in native:
   if native[current]['id']!=build_id:return False
  else:
   from trio_rebuild import verify_stock
   try:
    with tempfile.TemporaryDirectory(dir=home) as scratch:
     verify_stock(home,game,Path(scratch),path(game,dll).read_bytes(),build_id)
   except (OSError,ValueError):return False
  expected=current
 hashes={dll:expected,ident:tag_hash}
 stale=[k for k,h in hashes.items() if old['live'].get(k,old['original'].get(k,h))!=h]
 if not stale or digest(path(game,dll))!=expected:return False
 backup=Path(tempfile.mkdtemp(prefix='backup-'+build_id[:4]+'-',dir=home))
 shutil.copyfile(state,backup/'state.json')
 for k in stale:
  saved=path(base,k)
  if saved.is_file():
   dest=backup/saved.name
   shutil.copyfile(saved,dest)
   if digest(saved)!=digest(dest):raise IOError('CPU 兼容版旧备份校验失败')
 if read(backup/'state.json')!=old or read(state)!=old or pending.exists() or any(digest(path(game,k))!=h for k,h in hashes.items()):
  raise ValueError('修复期间游戏文件或管理器记录发生变化，已停止。')
 for k in stale:
  old['live'].pop(k,None)
  old['original'].pop(k,None)
 write(state,old)
 return True

def apply(names,hp_choice=None,gameplay_choice=None,difficulty_choice=None,request=None):
 with tempfile.TemporaryDirectory(dir=home,prefix='swmm-') as scratch:
  apply_in(names,Path(scratch),hp_choice,gameplay_choice,difficulty_choice,request)
def apply_in(names,scratch,hp_choice=None,gameplay_choice=None,difficulty_choice=None,request=None):
 recover();old=read(state); sources={};live={}
 requested=(request if request is not None else old).get('options',{})
 options={n:v for n,v in requested.items() if n in names}
 if len(set(names))!=len(names):raise ValueError('重复选择了同一模组')
 import conflicts
 seen={}
 swmm=[]
 for n in names:
  if Path(n).name==n and n.endswith(".swmm") and (mods/n/"swmm-package.json").is_file():
   if (mods/n).is_symlink() or (mods/n).is_junction():raise ValueError("模组库中存在链接")
   swmm.append(n);continue
  if n.lower().endswith(".bnp") and (mods/n).is_file():continue
  if n not in [p.name for p in mods.iterdir() if p.is_dir()]:raise ValueError('无效模组 '+n)
  d=mods/n
  if d.is_symlink() or d.is_junction():raise ValueError(str(d))
  for k,p in conflicts.resources(d,path).items():
   folded=k.casefold()
   seen.setdefault(folded,[]).append((n,k,p))
 full=bool(request and request.get('rebuild'))
 if full:os.environ['SW_REBUILD']='1'
 receipts={}
 merged,questions,notes=conflicts.prepare(home,old,seen,scratch,receipts,full)
 for records in seen.values():
  prior,k,p=records[0]
  if k in merged:p=merged[k]
  else:
   for n,other,q in records[1:]:
    kind=conflicts.classify(k,p,other,q,digest)
    if kind not in conflicts.SAFE:raise ValueError(conflicts.collision(kind,k,prior,n)+'。请打开冲突预检详情，选择字段取值或使用合并包。')
  sources[k]=p;live[k]=digest(p) if p else None
 repaired_cpu=reconcile_compat07(old)
 base_boot=live.get("extracted/romfs/Pack/Bootup.pack")
 compatible=base_boot in RELICS_MODIFIER_PACKS or base_boot==POEM_BOOTUP
 selected=[n for n in names if n.lower().endswith(".bnp") and not (mods/n).is_dir()]
 hp=[n for n in selected if (mods/n).stat().st_size==776 and digest(mods/n)=='3f23919f246a9bc17c8f229f299e61ed47d0debbbef8e136069d0a5a28c42b82']
 if hp_choice is False:
  names=[name for name in names if name not in hp]
 hp_setting=old.get('monster_hp',False) if hp_choice is None else hp_choice
 hp_enabled=hp_setting or (bool(hp) and hp_choice is not False)
 selected=[n for n in selected if n not in hp]
 reference=sources.copy()
 if selected or swmm or (request and request.get('export')):
  import workshop
  session=workshop.Session(home,old,mods,scratch)
  unmerged=sources.copy()
  results=workshop.layers(session,sources,live,selected,swmm,options,names)
  if request and request.get('export'):
   workshop.export(session,unmerged,results,Path(request['export']))
   return
 note=''
 if 'version 0.7.' in (game/'sw-manifest.txt').read_text('utf-8-sig')[:256]:
  from autodll import integrate
  note=integrate(home,game,old,sources,live,scratch)
 else:
  from cpu06 import integrate
  note=integrate(home,game,old,sources,live,scratch)

 if hp_enabled:
  if 'version 0.6.' not in (game/'sw-manifest.txt').read_text('utf-8-sig')[:256]:raise ValueError('怪物血量补丁仅支持 SW 0.6。')
  key='extracted/swgame.dll'
  src=sources.get(key, path(base if key in old['live'] else game,key))
  if not src or not src.is_file():raise ValueError('找不到游戏 DLL。')
  data=bytearray(src.read_bytes())
  at={'47052242cb248710dd0136618bd073345e8ac704de3aff6bbdd0e49ce3b7ae25':160284136, '9eeab4c75589ee78a2f8410aec570345b750d7537eed647c0bf00a572bdac58d': 160284136, '4c28f812ba147c379be26da90e29da0ba9aa5a7bb7f30cfd3851c17c79bba929': 160284136, '19fa5dc57d56dd83a9d45085ed903c775708c4ff11c9c7a461a230f9bc1e1e36': 160284136, 'eb805ae6645354088ff333ca9a56614cec7eb7e091ff8d34bf549ca652c54cf1': 160284136, '22a46b7b2c2d003b878a212020340c498a10c441123c1bf54454e37a5a0de309': 116275672, '9e1958aad05d72b47872f2d1ed83f713e6f9402894732aa1b0fd7a017cc177af': 116275672, '99c39b87002d4dbdd7501002b4de414b21ab352e695d765d08fa1105dacb6cc7': 116275832}.get(hashlib.sha256(data).hexdigest())
  if at is None:
   idkey=key+'.id'
   idpath=sources.get(idkey,path(base if idkey in old['live'] else game,idkey))
   identity=idpath.read_bytes().strip() if idpath and idpath.is_file() and idpath.stat().st_size<128 else b''
   at=cpu_hp_site(data,identity)
  if at is None or data[at:at+4]!=bytes.fromhex('0fb6481e'):raise ValueError('未知的 swgame.dll，已停止安装怪物血量补丁。')
  data[at:at+4]=bytes.fromhex('31c9ffc1')
  patched=scratch/'hp.dll'
  patched.write_bytes(data)
  sources[key]=patched
  live[key]=digest(patched)
  note=' · '.join(filter(None,(note,'怪物血量数字常显')))
 modifier_note=fix_relics_modifiers(sources,live,scratch,'version 0.7.' in (game/'sw-manifest.txt').read_text('utf-8-sig')[:256],old,base_boot)
 if modifier_note:note=' · '.join(filter(None,(note,modifier_note)))
 difficulty=old.get('difficulty',[]) if difficulty_choice is None else difficulty_choice
 if not compatible:
  if difficulty_choice:raise ValueError('高难度选项需要先应用含失落遗迹的底包（含终焉）。')
  difficulty=[]
 if difficulty:
  catalog=read(home/'difficulty/catalog.json')
  allowed={row['id']:row['group'] for row in catalog}
  if len(set(difficulty))!=len(difficulty) or any(k not in allowed for k in difficulty):raise ValueError('未知或重复的高难度选项')
  for group in ('地图魔改','剑之试炼'):
   if sum(allowed[k]==group for k in difficulty)>1:raise ValueError(group+'只能选一个')
  difficulty=[row['id'] for row in catalog if row['id'] in difficulty]
  from bridge import merge_packaged
  stage=scratch/'difficulty';stage.mkdir()
  merged=merge_packaged(home,game,old,sources,[],stage,native=True,packages=[home/'difficulty'/(k+'.zip') for k in difficulty])
  # Work against the same pre-overlay dump SWMM used. Never patch
  # hardlinks in the projected input or the installed base mod in place.
  fixed=stage/'corrected'
  plan=stage/'difficulty-files.json'
  write(plan,{k[len('extracted/'):]:str(p) for k,p in merged.items()})
  proc=subprocess.run([home/'difficulty-fix.exe',stage/'extracted',plan,fixed,*difficulty],cwd=stage,capture_output=True,creationflags=subprocess.CREATE_NO_WINDOW,env=dict(os.environ,PYTHONUTF8='1'))
  if proc.returncode:
   raise ValueError('高难资源校验失败，已停止切换：'+proc.stderr.decode('utf8','replace')[-500:])
  for rel in ('System/Resource/ResourceSizeTable.product.srsizetable','Actor/ActorInfo.product.sbyml'):
   replacement=fixed/Path(rel).name
   if replacement.is_file():merged['extracted/romfs/'+rel]=replacement
  if not (fixed/'ResourceSizeTable.product.srsizetable').is_file():raise ValueError('未能生成高难资源表')
  for k,p in merged.items():
   path(game,k);sources[k]=p;live[k]=digest(p)
  note=' · '.join(filter(None,(note,'高难度已启用 '+str(len(difficulty))+' 项')))
 flags=set(old.get('gameplay_cheats',[]))
 if isinstance(gameplay_choice,frozenset):
  flags=set(gameplay_choice)
 elif gameplay_choice is not None:
  flag,enabled=gameplay_choice
  if enabled: flags.add(flag)
  else: flags.discard(flag)
 if flags-{'guardians'}:
  output=scratch/'gameplay';output.mkdir()
  keys=['extracted/romfs/Pack/TitleBG.pack','extracted/romfs/System/Resource/ResourceSizeTable.product.srsizetable']
  inputs=[sources.get(k,path(base if k in old['live'] else game,k)) for k in keys]
  if not all(p and p.is_file() for p in inputs):raise ValueError('动作作弊需要当前模组的玩家资源包和资源表。')
  result=subprocess.run([home/'gameplay/gameplay.exe',*inputs,output,*sorted(flags-{'guardians'})],capture_output=True,creationflags=subprocess.CREATE_NO_WINDOW,env=dict(os.environ,PYTHONUTF8='1'))
  if result.returncode:raise ValueError('动作参数合并失败：'+result.stderr.decode('utf8','replace')[-850:])
  for k in keys:
   p=output/Path(k).name
   sources[k]=p;live[k]=digest(p)
 if 'guardians' in flags:
  folder=home/'gameplay'
  profile=read(folder/'guardians.json')
  output=scratch/'guardians'
  inputs={}
  for rel in [*profile,'System/Resource/ResourceSizeTable.product.srsizetable']:
   k='extracted/romfs/'+rel
   p=sources.get(k,path(base if k in old['live'] else game,k))
   if not p or not p.is_file():raise ValueError('守护者助战缺少 1.9.0 资源 '+rel)
   inputs[rel]=str(p)
  plan=scratch/'guardians.json'
  write(plan,[profile,inputs])
  result=subprocess.run([folder/'guardians.exe',plan,output],capture_output=True,creationflags=subprocess.CREATE_NO_WINDOW,env=dict(os.environ,PYTHONUTF8='1'))
  if result.returncode:raise ValueError('守护者助战合并失败：'+result.stderr.decode('utf8','replace')[-850:])
  for rel in inputs:
   k='extracted/romfs/'+rel
   p=output/rel
   if not p.is_file():raise ValueError('守护者助战输出不完整 '+rel)
   sources[k]=p;live[k]=digest(p)
  note=' · '.join(filter(None,(note,'守护者助战已启用')))
 capacity=0;stack=None
 if 'version 0.7.' in (game/'sw-manifest.txt').read_text('utf-8-sig')[:256]:
  from pouch import stack_profile
  choice=(request or {}).get('capacity',old.get('capacity') or 100)
  stack_error='未找到匹配的扩容规则，请核对 swgame.dll.id、游戏版本和管理器安装文件。'
  if names or choice==200 or old.get('capacity'):
   try:stack=stack_profile(home,game,old)
   except (ValueError,OSError) as error:stack_error='本机扩容校验失败：'+str(error)
  local=bool(stack) or (home/'pouch-local/profiles.json').is_file()
  if not local and (choice==200 or old.get('capacity')):raise ValueError(stack_error)
  if names and not local:note=' · '.join(filter(None,(note,'未启用扩容：'+stack_error)))
  if local or (home/'pouch_resources.exe').is_file():
   from pouch import prepare,BOOT,TABLE,ACTOR
   for key in (BOOT,TABLE,ACTOR):
    reference.setdefault(key,path(base if key in old['live'] else game,key))
   capacity=prepare(home,old,sources,live,scratch,reference,choice,local and (bool(names) or choice==200),bool(selected or swmm or difficulty),stack=stack)
   if capacity:note=' · '.join(filter(None,('材料上限 9999' if stack else '','近战、弓、盾及快捷栏各 %d 格，防具 %d 件，后页词条同步保存'%(capacity,208 if capacity==200 else 400),'高难度已启用' if difficulty else '','守护者助战已启用' if 'guardians' in flags else '')))
 new=dict(names=names,options=options,original=dict(old['original']),live=live,monster_hp=hp_setting,monster_hp_effective=hp_enabled,gameplay_cheats=sorted(flags),difficulty=difficulty,capacity=capacity)
 new['stack9999']=bool(stack and capacity)
 if new['stack9999']:new['arrowPages']=True
 new['verified_merges']={k:val[:2] for k,val in receipts.items() if live.get(k)==val[1]}
 new['_reused']=sum(v[2] for v in receipts.values());new['_full']=full
 publish(old,new,sources)
 if repaired_cpu:note='已备份并修复 CPU 兼容版旧记录。'+note
 (home/"dll-status.txt").write_text(note,"utf8")
def main():
 lock=(home/'lock').open('a+b');lock.seek(0);msvcrt.locking(lock.fileno(),msvcrt.LK_NBLCK,1)
 if b'"savagewind.exe"' in subprocess.check_output(['tasklist','/FI','IMAGENAME eq savagewind.exe','/FO','CSV','/NH']).lower():raise ValueError('请先退出游戏。')
 if len(sys.argv)==3 and sys.argv[1]=='--plan':
  request=json.loads(Path(sys.argv[2]).read_text('utf-8-sig'))
  apply(request['names'],request=request)
 elif sys.argv[1:] in (['--set-monster-hp','on'],['--set-monster-hp','off']):
  recover()
  apply(read(state)['names'],sys.argv[2]=='on')
 elif sys.argv[1:2]==['--difficulty']:
  recover();apply(read(state)['names'],difficulty_choice=sys.argv[2:])
 elif len(sys.argv)==4 and sys.argv[1]=='--gameplay' and sys.argv[2] in ('jump','rush','parry','guardians') and sys.argv[3] in ('on','off'):
  recover();apply(read(state)['names'],gameplay_choice=(sys.argv[2],sys.argv[3]=='on'))
 else:
  apply(sys.argv[1:])
if __name__=='__main__':
 try:main()
 except Exception as e:
  (home/'error.txt').write_text(str(e),'utf-8-sig');sys.stderr.buffer.write(str(e).encode('utf8','replace'));sys.exit(1)

