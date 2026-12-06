"""Port only identified data-limit changes onto a tested native game library."""
import hashlib,json
from pathlib import Path
key='extracted/swgame.dll'
recipes={
'4c28f812ba147c':'budget','eb805ae6645354':'slots','19fa5dc57d56dd':'both'}
def sha(b):return hashlib.sha256(b).hexdigest()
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
  p=edit('48894640b90000f000ba00002801',5,bytes.fromhex('0000f000'),bytes.fromhex('00008001'))
  q=edit('4889489048b9000030000000100048894898488b86e8000000',6,bytes.fromhex('0000300000001000'),bytes.fromhex('0000600000002000'))
  if not 0<q-p<1200:raise ValueError('预算字段布局改变')
 if recipe in ('slots','both'):
  edit('488d8f6c02000031d2bd6400000041b8040000004c89460848895610',10,b'\x64',b'\xc8')
 return bytes(data)
def integrate(home,game,old,sources,live,scratch):
 catalog=json.loads((home/'dll-catalog.json').read_text('utf8'))
 requested=live.get(key)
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
 if recipe is None:
  if requested==original:return '模组 DLL 与当前游戏完全一致，无需迁移。'
  return '无法完整识别模组 DLL（'+requested[:12]+'）。已应用资源；DLL 未启用。需要原始构建或补丁源码才能继续适配。'
 if not native:
  if key in old['live']:raise ValueError('适配基线已变化，请先还原并重新编译游戏。')
  candidate=home/'dll-candidates'/original/recipe
  try: output=port(blob,recipe)
  except ValueError:return '新版 DLL 结构已变化，无法完整迁移。仅启用资源。'
  candidate.mkdir(parents=True,exist_ok=True)
  import os
  tmp=candidate/'swgame.tmp';tmp.write_bytes(output);os.replace(tmp,candidate/'swgame.dll')
  (candidate/'status.json').write_text(json.dumps(dict(native=original,mod=requested,recipe=recipe,result=sha(output),status='unverified')),'utf8')
  return '已为新版本生成待验证的 DLL（ModManager/dll-candidates）。本次只启用资源。'
 if native['id']!=(game/'extracted/swgame.dll.id').read_text().strip():raise ValueError('原生 DLL 与构建标识不一致，请先恢复原版。')
 output=port(blob,recipe);h=sha(output)
 if h!=native[recipe]:raise ValueError('迁移结果与已验证版本不一致，已停止。')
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
 return '已在当前游戏 DLL 上自动适配并校验：'+{'slots':'200 格容量','budget':'资源扩容','both':'200 格容量和资源扩容'}[recipe]+'。'

