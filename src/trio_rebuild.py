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

def portable_object(raw):
    """Canonicalize only the CodeView S_OBJNAME path and its COFF bookkeeping."""
    from struct import unpack_from, pack_into, pack
    if len(raw)<20 or raw[:2]!=b'\x64\x86':raise ValueError('未知 COFF 对象')
    sections=unpack_from('<H',raw,2)[0]
    sym,count=unpack_from('<II',raw,8)
    if unpack_from('<H',raw,16)[0] or 20+sections*40>len(raw) or sym+count*18>len(raw):
        raise ValueError('COFF 表无效')
    headers=range(20,20+sections*40,40)
    debug=[i for i in headers if raw[i:i+8]==b'.debug$S']
    if len(debug)!=1:raise ValueError('调试节不唯一')
    h=debug[0]
    size,start=unpack_from('<II',raw,h+16)
    end=start+size
    if start<20+sections*40 or end>sym or size<24:raise ValueError('调试节布局不符')
    part=raw[start:end]
    signature,kind,length,record,tag,zero=unpack_from('<IIIHHI',part)
    next_record=14+record
    if (signature,kind,tag,zero)!=(4,0xf1,0x1101,0) or length+12!=size or not 21<=next_record<size:
        raise ValueError('未知 CodeView 记录')
    name,sep,padding=part[20:next_record].partition(b'\0')
    if not sep or not name.endswith(b'.obj') or any(padding):
        raise ValueError('对象路径格式不符')
    # Retain the compiler record (including version), machine code, all other
    # sections, symbol names and relocation data in the verified fingerprint.
    rec=pack('<HHI',10,0x1101,0)+b'x.o\0'
    payload=rec+part[next_record:]
    replacement=pack('<III',signature,kind,len(payload))+payload
    diff=len(replacement)-size
    data=bytearray(raw)
    aux=None
    i=0
    while i<count:
        pos=sym+i*18
        num=raw[pos+17]
        if i+num>=count:raise ValueError('COFF 辅助符号越界')
        if raw[pos:pos+8]==b'.debug$S' and unpack_from('<h',raw,pos+12)[0]==(h-20)//40+1 and raw[pos+16:pos+18]==b'\x03\x01':
            if aux is not None:raise ValueError('调试节符号不唯一')
            aux=pos+18
        i+=num+1
    if aux is None or unpack_from('<I',raw,aux)[0]!=size:raise ValueError('调试节符号无效')
    pack_into('<I',data,aux,len(replacement))
    pack_into('<I',data,aux+8,0)
    pack_into('<I',data,h+16,len(replacement))
    pack_into('<I',data,8,sym+diff)
    for sec in headers:
        for field in (20,24,28):
            ptr=unpack_from('<I',raw,sec+field)[0]
            if ptr>=end:pack_into('<I',data,sec+field,ptr+diff)
            elif start<=ptr<end and (sec,field)!=(h,20):
                raise ValueError('其他 COFF 表指向调试记录')
    data[start:end]=replacement
    return bytes(data)


