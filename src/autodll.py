"""Port only identified data-limit changes onto a tested native game library."""
import hashlib,json
from pathlib import Path
key='extracted/swgame.dll'
recipes={
'4c28f812ba147c':'budget','eb805ae6645354':'slots','19fa5dc57d56dd':'both'}
def sha(b):return hashlib.sha256(b).hexdigest()
import re,struct
# Only immediate operands may vary. Restore them and verify the entire image.
fields=(
 ('488d8f6c02000031d2bd','41b8040000004c89460848895610',(100,),(200,)),
 ('48894640b9','ba00002801',(0xf00000,),(0x1800000,)),
 ('4889489048b9','48894898488b86e8000000',(0x300000,0x100000),(0x600000,0x200000)))
def decode(blob):
 data=bytearray(blob);values=[];sites=[]
 for left,right,low,high in fields:
  layouts=[(left,right)]
  if low==(0xf00000,):
   layouts.append(('48c706','48894640488d83e074b3ff'))
  offsets=[]
  for prefix,suffix in layouts:
   pat=re.escape(bytes.fromhex(prefix))+b'.'*(4*len(low))+re.escape(bytes.fromhex(suffix))
   for match in re.finditer(pat,blob,re.S):
    offsets.append(match.start()+len(prefix)//2)
    if len(offsets)>1:raise ValueError('容量字段无法唯一定位')
  if not offsets:raise ValueError('容量字段无法唯一定位')
  pos=offsets[0]
  for lo,hi in zip(low,high):
   val=struct.unpack_from('<I',blob,pos)[0]
   if not lo<=val<=hi or (lo>100 and val%65536):raise ValueError('容量超出支持范围')
   sites.append(pos);values.append(val);struct.pack_into('<I',data,pos,lo);pos+=4
 if not 0<sites[2]-sites[1]<1200:raise ValueError('资源字段布局不符')
 return sha(data),values,sites
def transplant(blob,values):
 baseline,_,sites=decode(blob)
 if baseline!=sha(blob):raise ValueError('目标已含容量改动')
 out=bytearray(blob)
 for pos,val in zip(sites,values):struct.pack_into('<I',out,pos,val)
 if decode(out)!=(baseline,values,sites):raise ValueError('容量迁移校验失败')
 return out
def port(blob,recipe):
 data=bytearray(blob)
 def edit(pattern,start,old,new):
  sig=bytes.fromhex(pattern);at=data.find(sig)
  if at<0 or data.find(sig,at+1)>=0:raise ValueError('补丁特征不唯一或与新版不匹配')
  i=at+start
  assert data[i:i+len(old)]==old
  data[i:i+len(old)]=new
  return at
 if recipe in ('budget','both'):
  standard='48894640b90000f000ba00002801'
  alternate='48c7060000f00048894640488d83e074b3ff'
  if bytes.fromhex(standard) in data and bytes.fromhex(alternate) in data:
   raise ValueError('预算字段不唯一')
  pattern,start=(alternate,3) if bytes.fromhex(alternate) in data else (standard,5)
  p=edit(pattern,start,bytes.fromhex('0000f000'),bytes.fromhex('00008001'))
  q=edit('4889489048b9000030000000100048894898488b86e8000000',6,bytes.fromhex('0000300000001000'),bytes.fromhex('0000600000002000'))
  if not 0<q-p<1200:raise ValueError('预算字段布局改变')
 if recipe in ('slots','both'):
  edit('488d8f6c02000031d2bd6400000041b8040000004c89460848895610',10,b'\x64',b'\xc8')
 return bytes(data)
def integrate(home,game,old,sources,live,scratch):
 catalog=json.loads((home/'dll-catalog.json').read_text('utf8'))
 requested=live.get(key)
 source=sources.get(key);values=None
 for k in list(live):
  if k.lower().startswith(('extracted/swgame.','extracted/exefs/')):
   live.pop(k);sources.pop(k,None)
 if key in old['live'] and not (home/'dll-ports'/(old['live'][key]+'.json')).is_file():raise ValueError('已有程序补丁未登记，请先用原管理器还原。')
 if not requested:return ''
 # A mod can already contain a port from a previous game build. Reuse its
 # verified description, never the previous build's machine code.
 recipes_ok=('slots','budget','both')
 matches={r for record in catalog['native'].values() for r in recipes_ok if record.get(r)==requested}
 if requested in catalog['mods']:matches.add(catalog['mods'][requested])
 if len(matches)>1:raise ValueError('DLL 的补丁记录冲突，未切换。')
 recipe=next(iter(matches),None)
 path=(home/'original'/key) if key in old['live'] else game/key
 blob=path.read_bytes();original=sha(blob)
 native=catalog['native'].get(original)
 from trio_rebuild import SOURCES,rebuild,local_build
 local_output=None
 profile=None
 if requested in SOURCES:
  variant,label=SOURCES[requested]
  profiles=json.loads((home/'trio07/profiles.json').read_bytes())
  profile=profiles.get(original,{}).get(variant)
  if not profile or not native:
   local_output,reason=local_build(home,game,scratch,profiles,variant,blob,original,requested)
   if local_output is None:return '已登记本机构建。'+reason+'。仅应用资源；DLL 未启用。'
  recipe='second-wind-'+variant

 if recipe is None:
  if requested==original:return '模组 DLL 与当前游戏完全一致，无需迁移。'
  try:
   if not source:raise ValueError()
   src=source.read_bytes()
   if sha(src)!=requested:raise ValueError()
   normalized,values,_=decode(src)
   del src
   if normalized not in catalog['native'] and normalized!='9eeab4c75589ee78a2f8410aec570345b750d7537eed647c0bf00a572bdac58d':raise ValueError()
   if normalized==requested:return '模组自带原版 DLL，无需迁移。'
   recipe='capacity-'+requested
  except ValueError:
   return '无法完整识别模组 DLL（'+requested[:12]+'）。已应用资源；DLL 未启用。'
 if local_output is None and not native:
  try:
   build_id=(game/'extracted/swgame.dll.id').read_bytes().strip()
   if not re.fullmatch(rb'[0-9a-fA-F]{16}',build_id) or not re.search(rb'(?<![0-9a-fA-F])'+build_id+rb'\x00',blob):
    raise ValueError('本机 DLL 与构建标识不匹配')
   if key in old['live'] and old['original'].get(key)!=original:
    raise ValueError('原版 DLL 备份校验失败')
   defaults=[100,0xf00000,0x300000,0x100000]
   target=list(values or defaults)
   if recipe in ('slots','both'):target[0]=200
   if recipe in ('budget','both'):target[1:]=[0x1800000,0x600000,0x200000]
   local_output=transplant(blob,target)
   label='模组容量补丁'
  except (OSError,ValueError) as error:
   return '本机容量补丁校验未通过（'+str(error)+'）。仅启用资源。'
 if local_output is None and native['id']!=(game/'extracted/swgame.dll.id').read_text().strip():raise ValueError('原生 DLL 与构建标识不一致，请先恢复原版。')
 output=local_output if local_output is not None else rebuild(home,game,scratch,profile,native['id']) if profile else transplant(blob,values) if values else port(blob,recipe);h=sha(output)
 if local_output is None and not values and h!=(profile['result'] if profile else native[recipe]):raise ValueError('迁移结果与已验证版本不一致，已停止。')
 temp=scratch/'ported.dll';temp.write_bytes(output)
 proof=home/'dll-ports';proof.mkdir(exist_ok=True)
 (proof/(h+'.json')).write_text(json.dumps([original,requested,recipe]),'utf8')
 if key not in old['live'] and old['original'].get(key)!=original:
  # The current stock hash and its build ID were both verified above.
  import shutil,os
  dst=home/'original'/key;dst.parent.mkdir(parents=True,exist_ok=True)
  tmp=dst.with_suffix('.baseline.tmp');shutil.copyfile(path,tmp);os.replace(tmp,dst)
  old['original'][key]=original
 sources[key]=temp;live[key]=h
 if local_output is not None and not recipe.startswith('second-wind-'):return '容量补丁已按本机 DLL 校验并启用。'
 if local_output is not None:return reason+label+' DLL 已按本机构建校验并启用。'
 if profile:return label+' DLL 已按本机构建重新生成并校验，已启用。'
 if values:return '已识别并迁移容量：%d 格，资源 %g / %g / %g MiB。'%(values[0],*(v/1048576 for v in values[1:]))
 return '已在当前游戏 DLL 上自动适配并校验：'+{'slots':'200 格容量','budget':'资源扩容','both':'200 格容量和资源扩容'}[recipe]+'。'

