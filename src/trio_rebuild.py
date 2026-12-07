"""Exact-build Second Wind + Linkle + Relics reconstruction from local compiler objects."""
from pathlib import Path
import hashlib,struct,bz2,json,subprocess
SOURCE='99c39b87002d4dbdd7501002b4de414b21ab352e695d765d08fa1105dacb6cc7'
BASE='62d8d42395ff61739af29537e959b8b32b12f5aab496767851c077c8060ff9fb'
RESULT='ec8d960ee74be455a2d38857105275ecdba5a77fed22ffb99951d80fc9460ae7'
def sha(b):return hashlib.sha256(b).hexdigest()
def number(buf,i):
    v=struct.unpack_from('<Q',buf,i)[0];return -(v&0x7fffffffffffffff) if v>>63 else v
def apply_delta(base,delta):
    assert delta[:8]==b'BSDIFF40'
    c,d,n=(number(delta,j) for j in (8,16,24));assert 0<n<16*1024*1024 and c>=0 and d>=0
    ctrl=bz2.decompress(delta[32:32+c]);diff=bz2.decompress(delta[32+c:32+c+d]);extra=bz2.decompress(delta[32+c+d:])
    out=bytearray();a=i=j=0
    for pos in range(0,len(ctrl),24):
        x,y,z=(number(ctrl,pos+k) for k in (0,8,16));assert 0<=x<=n-len(out) and 0<=y<=n-len(out)-x
        for t in range(x):
            old=base[a+t] if 0<=a+t<len(base) else 0
            out.append((old+diff[i+t])&255)
        out.extend(extra[j:j+y]);i+=x;j+=y;a+=x+z
    assert len(out)==n and i==len(diff) and j==len(extra)
    return bytes(out)
SOURCES = {
    SOURCE: ('trio', '三合一'),
    '22a46b7b2c2d003b878a212020340c498a10c441123c1bf54454e37a5a0de309': ('solo', '第二荒野'),
    '9e1958aad05d72b47872f2d1ed83f713e6f9402894732aa1b0fd7a017cc177af': ('relic', '第二荒野＋遗迹'),
}

def link_recipe(home,game,scratch,profile,build_id,timestamp,local=False):
    from autodll import port
    rec = home / 'trio07'
    pairs = profile['pairs']
    cache = game / 'cache/gamecode'
    objs=sorted(cache.glob('*.o'));cc=game/'zig/zig.exe';rt=game/'zig/rt'
    if not objs or (not local and len(objs)!=1094) or not cc.is_file():raise ValueError('第二荒野系列重编需要此构建的完整编译缓存和 Zig。请先用原版启动器完成游戏编译。')
    ordered=[];done=set()
    for obj in objs:
        if obj.name in pairs:
            raw=obj.read_bytes();before,after,delta=pairs[obj.name]
            if sha(raw)!=before:raise ValueError('模组编译缓存与已验证版本不一致：'+obj.name)
            code=apply_delta(raw,(rec/delta).read_bytes())
            if sha(code)!=after:raise ValueError('模组补丁校验失败')
            done.add(obj.name);obj=scratch/obj.name;obj.write_bytes(code)
        ordered.append('"'+obj.as_posix()+'"')
    if done!=set(pairs):raise ValueError('缺少第二荒野系列重编所需的目标文件。')
    def run(*args):
        proc=subprocess.run([cc,*args],cwd=scratch,capture_output=True,creationflags=subprocess.CREATE_NO_WINDOW)
        if proc.returncode:raise ValueError('第二荒野系列重编失败：'+proc.stderr.decode('utf8','replace')[-600:])
    inc=game/'gamelib-src';entry=scratch/'entry.o';rsp=scratch/'trio.rsp';out=scratch/profile['filename']
    rsp.write_text('\n'.join(ordered),'utf8')
    run('cc','-O1','-DGAMELIB_ID="'+build_id+'"','-I'+str(inc),'-c',inc/'gamelib_entry.c','-o',entry)
    run('lld-link','@'+str(rt/'link.rsp'),'-TIMESTAMP:'+str(timestamp),'-LIBPATH:'+str(rt),'-OUT:'+str(out),entry,'@'+str(rsp),game/'savagewind.dll.a')
    b=out.read_bytes()
    if profile['budget']:
        b=port(b,'budget')
    if profile.get('result') and sha(b)!=profile['result']:raise ValueError('第二荒野系列重编的 DLL 与已实测版本不同，已停止安装。')
    return b

