"""Switch resource editor. Changes stay in memory until export."""
import hashlib
import io, math, os, re, struct, sys, tempfile, zipfile
from pathlib import Path


import evfl, oead

def require(ok, text):
    if not ok:
        raise ValueError(text)

def unpack(b):
    if b[:4] != b'Yaz0':
        return b
    require(8 <= len(b) and int.from_bytes(b[4:8], 'big') <= 512*1024**2, '压缩文件过大或损坏')
    return bytes(oead.yaz0.decompress(b))

def archive(b):
    data = unpack(b)
    require(data.startswith(b'SARC'), '请选择 Switch 版资源包')
    return oead.Sarc(data)

def replace(b, key, data):
    arc = archive(b)
    require(arc.get_file(key) is not None, '包内文件已变化')
    w = oead.SarcWriter.from_sarc(arc)
    w.files[key] = data
    new = bytes(w.write()[1])
    result = bytes(oead.yaz0.compress(new)) if b.startswith(b'Yaz0') else new
    check = archive(result)
    for f in arc.get_files():
        require(bytes(check.get_file(f.name).data) == (data if f.name == key else bytes(f.data)), '包内文件校验失败')
    return result

def read_flow(b):
    f = evfl.EventFlow()
    f.read(b)
    require(f.flowchart is not None, '暂不支持时间轴')
    return f

def fields(f):
    for i, e in enumerate(f.flowchart.events):
        p = getattr(e.data, 'params', None)
        if p:
            for key, val in p.data.items():
                if type(val) in (bool, int, float, str):
                    yield (i, key), (e.name, key, val)
        if hasattr(e.data, 'entry_point_name'):
            yield (i, None), (e.name, '调用入口', e.data.entry_point_name)

def graph(data):
    f=read_flow(data);flow=f.flowchart
    indexes={id(e):i for i,e in enumerate(flow.events)}
    entries={entry.name:indexes[id(entry.main_event.v)] for entry in flow.entry_points if entry.main_event.v is not None}
    nodes=[]
    for e in flow.events:
        d=e.data;edges=[];summary='';kind='汇合'
        def link(label,ref):
            if ref.v is not None:edges.append([label,indexes[id(ref.v)]])
        if hasattr(d,'nxt'):link('下一步',d.nxt)
        if hasattr(d,'cases'):
            kind='条件';summary=str(d.actor.v.identifier)+' · '+d.actor_query.v.v
            for k,target in sorted(d.cases.items()):link('结果 '+str(k),target)
        elif hasattr(d,'forks'):
            kind='并行'
            for j,target in enumerate(d.forks):link('分支 '+str(j+1),target)
            link('汇合',d.join)
        elif hasattr(d,'actor_action'):
            kind='操作';summary=str(d.actor.v.identifier)+' · '+d.actor_action.v.v
        elif hasattr(d,'entry_point_name'):
            kind='调用';summary=(d.res_flowchart_name or flow.name)+' · '+d.entry_point_name
            if d.res_flowchart_name in ('',flow.name) and d.entry_point_name in entries:
                edges.insert(0,['调用',entries[d.entry_point_name]])
        actor=d.actor.v.identifier.name if hasattr(d,'actor') else ''
        params=getattr(d,'params',None)
        msg=params.data.get('MessageId','') if params else ''
        nodes.append(dict(actor=actor,msg=str(msg) if isinstance(msg,str) else '',dynamic=isinstance(msg,evfl.common.Argument),name=e.name,kind=kind,summary=summary,edges=edges,params=[]))
    for i,((node,key),row) in enumerate(fields(f)):nodes[node]['params'].append(i)
    return dict(nodes=nodes,entries=[[name,i] for name,i in entries.items()])


def edit_flow(b, field, text):
    f = read_flow(b)
    before = dict(fields(f))
    old = before[field][2]
    if type(old) is bool:
        require(text.lower() in ('true','false','1','0'), '布尔值请填 True 或 False')
        value = text.lower() in ('true','1')
    else:
        value = type(old)(text)
    if type(value) is float:
        value = struct.unpack('<f',struct.pack('<f',value))[0]
        require(math.isfinite(value), '数值必须有限')
    require('\0' not in text, '不能包含空字符')
    idx, key = field
    if key is None:
        require(text.strip(), '调用入口不能为空')
        f.flowchart.events[idx].data.entry_point_name = text
    else:
        f.flowchart.events[idx].data.params.data[key] = value
    buf = io.BytesIO()
    require(f.write(buf), '写入事件失败')
    out = buf.getvalue()
    check = read_flow(out)
    before[field] = (*before[field][:2], value)
    require(dict(fields(check)) == before and len(f.flowchart.events)==len(check.flowchart.events), '事件回读不一致')
    return out

def mesh_tool(helper,tmp,cmd):
    import subprocess
    out=subprocess.run([helper,cmd],cwd=tmp,capture_output=True,timeout=60,creationflags=subprocess.CREATE_NO_WINDOW)
    require(not out.returncode,out.stderr.decode('utf8','replace')[:180] or '该资源暂不支持此操作')