def _native_order(cache,blob):
    # Recover function addresses from the game's paired guest/host tables.
    items=[];tables={};data=[]
    for obj in sorted(cache.glob('*.o')):
        raw=obj.read_bytes()
        sections=struct.unpack_from('<H',raw,2)[0]
        size=align=0
        for i in range(20,20+40*sections,40):
            if raw[i:i+8]!=b'.rdata\0\0':continue
            size,p,r,_,count=struct.unpack_from('<IIIIH',raw,i+16)
            align=1<<(((raw[i+38]>>4)&15)-1)
            if not struct.unpack_from('<I',raw,36)[0]:
                start=blob.index(raw[p:p+128])
                data.append((start,obj.name,size,align))
                if count==65535:count=struct.unpack_from('<I',raw,r)[0]-1;r+=10
                offset=struct.unpack_from('<I',raw,r)[0]
                if count*8==offset:
                    for j in range(count):
                        guest=struct.unpack_from('<Q',blob,start+j*8)[0]
                        tables[guest]=struct.unpack_from('<Q',blob,start+offset+j*8)[0]
            break
        if not struct.unpack_from('<I',raw,36)[0]:continue
        sym,n=struct.unpack_from('<II',raw,8)
        names=sym+n*18
        for i in range(sym,names,18):
            if raw[i:i+4]!=bytes(4) or raw[i+12:i+14]!=b'\x01\0':continue
            k=names+struct.unpack_from('<I',raw,i+4)[0]
            if raw[k:k+2]==b'f_':
                items.append((int(raw[k+2:raw.index(b'\0',k)],16),obj.name,size,align,struct.unpack_from('<I',raw,i+8)[0]))
                break
        else:raise ValueError("缺少函数地址："+obj.name)
    order=sorted((tables[k]-delta,name,n,a) for k,name,n,a,delta in items)
    remaining=sorted(data)
    pos=remaining[0][0]
    result=[]
    for _,name,n,a in order:
        # Data-only tables have no code address. Insert a table before the
        # next section that would overlap it, including linker padding.
        # verify_stock still requires an exact byte-for-byte reconstruction.
        while remaining:
            start,item,length,boundary=remaining[0]
            if pos>start:raise ValueError('只读数据顺序不匹配')
            end=((pos+a-1)&-a)+n if n else pos
            if end<=start and ((pos+boundary-1)&-boundary)!=start:break
            remaining.pop(0)
            result.append(item)
            pos=start+length
        if n:pos=((pos+a-1)&-a)+n
        result.append(name)
    if not order or not data:raise ValueError("缺少本机链接顺序信息")
    result.extend(row[1] for row in remaining)
    return result

def native_order(cache,blob):
    try:
        return _native_order(cache,blob)
    except (IndexError,KeyError,struct.error,ValueError) as exc:
        raise ValueError('无法还原本机链接顺序：'+str(exc)) from exc

def verify_stock(home,game,scratch,blob,build_id):
    if build_id.encode('ascii')+b'\0' not in blob:
        raise ValueError('DLL 内部标识与本机构建记录不符')
    timestamp=pe_timestamp(blob)
    stock=dict(pairs={},budget=False,filename='swgame.dll')
    if b'swgame.dll.tmp\0' in blob:
        stock.update(filename='swgame.dll.tmp',order=native_order(game/'cache/gamecode',blob))
    if link_recipe(home,game,scratch,stock,build_id,timestamp,True)!=blob:
        raise ValueError('本机缓存重建出的原版 DLL 与当前原版不一致')
    return stock

def object_index(cache,rules):
    """Read the cache once for all supported compiler targets."""
    import re
    index=[]
    # Generated file names are only a search hint. Check every relevant object's
    # complete normalized hash before accepting it, even if the stem matches.
    hint=re.compile(rb'-(main_[0-9]+)\.obj\x00')
    for obj in cache.glob('*.o'):
        raw=obj.read_bytes()
        match=hint.search(raw)
        stem=match[1].decode() if match else obj.stem
        if stem not in rules and match:continue
        try:fingerprint=sha(portable_object(raw))
        except (ValueError,struct.error):fingerprint=None
        index.append((obj.name,stem,fingerprint))
    return index


def match_v2(cache,recipe,index=None):
    rules=recipe['pairs']
    wanted={rule[0]:stem for stem,rule in rules.items()}
    if len(wanted)!=len(rules):raise ValueError('配方存在重复对象')
    found={}
    candidates={}
    if index is None:index=object_index(cache,rules)
    for name,stem,fingerprint in index:
        if stem in rules:candidates.setdefault(stem,[]).append([name,fingerprint])
        if fingerprint not in wanted:continue
        target=wanted[fingerprint]
        if target in found:raise ValueError('缓存存在多个相同对象：'+target)
        found[target]=name
    absent=set(rules)-found.keys()
    if absent:
        return None,dict(missing=sorted(absent-candidates.keys()),different=sorted(absent & candidates.keys()),candidates=candidates)
    return dict(pairs={found[k]:v for k,v in rules.items()},budget=recipe['budget'],canonical=True),None