def rebuild(home,game,scratch,profile,build_id):
    return link_recipe(home,game,scratch,profile,build_id,1796594883)

def pe_timestamp(blob):
    if len(blob)<64 or blob[:2]!=b'MZ':raise ValueError('原生 DLL 格式不符')
    pe=struct.unpack_from('<I',blob,60)[0]
    if pe+24>len(blob) or blob[pe:pe+6]!=b'PE\0\0\x64\x86':
        raise ValueError('当前文件不是 x64 游戏 DLL')
    return struct.unpack_from('<I',blob,pe+8)[0]

def local_build(home,game,scratch,profiles,variant,blob,original,requested):
    import os,re,tempfile
    folder=home/'dll-builds'/original
    folder.mkdir(parents=True,exist_ok=True)
    record={'native':original,'mod':requested,'variant':variant}
    def register(status,detail):
        record.update(status=status,detail=detail)
        with tempfile.NamedTemporaryFile(dir=folder,delete=False,mode='w',encoding='utf8') as f:
            json.dump(record,f,ensure_ascii=False,indent=2)
        os.replace(f.name,folder/(variant+'.json'))
    register('checking','正在检查本机编译输入')
    try:
        build_id=(game/'extracted/swgame.dll.id').read_text().strip()
        if not re.fullmatch('[0-9a-fA-F]{16}',build_id):raise ValueError('本机构建标识格式不符')
        record['id']=build_id
        timestamp=pe_timestamp(blob)
        cache=game/'cache/gamecode'
        matched={}
        fingerprints={}
        for base,variants in profiles.items():
            profile=variants.get(variant)
            if not profile:continue
            for name,(before,after,delta) in profile['pairs'].items():
                if name not in fingerprints:
                    obj=cache/name
                    fingerprints[name]=sha(obj.read_bytes()) if obj.is_file() else None
                if fingerprints[name]!=before:break
            else:
                identity=(tuple(sorted((k,v[0],v[1]) for k,v in profile['pairs'].items())),profile['budget'])
                matched[identity]=base,profile
        if not matched:raise ValueError('本机缓存缺少补丁所需对象，或这些对象与现有方案不匹配')
        if len(matched)!=1:raise ValueError('匹配到多套不同的补丁，无法唯一选择')
        base,profile=next(iter(matched.values()))
        record['recipe_base']=base
        # The game links objects in generator completion order. Independent clean
        # builds can differ even when the complete mod build is reproducible.
        catalog=json.loads((home/'dll-catalog.json').read_bytes())['native']
        for known,variants in profiles.items():
            reference=variants.get(variant)
            if not reference or catalog.get(known,{}).get('id')!=build_id:continue
            if reference['pairs']!=profile['pairs'] or reference['budget']!=profile['budget']:continue
            if build_id.encode('ascii')+b'\0' not in blob:raise ValueError('DLL 内部标识与本机构建记录不符')
            output=rebuild(home,game,scratch,reference,build_id)
            record.update(recipe_base=known,result=sha(output))
            register('built','本机缓存重新链接的模组 DLL 与已验证成品完全一致')
            return output,''
        stock={'pairs':{},'budget':False,'filename':'swgame.dll'}
        if sha(link_recipe(home,game,scratch,stock,build_id,timestamp,True))!=original:
            raise ValueError('本机缓存重建出的原版 DLL 与当前原版不一致')
        # Keep the original export name and timestamp for the local build.
        output=link_recipe(home,game,scratch,dict(stock,pairs=profile['pairs'],budget=profile['budget']),build_id,timestamp,True)
        record['result']=sha(output)
        register('built','原版重建一致，模组目标文件已逐项校验')
        return output,''
    except (OSError,ValueError) as exc:
        register('unmatched',str(exc))
        return None,str(exc)