def texture_png(texture,helper,key,path):
    from PIL import Image
    with tempfile.TemporaryDirectory() as t:
        d=Path(t);body=bytearray(unpack(texture))
        (d/'tex.bfres').write_bytes(body);(d/'pick.txt').write_text(key,'utf8')
        mesh_tool(helper,d,'--info')
        def info():return json.loads((d/'info.json').read_bytes())
        row=info();size=(row['width'],row['height']);fmt=row['format'].split('_')[0]
        require(fmt in ('BC1','BC3') and row['count']==1 and row['mode']=='Default' and max(size)<=4096 and row['block']<=5,'暂支持标准布局的 BC1、BC3 单张贴图')
        with Image.open(path) as im:
            require(im.format=='PNG' and im.size==size,'请选择同尺寸 PNG：%d × %d'%size)
            image=im.convert('RGBA')
        if fmt=='BC1':require(image.getextrema()[3][0]==255,'BC1 请使用不透明底色图，不能丢弃透明通道')
        original=(d/'pixels').read_bytes();base=body.find(original)
        require(original and base>=0 and body.count(original)==1,'无法唯一定位贴图区段')
        bpp=8 if fmt=='BC1' else 16
        expected=[]
        for level,off in enumerate(row['offsets']):
            width,height=[max(1,n>>level) for n in size]
            blockw,blockh=(width+3)//4,(height+3)//4
            stride=blockw*bpp
            bh=1<<row['block']
            while bh>1 and blockh<=bh*4:bh//=2
            buf=io.BytesIO()
            mip=image.resize((width,height),Image.Resampling.LANCZOS)
            if fmt=='BC1':mip=mip.convert('RGB')
            mip.save(buf,'DDS',pixel_format='DXT1' if fmt=='BC1' else 'DXT5')
            encoded=buf.getvalue()[128:];before=(d/('raw'+str(level))).read_bytes()
            require(len(encoded)==len(before)==stride*blockh,'贴图尺寸校验失败')
            expected.append(encoded)
            for y in range(blockh):
                for x in range(0,stride,16):
                    index=y*stride+x;length=min(stride-x,16)
                    pos=off+((y//(8*bh))*((stride+63)//64)+x//64)*512*bh+(y//8%bh)*512+(x%64//32)*256+(y%8//2)*64+(x%32//16)*32+y%2*16
                    require(original[pos:pos+length]==before[index:index+length],'原始贴图布局校验失败，未写入')
                    body[base+pos:base+pos+length]=encoded[index:index+length]
        (d/'tex.bfres').write_bytes(body);mesh_tool(helper,d,'--info')
        require(info()==row and all((d/('raw'+str(i))).read_bytes()==v for i,v in enumerate(expected)),'贴图回读失败')
        return native(bytes(body))
def annotate(doc,content):
    body=unpack(content)
    offsets=[m.start() for m in re.finditer(b'FMAT',body)]
    for i,mat in enumerate(doc.get('mats',[])):
        buf=base64.b64decode(mat.pop('data'));pos=-1
        if len(offsets)==len(doc['mats']) and offsets[i]+112<=len(body):
            key=struct.unpack_from('<Q',body,offsets[i]+16)[0]
            ptr=struct.unpack_from('<Q',body,offsets[i]+104)[0]
            if body[key+2:].startswith(mat['name'].encode()+b'\0') and buf and body[ptr:ptr+len(buf)]==buf:pos=ptr
        mat['values']={k:list(struct.unpack_from('<4f',buf,j)) for k,j in mat['colors'].items() if 0<=j<=len(buf)-16} if pos>=0 else {}
        mat['offset']=pos
def rigdiff(doc,other):
    result=[]
    for name,rig in doc.get('rigs',{}).items():
        def parents(lst):return {b:lst[i][0] if 0<=i<len(lst) else '' for b,i in lst}
        left=parents(rig);right=parents(other.get('rigs',{}).get(name,[]))
        missing=set(left)-set(right);changed={b for b in set(left)&set(right) if left[b]!=right[b]}
        result.append('%s   ·   %d 骨骼，缺失 %d，父级变化 %d，新增 %d'%(name,len(left),len(missing),len(changed),len(set(right)-set(left))))
        if missing or changed:result.append('注意  '+', '.join(sorted(missing|changed)[:12]))
    return '\n'.join(result)
def lab(w,p,op,arg):
    home=Path(sys.executable).parent if getattr(sys,'frozen',False) else Path(__file__).resolve().parent
    helper=home/'ModelPreview/ModelMesh.exe'
    if op=='motion':
        clip,source=arg
        with tempfile.TemporaryDirectory() as t:
            d=Path(t);(d/'mesh.bfres').write_bytes(unpack(w.content))
            key='Player' if p.stem.startswith(('Armor_','Player','Link')) else p.stem
            anim=p.with_name(key+'_Animation.sbfres')
            if source:body=Path(source).read_bytes()
            elif (w.base/anim).exists():body=w.read(anim)
            else:body=(w.game/'extracted'/anim).read_bytes()
            (d/'anim.bfres').write_bytes(unpack(body));(d/'clip.txt').write_text(clip or '','utf8')
            mesh_tool(helper,d,'--motion')
            if not clip:return json.loads((d/'clips.json').read_bytes())
            meta=json.loads((d/'motion.json').read_bytes());meta['motion']=base64.b64encode((d/'motion.bin').read_bytes()).decode()
            return meta
    texture=resource_pair(w,p)
    if op=='physicsCheck':
        if not p.stem.startswith('Armor_'):return '当前不是服装。仅对服装扫描物理引用。'
        with tempfile.TemporaryDirectory() as td:
            folder=Path(td)
            export_physics(w,{p.stem:(w.content,texture)},folder,None)
            return (folder/'PhysicsRefs/物理引用清单.txt').read_text('utf8')[:6000]
    if op=='commitLab':
        require(getattr(w,'prepared',None) and w.prepared[0]==p and w.prepared[1]==arg,'预览已过期，请重新生成')
        items=w.prepared[2];w.commit(items);w.prepared=None
        if p in items:w.content=items[p]
        return
    w.prepared=None
    content=w.content
    if op=='pngEdit':
        require(texture,'没有独立贴图包')
        texture=texture_png(texture,helper,*arg)
        items={texture_file(p):texture}
    else:
        i,key,values=arg
        require(len(values)==4 and all(0<=v<=1 for v in values),'颜色通道取值为 0 到 1')
        mat=w.call('preview',[None,False])['mats'][i]
        require(key in mat['values'],'该材质不支持直接修改')
        pos=mat['offset']+mat['colors'][key];body=bytearray(unpack(content))
        struct.pack_into('<4f',body,pos,*values)
        content=native(bytes(body));items={p:content}
    doc=preview_mesh(content,texture,helper,getattr(w,'shared',None))
    if op=='colorEdit':
        from PIL import Image
        for row in doc['rows']:
            if row['material']==mat['name'] and row['model']==mat['model'] and row['tex'] in doc['textures']:
                tag=row['tex']+'@preview'
                if tag not in doc['textures']:
                    im=Image.open(io.BytesIO(base64.b64decode(doc['textures'][row['tex']]))).convert('RGBA')
                    im=im.point([round(x*c) for c in values for x in range(256)])
                    img=io.BytesIO();im.save(img,'PNG');doc['textures'][tag]=base64.b64encode(img.getvalue()).decode()
                row['tex']=tag
        require(all(abs(x-y)<.0001 for x,y in zip(doc['mats'][i]['values'][key],values)),'颜色回读失败')
    token=hashlib.sha256(next(iter(items.values()))).hexdigest()
    doc['token']=token;w.prepared=p,token,items
    return doc


def preview_mesh(content,texture,helper,shared=None):
    import subprocess
    from PIL import Image
    require(helper.is_file(),'模型预览组件未安装，仍可提交替换。')
    with tempfile.TemporaryDirectory(prefix='sw-model-') as td:
        tmp=Path(td)
        (tmp/'mesh.bfres').write_bytes(unpack(content))
        if texture:
            try:(tmp/'tex.bfres').write_bytes(unpack(texture))
            except Exception:pass
        if shared:(tmp/'shared.bfres').write_bytes(shared)
        proc=subprocess.run([helper],cwd=td,creationflags=subprocess.CREATE_NO_WINDOW,capture_output=True,timeout=24)
        require(not proc.returncode,'网格过大或格式暂不支持，仍可提交替换。')
        doc=json.loads((tmp/'preview.json').read_bytes())
        require(doc['rows'],'没有可预览的三角网格。')
        doc['mesh']=base64.b64encode((tmp/'mesh.bin').read_bytes()).decode()
        images={}
        budget=12*1024**2
        for tex in doc.pop('maps'):
            try:
                fmt=tex['format'].split('_')[0]
                size=tex['width'],tex['height']
                data=(tmp/tex['path']).read_bytes()
                if fmt in ('BC1','BC2','BC3','BC7'):
                    im=Image.frombytes('RGBA',size,data,'bcn',(int(fmt[-1]),fmt))
                elif fmt=='R8':im=Image.frombytes('RGBA',size,data)
                else:continue
                im.thumbnail((512,512))
                buf=io.BytesIO()
                im.save(buf,format='PNG')
                budget-=buf.tell()
                if budget<0:break
                images[tex['name']]=base64.b64encode(buf.getvalue()).decode()
            except (OSError,ValueError,KeyError):continue
        aliases=doc.pop('aliases',{})
        for row in doc['rows']:
            if row['tex'] not in images and row['tex'] in aliases:row['tex']=aliases[row['tex']]
        doc['textures']=images
        annotate(doc,content)
        return doc



def models(b):
    data = unpack(b)
    require(data[:4]==b'FRES' and data[12:14]==b'\xff\xfe' and len(data)>=208 and struct.unpack_from('<I',data,28)[0]==len(data), '模型文件损坏或格式不符')
    require(data[8:12]==b'\x03\x00\x05\x00','仅支持 Switch 版 BFRES 5.0.3')
    names = []
    base = struct.unpack_from('<Q',data,40)[0]
    for i in range(struct.unpack_from('<H',data,188)[0]):
        off = base+120*i
        require(data[off:off+4]==b'FMDL','模型索引异常')
        pos = struct.unpack_from('<Q',data,off+16)[0]
        length = struct.unpack_from('<H',data,pos)[0]
        name = data[pos+2:pos+2+length].decode()
        require(name and len(name.encode())==length,'模型名无效')
        names.append(name)
    return sorted(names)

def export_physics(w,assets,folder,ids):
    # ModelUser, PhysicsUser and file stem can all differ. Never infer the latter from the former.
    root=w.game;clean=root/'ModManager/original/extracted'
    state=root/'ModManager/state.json'
    live=json.loads(state.read_bytes()).get('live',{}) if state.exists() else {}
    packed=w.room if ids else None
    def source(p):
        if packed:return packed.read(p)
        if p in w.changes or (w.base/p).is_file():return w.read(p)
        return ((clean if 'extracted/'+p.as_posix() in live else root/'extracted')/p).read_bytes()
    desired=set(ids or [name for data,tex in assets.values() for name in models(data)])
    files={p.relative_to(base) for base in (root/'extracted',clean,w.base) for layer in ('romfs','aoc1')
           for p in (base/layer/'Actor/Pack').glob('Armor_*.sbactorpack') if re.fullmatch(r'Armor_[A-Za-z0-9_]+[.]sbactorpack',p.name)}
    target=folder/'PhysicsRefs'
    target.mkdir()
    lines=['服装模型与物理引用清单','按装备包拆分，保留各自的内部路径。请勿直接用这些文件覆盖其他装备包。','Dummy 表示该装备未指定独立物理配置。此清单不验证换模后的骨骼兼容性。','']
    count=0;found=set();warnings=[]
    for p in sorted(files):
        try:
            buf=unpack(source(p))
            if not any(stem.encode()+b'\0' in buf for stem in assets):continue
            arc=archive(buf)
            link='Actor/ActorLink/'+p.stem+'.bxml'
            def params(key):
                data=arc.get_file(key)
                if not data:raise ValueError(key)
                return oead.aamp.ParameterIO.from_binary(bytes(data.data))
            config=params(link)
            fields=config.objects['LinkTarget'].params
            model=str(fields['ModelUser'].v);phys=str(fields['PhysicsUser'].v)
            modelkey='Actor/ModelList/'+model+'.bmodellist'
            doc=params(modelkey)
            matches=set()
            for obj in doc.lists['ModelData'].lists.values():
                stem=str(obj.objects['Base'].params['Folder'].v)
                if stem not in assets:continue
                for unit in obj.lists['Unit'].objects.values():
                    name=str(unit.params['UnitName'].v)
                    if name in desired:matches.add(name)
            if not matches:continue
            found.update(matches)
            lines.extend([p.as_posix(),'  模型  '+', '.join(sorted(matches)),'  ModelUser  '+model,'  PhysicsUser  '+phys])
            keys={link,modelkey}
            if phys not in ('','Dummy'):
                physkey='Actor/Physics/'+phys+'.bphysics'
                keys.add(physkey)
                if not arc.get_file(physkey):warnings.append(p.stem+' 缺少 '+physkey)
                else:
                    text=params(physkey).to_text()
                    for sub,suffix in [('Cloth','hkcl'),('SupportBone','bphyssb')]:
                        for ref in re.findall(r'([\w./-]+[.]'+suffix+r')\b',text):
                            key='Physics/'+sub+'/'+ref
                            if not arc.get_file(key):warnings.append(p.stem+' 未在包内找到 '+key)
            for f in arc.get_files():
                if f.name not in keys and not f.name.startswith(('Physics/','Actor/BoneControl/')):continue
                if not re.fullmatch(r'[A-Za-z0-9_./-]+',f.name) or any(x in ('','.','..') or Path(x).is_reserved() or x.endswith('.') for x in f.name.split('/')):
                    warnings.append(p.stem+' 已忽略异常路径');continue
                path=target/p.parts[0]/p.stem/f.name
                path.parent.mkdir(parents=True,exist_ok=True)
                with path.open('xb') as out:out.write(bytes(f.data))
                count+=1
                if f.name.startswith('Physics/'):lines.append('  '+f.name)
            lines.append('')
        except (FileNotFoundError,RuntimeError,KeyError,ValueError,IndexError,struct.error) as e:
            warnings.append(p.name+' 无法解析 '+str(e)[:100])
    warnings.extend('未匹配独立装备引用  '+name for name in sorted(desired-found))
    if warnings:lines.extend(['待核对',*warnings])
    (target/'物理引用清单.txt').write_text('\n'.join(lines)+'\n','utf-8-sig')
    return count+1,len(warnings)


def texture_file(source):
    return source.with_name(source.stem+'.Tex'+source.suffix)

def validate_texture(b):
    require(not models(b) and b'BNTX' in unpack(b),'请选择有效的 Switch 贴图包')

def native(b):
    return b if b.startswith(b'Yaz0') else bytes(oead.yaz0.compress(b))

def mesh_helper():
    home=Path(sys.executable).parent if getattr(sys,'frozen',False) else Path(__file__).resolve().parent
    return home/'ModelPreview/ModelMesh.exe'

def texture_job(b,reference=None,output=None):
    import subprocess
    from PIL import Image
    validate_texture(b)
    with tempfile.TemporaryDirectory(prefix='studio-tex-') as td:
        tmp=Path(td)
        (tmp/'tex.bfres').write_bytes(unpack(b))
        if reference:(tmp/'original.bfres').write_bytes(unpack(reference))
        result=subprocess.run([mesh_helper(),'--textures' if output else '--check-textures'],cwd=tmp,
                              creationflags=subprocess.CREATE_NO_WINDOW,timeout=45,capture_output=True)
        require(result.returncode==0,'无法读取贴图，或新贴图包缺少原有的纹理名称。')
        if not output:return
        entries=json.loads((tmp/'textures.json').read_bytes())
        count=0
        for i,entry in enumerate(entries):
            try:
                fmt=entry['format'].split('_')[0]
                size=(entry['width'],entry['height'])
                data=(tmp/str(i)).read_bytes()
                if fmt in ('BC1','BC2','BC3','BC4','BC5','BC7'):
                    mode={'BC4':'L','BC5':'RGB'}.get(fmt,'RGBA')
                    im=Image.frombytes(mode,size,data,'bcn',(int(fmt[-1]),'BC5S' if fmt=='BC5' and 'SNORM' in entry['format'].upper() else fmt))
                elif entry['format'].startswith('R8_G8_B8_A8'):im=Image.frombytes('RGBA',size,data)
                elif entry['format'].startswith('R8_UNORM'):im=Image.frombytes('L',size,data)
                else:continue
            except (OSError,ValueError,KeyError,RuntimeError):continue
            safe=re.sub(r'[^\w.-]','_',entry['name'])[:100]
            im.save(output/f'{i:03}_{safe}.png');count+=1
        require(count,'未找到支持导出 PNG 的贴图，请使用原格式导出。')
        return count,len(entries)-count

def resource_pair(w,p):
    texture=texture_file(p)
    if texture in w.changes or (w.base/texture).is_file():return w.read(texture)
    game=getattr(w,'game',None)
    if game and w.base!=game/'extracted':
        state=game/'ModManager/state.json'
        live=json.loads(state.read_bytes()).get('live',{}) if state.exists() else {}
        folder=game/'ModManager/original' if 'extracted/'+texture.as_posix() in live else game
        path=folder/'extracted'/texture
        if path.is_file():return path.read_bytes()
    return None

def export_resources(w,destination,mode,ids):
    require(w.mode==2 and mode in ('both','model','texture','edit','png','physics'),'请先选择模型')
    parent=Path(destination).resolve()
    require(parent.is_dir() and 'extracted' not in [s.lower() for s in parent.parts] and not parent.is_relative_to(w.base.resolve()),'请选择游戏资源目录以外的导出位置')
    assets={}
    def add(stem,data,tex):
        require(stem and Path(stem).name==stem and not Path(stem).is_reserved() and ':' not in stem,'文件名无效')
        if stem in assets:require(assets[stem]==(data,tex),'同名资源来自不同来源，请分开导出')
        assets[stem]=(data,tex)
    if ids:
        require(w.room and len(ids)<=3 and all(n in w.room.paths and n!='Link' for n in ids),'请重新选择试穿部件')
        for name in ids:
            stem,data,tex=w.room.pair(name)
            add(stem,data,tex)
    else:
        require(w.file and w.file in w.files,'请先打开模型')
        add(w.file.stem,w.content,resource_pair(w,w.file))
    folder=next(iter(assets)) if len(assets)==1 else 'Outfit'
    folder+='_'+dict(physics='Physics',both='SBFRES',model='Model',texture='Texture',edit='BFRES',png='PNG')[mode]
    missing=[];skipped=0;count=0
    with tempfile.TemporaryDirectory(dir=parent,prefix='.studio-') as td:
        temp=Path(td)/'result';temp.mkdir()
        for stem,(data,tex) in assets.items():
            require(models(data),'没有可用模型')
            if mode=='png':
                out=temp/stem;out.mkdir()
                number,lost=texture_job(tex or data,output=out) if tex else (0,0)
                if not number:missing.append(stem)
                count+=number;skipped+=lost
                continue
            suffix='.bfres' if mode=='edit' else '.sbfres'
            for tag,body in [('',data),('.Tex',tex)]:
                if mode=='texture' and not tag or mode=='model' and tag:continue
                if not body:missing.append(stem);continue
                if tag:validate_texture(body)
                buf=unpack(body) if mode=='edit' else body
                path=temp/(stem+tag+suffix)
                with path.open('xb') as stream:stream.write(buf)
                require(path.read_bytes()==buf,'导出回读校验失败');count+=1
        if mode=='physics':
            require(all(k.startswith('Armor_') for k in assets),'此选项仅适用于服装模型')
            extra,skipped=export_physics(w,assets,temp,ids)
            count+=extra
        require(count,'当前资源没有独立贴图包，请导出模型或检查共享贴图。')
        for j in range(1000):
            dest=parent/(folder if not j else folder+'_'+str(j))
            if dest.exists():continue
            try:temp.rename(dest);break
            except FileExistsError:continue
        else:raise ValueError('同名目录过多，请更换位置')
    return dict(folder=str(dest),count=count,missing=missing,skipped=skipped)

def model_swap(target, source, paired):
    b=source.read_bytes()
    names=models(target)
    require(names and models(b)==names,'内部模型名不一致，请先适配目标模型名。')
    result={'':native(b)}
    if paired:
        tex=texture_file(source).read_bytes()
        validate_texture(tex)
        result['.Tex']=native(tex)
    return result


def export(path,changes,original=None):
    name = path.stem
    require(changes and name.strip(' .')==name and name and not re.search(r'[<>:"/\\|?*]',name) and not path.with_suffix('').is_reserved(), '请使用有效的模组名并先提交修改')
    require(path.suffix.lower()=='.zip' and 'extracted' not in [n.lower() for n in path.parts], '请导出到游戏资源目录以外的 ZIP 文件')
    with tempfile.NamedTemporaryFile(dir=path.parent,delete=False) as f:
        tmp = Path(f.name)
    try:
        with zipfile.ZipFile(tmp,'w',zipfile.ZIP_DEFLATED) as z:
            for rel,b in changes.items():
                require(not rel.is_absolute() and '..' not in rel.parts and rel.parts[0] in ('romfs','aoc1'), '资源路径异常')
                z.writestr(name+'/extracted/'+rel.as_posix(),b)
            if original:
                proof={'extracted/'+k.as_posix():[v,hashlib.sha256(changes[k]).hexdigest()] for k,v in original.items() if k in changes}
                if proof:z.writestr(name+'/studio-overlay.json',json.dumps(proof))
        with zipfile.ZipFile(tmp) as z:
            require(z.testzip() is None,'ZIP 校验失败')
        os.replace(tmp,path)
    finally:
        tmp.unlink(missing_ok=True)


import json, base64

def audit(w,op,game,staged,token=None):
    """Recompute the preview before staging. Never edit the selected folder."""
    from monsters import INFO,RSTB,encode
    from rstb import ResourceSizeTable
    game=Path(game)
    require(w.base is not None,'请先打开游戏或模组')
    current=w.base.resolve()==(game/'extracted').resolve()
    full=not staged and not current
    state=game/'ModManager/state.json'
    live=json.loads(state.read_bytes())['live'] if state.exists() else {}
    boot=Path('romfs/Pack/Bootup.pack')
    event='Event/EventInfo.product.sbyml'
    def pristine(p):
        if 'extracted/'+p.as_posix() in live:return game/'ModManager/original/extracted'/p
        return game/'extracted'/p
    def source(p):
        if p in w.changes or (w.base/p).is_file():return w.read(p)
        return pristine(p).read_bytes()
    def doc(b):return oead.byml.from_binary(unpack(b))
    files=set(w.changes)
    if full:
        files.update(p for p in (INFO,RSTB,boot) if (w.base/p).is_file())
        for pattern in ('*/Map/MainField/*/*.smubin','*/Event/**/*.sbeventpack','*/Model/*.sbfres','*/Actor/Pack/*.sbactorpack'):
            files.update(p.relative_to(w.base) for p in w.base.glob(pattern) if p.parts[len(w.base.parts)] in ('romfs','aoc1'))
    if current and not staged:files.update((INFO,RSTB,boot))
    fixes=[];warnings=[];out={};limits={};basehash={}
    def stage(p,src,data):
        out[p]=data;basehash[p]=hashlib.sha256(src).hexdigest()
    def warn(p,e):warnings.append(p.as_posix()+' · '+str(e)[:160])
    def measure(name,b):
        size=int.from_bytes(b[4:8],'big') if b.startswith(b'Yaz0') else len(b)
        require(0<size<=512*1024**2,'资源长度异常')
        limits[name]=max(limits.get(name,0),size)
    actors=None;events=None
    if INFO in files or any(p.suffix=='.smubin' for p in files):
        try:
            src=source(INFO);data=doc(src)
            def rows(d):
                keys=[int(k)&0xffffffff for k in d['Hashes']]
                require(len(keys)==len(d['Actors'])==len(set(keys)) and keys==sorted(keys),'角色表索引重复或顺序异常')
                return dict(zip(keys,d['Actors']))
            cur=rows(data)
            if INFO in files and not current:
                old=rows(doc(pristine(INFO).read_bytes()))
                lost=old.keys()-cur.keys()
                names={a['name'] for a in cur.values()}
                require(not any(old[k]['name'] in names for k in lost),'角色名称对应多个索引，跳过自动修复')
                raised=0
                for k,a in old.items():
                    if k in lost:cur[k]=a
                    elif a['name']!=cur[k]['name']:raise ValueError('角色哈希冲突 '+a['name'])
                    elif int(a.get('instSize',0))>int(cur[k].get('instSize',0)):
                        cur[k]['instSize']=a['instSize'];raised+=1
                if lost or raised:
                    keys=sorted(cur)
                    data['Hashes']=oead.byml.Array([oead.U32(k) for k in keys])
                    data['Actors']=oead.byml.Array([cur[k] for k in keys])
                    new=encode(data,src)
                    require(oead.byml.to_binary(doc(new),False)==oead.byml.to_binary(data,False),'角色表回读失败')
                    stage(INFO,src,new)
                    fixes.append(f'角色表 · 补回 {len(lost)} 项，恢复 {raised} 项实例容量')
            actors={a['name'] for a in data['Actors']}
            if INFO in files:measure('Actor/ActorInfo.product.byml',out.get(INFO,src))
        except Exception as e:warn(INFO,e)
    if boot in files or any(p.suffix=='.sbeventpack' for p in files):
        try:
            src=source(boot)
            def get_event(b):
                arc=archive(b);entry=arc.get_file(event)
                require(entry is not None,'缺少事件表，需手动核对 Bootup')
                return bytes(entry.data)
            buf=get_event(src);events=doc(buf)
            if boot in files and not current:
                old=doc(get_event(pristine(boot).read_bytes()))
                missing=sorted(set(old.keys())-set(events.keys()))
                if missing:
                    for k in missing:events[k]=old[k]
                    buf=encode(events,buf)
                    new=replace(src,event,buf)
                    require(oead.byml.to_binary(doc(get_event(new)),False)==oead.byml.to_binary(events,False),'事件表回读失败')
                    stage(boot,src,new)
                    fixes.append('事件表 · 补回 %d 个原始入口，如 %s'%(len(missing),missing[0]))
            if boot in files:measure('Event/EventInfo.product.byml',buf)
        except Exception as e:warn(boot,e)
    missing_actors=set()
    for p in sorted(files-{INFO,RSTB,boot}):
        try:
            if p.suffix not in ('.smubin','.sbeventpack','.sbactorpack','.sbfres'):continue
            name=p.relative_to(p.parts[0]).with_suffix('.'+p.suffix[2:]).as_posix()
            if p.parts[0]=='aoc1':name='Aoc/0010/'+name
            if p.suffix in ('.sbactorpack','.sbfres') and p not in w.changes:
                with (w.base/p).open('rb') as f:head=f.read(16)
                if head.startswith(b'Yaz0'):measure(name,head)
                continue
            b=w.read(p);measure(name,b)
            if p.suffix=='.smubin':
                mapdoc=doc(b);objs=mapdoc.get('Objs',[])
                ids=[int(a['HashId'])&0xffffffff for a in objs]
                if len(set(ids))!=len(ids):warn(p,'存在重复的地图对象编号')
                if actors is not None:
                    for a in objs:
                        n=a.get('UnitConfigName','')
                        if n.startswith('Enemy_') and n not in actors and n not in missing_actors:
                            missing_actors.add(n);warn(p,'角色表未找到 '+n)
            elif p.suffix=='.sbeventpack':
                arc=archive(b)
                for f in arc.get_files():
                    if not f.name.endswith('.bfevfl'):continue
                    flow=read_flow(unpack(bytes(f.data))).flowchart
                    entries={v.name for v in flow.entry_points}
                    for e in flow.events:
                        sub=e.data
                        if not hasattr(sub,'entry_point_name'):continue
                        ref=sub.res_flowchart_name
                        if not ref or ref==flow.name:
                            if sub.entry_point_name not in entries:warn(p,flow.name+' 缺少入口 '+sub.entry_point_name)
                        elif p in w.changes and events is not None and ref+'<'+sub.entry_point_name+'>' not in events:
                            warn(p,'请核对跨事件引用 '+ref+'<'+sub.entry_point_name+'>')
        except Exception as e:warn(p,e)
    if RSTB in files or limits:
        try:
            src=source(RSTB)
            def table(b):return ResourceSizeTable(unpack(b),False)
            t=table(src);restored=0;grown=[]
            if not current and RSTB in files:
                old=table(pristine(RSTB).read_bytes())
                for dst,ref in ((t.crc32_map,old.crc32_map),(t.name_map,old.name_map)):
                    for k,v in ref.items():
                        if k not in dst or 0<dst[k]<v:dst[k]=v;restored+=1
            for k,size in sorted(limits.items()):
                before=t.get_size(k)
                if before and before<size:
                    t.set_size(k,size+4096);grown.append(f'{k}  {before} → {size+4096}')
            if restored or grown:
                buf=io.BytesIO();t.write(buf,False)
                new=bytes(oead.yaz0.compress(buf.getvalue())) if src.startswith(b'Yaz0') else buf.getvalue()
                check=table(new)
                require(check.crc32_map==t.crc32_map and check.name_map==t.name_map,'资源表回读失败')
                stage(RSTB,src,new)
                if restored:fixes.append(f'资源表 · 恢复 {restored} 项原始记录或容量')
                fixes.extend(grown)
        except Exception as e:warn(RSTB,e)
    signature=hashlib.sha256()
    for p,b in sorted(out.items()):
        signature.update(str(p).encode()+basehash[p].encode()+hashlib.sha256(b).digest())
    signature.update(json.dumps([warnings,fixes]).encode())
    stamp=signature.hexdigest()
    if op=='repair':
        require(token==stamp and out,'检查结果已变化，请重新检查')
        for p in out:
            if p not in w.changes and p in (INFO,RSTB,boot):w.monster_base[p]=basehash[p]
        w.commit(out);w.file=None
    return dict(count=len(files),fixes=fixes,warnings=warnings,token=stamp,targets=[p.as_posix() for p in out],full=full)



class Workspace:
    def __init__(self):
        self.changes={}
        self.undo=[]
        self.monster_base={}
        self.shared=None
        self.base=None
        self.file=None

    def read(self,p):
        return self.changes[p] if p in self.changes else (self.base/p).read_bytes()

    def commit(self,files):
        self.undo.append({k:self.changes.get(k) for k in files})
        self.undo=self.undo[-15:]
        self.changes.update(files)

    def call(self,op,arg):
        if op in ('audit','repair'):return audit(self,op,*arg)
        if op=='merge':
            import smartmerge
            return smartmerge.process(arg)
        if op=='compare':
            from conflicts import compare_files
            return [compare_files(job) for job in arg]
        if op=='resourceExport':return export_resources(self,*arg)
        if op=='wardrobe':
            from wardrobe import Wardrobe
            require(self.base and self.mode==2,'请先打开模型资源')
            self.room=Wardrobe(self,arg[0],arg[1],archive,unpack,models,preview_mesh)
            return self.room.catalog
        if op=='outfit':
            require(getattr(self,'room',None),'请重新打开试衣间')
            return self.room.assemble(arg)
        if op=='list':
            self.room=None
            path,mode=arg[:2]
            base=Path(path)
            if base.name.lower()!='extracted':
                base=base/'extracted'
            require(base.is_dir(),'请选择包含 extracted 的游戏或模组目录')
            if mode in (4,5,6):
                from monsters import Monsters,Equipment
                previous=self.base,self.changes
                if base!=self.base:self.changes={}
                self.base=base
                try:editor=(Monsters if mode==4 else Equipment)(self,arg[2],replace,mode)
                except Exception:
                    self.base,self.changes=previous
                    raise
                if base!=previous[0]:
                    self.undo.clear()
                    self.monster_base.clear()
                    self.shared=None
                self.monster=editor
                self.mode=mode
                self.files=sorted(editor.catalog)
                self.file=None
                return [p.as_posix() for p in self.files]
            pattern=('Event/**/*.sbeventpack','Terrain/**/*.hght.sstera','Model/*.sbfres')[mode]
            files=sorted(f.relative_to(base) for part in ('romfs','aoc1') for f in (base/part).glob(pattern) if '.Tex' not in f.name)
            if self.base!=base:
                self.shared=None
                self.changes.clear()
                self.undo.clear()
                self.monster_base.clear()
            self.base,self.mode,self.files=base,mode,files
            self.game=Path(arg[2]) if len(arg)>2 else base.parent
            if mode==0:
                from dialogue import Dialogue
                self.dialogue=Dialogue(self,arg[2] if len(arg)>2 else base.parent)
            self.file=None
            return [p.as_posix() for p in files]
        if op=='undo':
            require(self.undo,'暂无可撤销的修改')
            for k,v in self.undo.pop().items():
                if v is None:self.changes.pop(k,None)
                else:self.changes[k]=v
            self.file=None
            return
        if op=='export':
            export(Path(arg),self.changes,self.monster_base)
            return
        if op=='npcNames' and self.mode==0:
            return {p.as_posix():self.dialogue.names[p.stem] for p in self.files if p.stem in self.dialogue.names}
        if op=='enemyNames':
            return {p.as_posix():v[2] for p,v in self.monster.catalog.items()}
        if op=='open':
            self.prepared=None
            p=Path(arg)
            require(p in self.files,'资源不在当前目录')
            if self.mode in (4,5,6):
                self.file=p
                return self.monster.describe(p)
            b=self.read(p)
            if self.mode==2:
                names=models(b)
                require(names,'该资源没有独立模型')
                keys=names
            else:
                a=archive(b)
                keys=[f.name for f in a.get_files() if f.name.endswith(('.bfevfl','.hght')[self.mode])]
                require(keys,'该包没有可编辑的事件流程，暂不支持纯时间轴。' if self.mode==0 else '没有可编辑的资源')
            self.file,self.content,self.keys=p,b,keys
            return keys
        p=self.file
        require(p is not None,'请先选择资源')
        if self.mode in (4,5,6):
            if self.mode!=4:
                require(op=='gearEdit','无效的装备操作')
                return self.monster.update(p,arg)
            if op=='enemyEdit':return self.monster.update(p,arg)
            if op=='region':return self.monster.cell(arg)
            if op=='pointEdit':return self.monster.edit_point(arg)
            if op=='spawn':return self.monster.add(p,arg)
            raise ValueError('无效的怪物编辑操作')
        if op in ('motion','physicsCheck','pngEdit','colorEdit','commitLab'):
            require(self.mode==2,'请先选择模型')
            return lab(self,p,op,arg)
        if op=='preview':
            require(self.mode==2,'请选择模型文件')
            source,paired=arg
            content=self.content
            texture=resource_pair(self,p)
            only=source and Path(source).stem.lower().endswith('.tex')
            if only:
                require(texture,'当前模型没有可单独替换的贴图包')
                candidate=Path(source).read_bytes()
                texture_job(candidate,reference=texture)
                texture=candidate
            elif source:
                content=Path(source).read_bytes()
                require(models(content)==models(self.content),'内部模型名不一致，不能替换。')
                if paired:
                    external=texture_file(Path(source))
                    require(external.is_file(),'未找到同目录的 '+external.name)
                    texture=external.read_bytes()
                    validate_texture(texture)
            home=Path(sys.executable).parent if getattr(sys,'frozen',False) else Path(__file__).resolve().parent
            shared=None
            if p.name.startswith('Armor_'):
                if self.shared is None:
                    self.shared=b''
                    try:
                        title=archive(self.read(Path('romfs/Pack/TitleBG.pack')))
                        self.shared=unpack(bytes(title.get_file('Model/Link.Tex.sbfres').data))
                    except (RuntimeError,ValueError,OSError,AttributeError):pass
                shared=self.shared
            try:result=preview_mesh(content,texture,home/'ModelPreview/ModelMesh.exe',shared)
            except Exception as exc:result={'warning':str(exc)}
            if source and not only and 'rigs' in result:
                result['check']=rigdiff(self.call('preview',[None,False]),result)
            if source:result['fingerprint']=[hashlib.sha256(unpack(content)).hexdigest(),hashlib.sha256(unpack(texture)).hexdigest() if paired or only else None]
            return result
        if op=='model':
            require(self.mode==2,'请选择模型文件')
            source,tex=arg[:2];src=Path(source)
            if src.stem.lower().endswith('.tex'):
                data=src.read_bytes();ref=resource_pair(self,p)
                require(ref,'没有可替换的独立贴图')
                texture_job(data,reference=ref)
                items={'.Tex':native(data)}
            else:items=model_swap(self.content,src,tex)
            if len(arg)>2:
                actual=[hashlib.sha256(unpack(items.get('',self.content))).hexdigest(),hashlib.sha256(unpack(items['.Tex'])).hexdigest() if '.Tex' in items else None]
                require(arg[2]==actual,'文件已变化，请重新选择文件进行预览。')
            self.commit({p.with_name(p.stem+k+'.sbfres'):v for k,v in items.items()})
            if '' in items:self.content=items['']
            return
        if op=='graph' and self.mode==0:return self.dialogue.enrich(graph(self.data))
        if op=='part':
            require(arg in self.keys,'请选择包内资源')
            a=archive(self.content)
            self.key=arg
            self.data=bytes(a.get_file(arg).data)
        if op in ('event','tile'):
            if op=='event':
                data=edit_flow(self.data,self.rows[arg[0]][0],arg[1])
            else:
                data=base64.b64decode(arg,validate=True)
                require(len(data)==131072,'图块数据不完整')
            self.content=replace(self.content,self.key,data)
            self.commit({p:self.content})
            self.data=data
        if self.mode==0:
            self.rows=list(fields(read_flow(self.data)))
            return [[name,k,type(v).__name__,str(v)] for _,(name,k,v) in self.rows]
        require(len(self.data)==131072,'仅支持 256 × 256 的高度图')
        return base64.b64encode(self.data).decode()

if __name__=='__main__':
    w=Workspace()
    for line in sys.stdin.buffer:
        try:
            op,arg=json.loads(line)
            result=dict(data=w.call(op,arg),files=[p.as_posix() for p in w.changes],undo=bool(w.undo))
        except Exception as e:
            result=dict(error=str(e) or type(e).__name__)
        print(json.dumps(result,ensure_ascii=True,allow_nan=False),flush=True)