def match_cpu(rec,cache,variant,failures):
    recipes={}
    if (rec/'v2.json').is_file():
        recipes['x86_64_v2']=json.loads((rec/'v2.json').read_bytes())
    if (rec/'tuned.json').is_file():
        recipes.update(json.loads((rec/'tuned.json').read_bytes()))
    rules={key:v[variant] for key,v in recipes.items() if variant in v}
    if not rules:return None
    index=object_index(cache,{stem for rule in rules.values() for stem in rule['pairs']})
    matches={}
    for target,rule in rules.items():
        profile,problem=match_v2(cache,rule,index)
        if problem:
            failures[target]=problem
            continue
        # Different CPUs can emit identical code. Only merge identical results.
        identity=(tuple(sorted((k,v[0],v[1]) for k,v in profile['pairs'].items())),profile['budget'])
        aliases,resolved=matches.setdefault(identity,([],profile))
        aliases.append(target)
        resolved.setdefault('verified',{}).update(rule.get('verified',{}))
    if len(matches)>1:raise ValueError('本机缓存匹配多套不同的 CPU 补丁，已停止自动选择')
    if not matches:return None
    aliases,profile=next(iter(matches.values()))
    return '/'.join(aliases),profile


def link_recipe(home,game,scratch,profile,build_id,timestamp,local=False):
    from autodll import port
    rec = home / 'trio07'
    pairs = profile['pairs']
    portable=json.loads((rec/'portable.json').read_bytes())
    cache = game / 'cache/gamecode'
    objs=sorted(cache.glob('*.o'));cc=game/'zig/zig.exe';rt=game/'zig/rt'
    if not objs or (not local and len(objs)!=1094) or not cc.is_file():raise ValueError('第二荒野系列重编需要此构建的完整编译缓存和 Zig。请先用原版启动器完成游戏编译。')
    flags=[]
    if 'order' in profile:
        by_name={obj.name:obj for obj in objs}
        names=profile['order']
        if len(names)!=len(objs) or set(names)!=set(by_name):raise ValueError('本机缓存已变化')
        objs=[by_name[name] for name in names]
        flags=['-fno-asynchronous-unwind-tables','-fno-unwind-tables','-fomit-frame-pointer']
    ordered=[];done=set()
    for obj in objs:
        if obj.name in pairs:
            raw=obj.read_bytes();before,after,delta=pairs[obj.name]
            if profile.get('canonical'):
                raw=portable_object(raw)
                if sha(raw)!=before:raise ValueError('编译对象已变化：'+obj.name)
            elif sha(raw)!=before:
                alt=portable.get(after)
                if not alt:raise ValueError('没有兼容的对象补丁：'+obj.name)
                raw=portable_object(raw)
                before,after,delta=alt
                if sha(raw)!=before:raise ValueError('对象代码与已验证版本不一致：'+obj.name)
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
    run('cc','-O1',*flags,'-DGAMELIB_ID="'+build_id+'"','-I'+str(inc),'-c',inc/'gamelib_entry.c','-o',entry)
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
    previous=folder/(variant+'.json')
    try:
        saved=json.loads(previous.read_bytes())
        if not isinstance(saved,dict):saved={}
    except (OSError,ValueError):saved={}
    register('checking','正在检查本机编译输入')
    try:
        build_id=(game/'extracted/swgame.dll.id').read_text().strip()
        if not re.fullmatch('[0-9a-fA-F]{16}',build_id):raise ValueError('本机构建标识格式不符')
        record['id']=build_id
        timestamp=pe_timestamp(blob)
        if build_id.encode('ascii')+b'\0' not in blob or sha(blob)!=original:
            raise ValueError('本机原版与构建标识或指纹不符')
        cache=game/'cache/gamecode'
        matched={}
        fingerprints={}
        normalized={}
        portable=json.loads((home/'trio07/portable.json').read_bytes())
        failures={}
        for base,variants in profiles.items():
            profile=variants.get(variant)
            if not profile:continue
            missing=[]
            different=[]
            for name,(before,after,delta) in profile['pairs'].items():
                if name not in fingerprints:
                    obj=cache/name
                    fingerprints[name]=sha(obj.read_bytes()) if obj.is_file() else None
                if fingerprints[name]==before:continue
                if not fingerprints[name]:
                    missing.append(name)
                    continue
                alt=portable.get(after)
                if name not in normalized:
                    try:normalized[name]=sha(portable_object((cache/name).read_bytes()))
                    except (ValueError,struct.error):normalized[name]=None
                if not alt or normalized[name]!=alt[0]:different.append(name)
            if missing or different:
                failures[base]={'missing':missing,'different':different}
            else:
                identity=(tuple(sorted((k,v[0],v[1]) for k,v in profile['pairs'].items())),profile['budget'])
                matched[identity]=base,profile
        expected_result=None
        if not matched:
            selected=match_cpu(home/'trio07',cache,variant,failures)
            if selected:
                expected_result=selected[1]['verified'].get(original)
                matched['cpu']=selected
        if not matched:
            record.update(profiles=failures,fingerprints=fingerprints,normalized=normalized)
            if not failures:raise ValueError('没有对应的模组编译方案')
            best=min(failures.values(),key=lambda f:(len(f['missing'])+len(f['different']),len(f['missing'])))
            absent=len(best['missing'])
            changed=len(best['different'])
            detail='本机缓存与最接近的方案相比，缺少 %d 个指定文件，另有 %d 个文件内容不匹配'%(absent,changed)
            if build_id=='4b84ee9f4e2915de':
                detail+='。当前为 4b84 兼容构建，现有第二荒野方案未匹配，请保留原缓存'
            raise ValueError(detail+'。诊断见 ModManager/dll-builds/'+original+'/'+variant+'.json')
        if len(matched)!=1:raise ValueError('匹配到多套不同的补丁，无法唯一选择')
        base,profile=next(iter(matched.values()))
        record['recipe_base']=base
        if profile.get('canonical'):
            record['target']=base.replace('x86_64_v','x86-64-v')
            record['objects']=sorted(profile['pairs'])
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
        record['recipe']=sha(json.dumps([1,profile['pairs'],profile['budget']],sort_keys=True).encode())
        cached=folder/(variant+'.dll')
        if saved.get('status')=='built' and all(saved.get(k)==v for k,v in record.items() if k not in ('status','detail')):
            try:
                output=cached.read_bytes()
                if sha(output)==saved.get('result') and (not expected_result or saved['result']==expected_result):
                    record['result']=saved['result']
                    register('built','已校验并复用本机成品')
                    return output,'已校验并复用本机补丁缓存。'
                del output
            except OSError:pass
        stock=verify_stock(home,game,scratch,blob,build_id)
        # Keep the original export name and timestamp for the local build.
        output=link_recipe(home,game,scratch,dict(stock,pairs=profile['pairs'],budget=profile['budget'],canonical=profile.get('canonical',False)),build_id,timestamp,True)
        record['result']=sha(output)
        if expected_result and record['result']!=expected_result:
            raise ValueError('CPU 补丁成品与直接编译的参考结果不一致')
        tmp=folder/(variant+'.tmp')
        try:
            tmp.write_bytes(output)
            os.replace(tmp,cached)
        except OSError:
            tmp.unlink(missing_ok=True)
        register('built','原版重建一致，模组目标文件已逐项校验')
        return output,'已匹配 '+record['target']+' 兼容方案。' if profile.get('canonical') else ''
    except (OSError,ValueError) as exc:
        register('unmatched',str(exc))
        return None,str(exc)
