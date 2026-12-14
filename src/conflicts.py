"""Read-only diagnostics shared by the installer and the resource reader."""
from pathlib import Path
import hashlib, json, subprocess
from collections import Counter

def resources(folder,validate):
    rows={}
    for p in (folder/'extracted').rglob('*'):
        if p.is_file():
            key=p.relative_to(folder).as_posix()
            rows[key]=validate(folder,key)
    if not rows:raise ValueError(folder.name+' 缺少 extracted 文件夹或目录为空')
    manifest=folder/'remove.json'
    if manifest.exists():
        if manifest.is_symlink():raise ValueError('删除清单不能为链接')
        keys=json.loads(manifest.read_text('utf-8-sig'))
        if not isinstance(keys,(dict,list)):raise ValueError('删除清单格式错误')
        for key in keys:
            validate(folder,key)
            rows[key]=None
    return rows

def classify(key,p,other,q,hash_file):
    if key!=other:return '路径大小写不同'
    if p is None or q is None:return '重复删除' if p is q else '删除与写入冲突'
    if p.stat().st_size==q.stat().st_size and hash_file(p)==hash_file(q):return '内容相同'
    return '整文件冲突'

SAFE=('内容相同','重复删除')
def collision(kind,key,a,b):
    return kind+'  '+key+'  ｜  '+a+' ↔ '+b

def analyze(home,old,groups,mark):
    counts=Counter()
    lines=[];same=[];jobs=[];pairs=Counter()
    def digest(p):
        with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
    # Compare with the first writer. Any mismatch blocks the whole group.
    for records in groups.values():
        if len(records)<2:continue
        a,key,p=records[0]
        blocked=False
        for b,other,q in records[1:]:
            kind=classify(key,p,other,q,digest)
            counts[kind]+=1
            desc=collision(kind,key,a,b)
            if kind in SAFE:
                same.append(desc)
                continue
            blocked=True
            pairs[a,b]+=1
            if p is None or q is None:
                desc+='  ｜  '+(a if p is None else b)+' 要删除此文件'
            if key!=other:desc+='  ｜  '+other
            if kind=='整文件冲突' and len(jobs)<32 and key.lower().endswith(('.sbeventpack','.sbyml','.byml','.smubin','.sstera','.sbactorpack','.pack','.ssarc','.sarc','.sblarc','.bgparamlist','.bshop','.bdrop','.brecipe')):
                stock=home/'original'/key if key in old.get('live',{}) else home.parent/key
                if key in old.get('live',{}):
                    expected=old.get('original',{}).get(key)
                    if not expected or not stock.is_file() or digest(stock)!=expected:stock=None
                jobs.append((len(lines),[str(p),str(q),str(stock) if stock and stock.is_file() else None]))
            lines.append(desc)
        if blocked:mark([n for n,_,_ in records],'red')
    if jobs:
        try:
            proc=subprocess.run([home/'ModStudio.exe'],input=(json.dumps(['compare',[j[1] for j in jobs]])+'\n').encode(),capture_output=True,timeout=60,creationflags=subprocess.CREATE_NO_WINDOW,check=True)
            details=json.loads(proc.stdout)['data']
            for (idx,_),detail in zip(jobs,details):
                lines[idx]+='\n    '+detail
        except Exception:
            lines.insert(0,'包内分析未完成，以下仍按整文件冲突处理。')
    summary=[]
    if counts:
        summary.append('普通模组  ·  '+'    '.join(k+' '+str(v) for k,v in counts.items()))
    if lines:
        summary.append('阻止应用  ·  普通模组不会按顺序覆盖。有可选字段时请先选择取值，否则需二选一或使用合并包。')
        summary.extend('%s ↔ %s  ·  %d 项'%(a,b,count) for (a,b),count in pairs.most_common(30))
    if same:summary.append('相同文件与重复删除只执行一次，不会覆盖不同内容。')
    if jobs:summary.append('包内抽查最多 32 对，每项列出最多 3 个示例。数值按左包 → 右包展示。未标注双方改动时仅表示文件有差异。')
    summary.extend(lines[:300]+same[:20])
    if len(lines)>300 or len(same)>20:summary.append('详情仅列前 300 项冲突和 20 项相同内容。')
    return summary

def compare_files(paths):
    import oead, evfl, struct
    selected=set()
    limit=32*1024*1024
    def raw(b):
        if b[:4]==b'Yaz0':
            if len(b)<16 or int.from_bytes(b[4:8],'big')>limit:raise ValueError('解压体积超限')
            return bytes(oead.yaz0.decompress(b))
        return b
    def read(p):
        if not p:return None
        src=Path(p)
        if src.stat().st_size>limit:raise ValueError('文件过大')
        return raw(src.read_bytes())
    def values(b,key):
        if b[:8]==b'BFEVFL\0\0':
            flow=evfl.EventFlow();flow.read(b)
            for e in flow.flowchart.events:
                params=getattr(e.data,'params',None)
                if params:
                    for k,v in params.data.items():
                        if type(v) in (str,float,int,bool):yield e.name+'/'+k,repr(v)
                if hasattr(e.data,'entry_point_name'):yield e.name+'/入口',repr(e.data.entry_point_name)
        elif b[:4]==b'AAMP':
            table=oead.aamp.get_default_name_table()
            def label(n,i,parent):
                return table.get_name(n.hash,i,parent) or str(n.hash)
            def visit(node,prefix,parent):
                for i,(name,obj) in enumerate(node.objects.items()):
                    path=prefix+'/'+label(name,i,parent)
                    for j,(k,param) in enumerate(obj.params.items()):
                        v=param.v
                        if hasattr(v,'x'):v=tuple(getattr(v,c) for c in 'xyzw' if hasattr(v,c))
                        if hasattr(v,'r'):v=tuple(getattr(v,c) for c in 'rgba')
                        if ' object at 0x' not in str(v):
                            yield path+'/'+label(k,j,name.hash),str(v)
                for i,(n,child) in enumerate(node.lists.items()):
                    yield from visit(child,prefix+'/'+label(n,i,parent),n.hash)
            yield from visit(oead.aamp.ParameterIO.from_binary(b),'',0)
        elif b[:2] in (b'YB',b'BY'):
            doc=oead.byml.from_binary(b)
            def walk(x,path,level):
                if level>24:raise ValueError('层次过深')
                if isinstance(x,oead.byml.Hash):
                    for k,v in x.items():yield from walk(v,path+'/'+k,level+1)
                elif isinstance(x,oead.byml.Array):
                    for i,v in enumerate(x):
                        tag=str(i)
                        if isinstance(v,oead.byml.Hash):
                            if 'HashId' in v:tag='HashId='+str(int(v['HashId']))
                            elif path=='/Actors' and 'name' in v:tag='name='+str(v['name'])
                        yield from walk(v,path+'['+tag+']',level+1)
                elif isinstance(x,(bytes,bytearray)):yield path,hashlib.sha256(x).hexdigest()
                else:yield path,type(x).__name__+' '+str(x)
            if key.endswith('ActorInfo.product.sbyml') and 'Actors' in doc:
                for actor in doc['Actors']:
                    if actor['name'] in selected:
                        yield from walk(actor,'Actor/'+actor['name'],0)
            else:yield from walk(doc,'',0)
    def flatten(b,key):
        out={}
        for name,v in values(b,key):
            if name in out or len(out)>480000:raise ValueError('无法唯一定位字段或字段过多 '+str(len(out))+' '+name)
            out[name]=v
        return out
    def delta(a,b,c,key,level=0):
        a,b=raw(a),raw(b)
        c=raw(c) if c else None
        if a==b:return '解压内容一致，封装不同'
        if a[:4]==b'SARC' and b[:4]==b'SARC':
            def members(blob):
                arc=oead.Sarc(blob)
                return {f.name:bytes(f.data) for f in arc.get_files()}
            x,y=members(a),members(b)
            z=members(c) if c and c[:4]==b'SARC' else None
            names=sorted(k for k in x.keys()|y.keys() if x.get(k)!=y.get(k))
            if not names:return '成员内容一致，封装不同'
            shared=[k for k in names if z is not None and x.get(k)!=z.get(k) and y.get(k)!=z.get(k)]
            text='包内差异 %d 项'%len(names)
            if z is not None:text+='，相对本机基准双方改动不同的成员 %d 项'%len(shared)
            samples=(shared or names)[:3]
            text+='  ·  '+'、'.join(samples)
            if level<2:
                k=next((k for k in samples if k in x and k in y),None)
                if k:
                    try:text+='\n    '+k+'  ·  '+delta(x[k],y[k],z.get(k) if z else None,k,level+1)
                    except Exception:text+='（内部数据暂不可读）'
            return text
        if key.endswith('.hght') and len(a)==len(b)==131072:
            x,y=struct.unpack('<65536H',a),struct.unpack('<65536H',b)
            points=[i for i in range(len(x)) if x[i]!=y[i]]
            text='高度差异 %d 点'%len(points)
            if c and len(c)==len(a):
                z=struct.unpack('<65536H',c)
                overlap=[i for i in points if x[i]!=z[i] and y[i]!=z[i]]
                text+='，双方改动不同的点 %d 个'%len(overlap)
                points=overlap or points
            i=points[0]
            return text+'  ·  (%d, %d) %d → %d'%(i%256,i//256,x[i],y[i])
        if key.endswith('ActorInfo.product.sbyml'):
            def actors(data):
                doc=oead.byml.from_binary(data)
                return {item['name']:item for item in doc['Actors']}
            left,right=actors(a),actors(b)
            selected.update(k for k in left.keys()|right.keys() if left.get(k)!=right.get(k))
        x,y=flatten(a,key),flatten(b,key)
        if not x and not y:return '二进制内容不同，未解析字段'
        keys=sorted(k for k in x.keys()|y.keys() if x.get(k)!=y.get(k))
        if not keys:return '已读字段相同，其他内容不同'
        text='可读字段差异 %d 处'%len(keys)
        if c:
            z=flatten(c,key)
            if z:
                conflict=[k for k in keys if x.get(k)!=z.get(k) and y.get(k)!=z.get(k)]
                text+='，双方改动不同的字段 %d 处'%len(conflict)
                keys=conflict or keys
        return text+'\n    '+'\n    '.join(k[:155]+'  '+x.get(k,'缺失')[:70]+' → '+y.get(k,'缺失')[:70] for k in keys[:3])
    try:
        a,b,base=paths
        try:c=read(base)
        except Exception:c=None
        return delta(read(a),read(b),c,a)
    except Exception as e:return '未能细分，按整文件处理  ·  '+str(e)[:80]

def verified_studio_overlay(records,digest):
    # Only one unchanged parent and one exact studio output, in either list order.
    if len(records)!=2:return None
    import re
    key=records[0][1]
    if key!='extracted/romfs/Pack/Bootup.pack' and not re.fullmatch(r'extracted/(?:romfs|aoc1)/(?:Actor/Pack/(?:Enemy|Armor|Weapon)_[A-Za-z0-9_]+[.]sbactorpack|Actor/ActorInfo[.]product[.]sbyml|Map/MainField/([A-J]-[1-8])/\1_Dynamic[.]smubin|System/Resource/ResourceSizeTable[.]product[.]srsizetable)',key):return None
    if any(k!=key or p is None for n,k,p in records):return None
    for (_,_,edited),(_,_,parent) in (records,records[::-1]):
        if edited.parts[-len(Path(key).parts):]!=Path(key).parts:continue
        stamp=edited.parents[len(Path(key).parts)-1]/'studio-overlay.json'
        try:
            if stamp.is_symlink() or not stamp.is_file() or stamp.stat().st_size>1024*1024:continue
            proof=json.loads(stamp.read_bytes())
            if isinstance(proof,dict) and key in proof and proof[key]==[digest(parent),digest(edited)]:return edited
        except (OSError,ValueError,UnicodeError):pass
    return None

def prepare(home,old,groups,scratch,receipts=None,full=False):
    """Build into scratch only, from original files, never an active overlay."""
    jobs=[];merged={};questions=[];notes=[]
    pref=home/'merge-choices.json'
    choices=json.loads(pref.read_text('utf-8-sig')) if pref.is_file() else {}
    def digest(p):
        with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
    worker=None
    attempted=0
    for records in groups.values():
        if len(records)<2:continue
        key=records[0][1]
        exact=verified_studio_overlay(records,digest)
        if exact:
            merged[key]=exact
            notes.append('已核对制作补丁来源  '+key)
            continue
        if not key.lower().endswith(('.smubin','.sbyml','.byml','.sbeventpack','.sstera','.sbactorpack','.bgparamlist','.bshop','.bdrop','.brecipe')):continue
        if any(k!=key or p is None for n,k,p in records):continue
        baseline=home/'original'/key if key in old['live'] else home.parent/key
        if not baseline.is_file():continue
        files=[baseline]+[p for _,_,p in records]
        if len(files)>12 or sum(p.stat().st_size for p in files)>64*1024**2:continue
        hashes=[digest(p) for p in files]
        if len(set(hashes[1:]))<2:continue
        if key in old['live'] and hashes[0]!=old['original'].get(key):continue
        names=[n for n,_,_ in records]
        uid=hashlib.sha256(json.dumps([key,hashes,names]).encode()).hexdigest()
        if attempted>=64:break
        attempted+=1
        if worker is None:worker=digest(home/'ModStudio.exe') if (home/'ModStudio.exe').is_file() else ''
        selection=choices.get(uid,{})
        signature=hashlib.sha256(json.dumps([uid,selection,worker],sort_keys=True).encode()).hexdigest()
        dest=scratch/('auto-'+uid+baseline.suffix)
        previous=old.get('verified_merges',{}).get(key)
        if receipts is not None and not full and worker and previous==[signature,old['live'].get(key)] and old['live'].get(key):
            from engine import path
            import shutil
            current=path(home.parent,key)
            if current.is_file() and digest(current)==previous[1]:
                shutil.copyfile(current,dest)
                if digest(dest)==previous[1]:
                    merged[key]=dest;receipts[key]=[signature,previous[1],1]
                    continue
                dest.unlink()
        jobs.append(dict(key=key,names=names,id=uid,hashes=hashes,inputs=list(map(str,files)),output=str(dest),choices=selection,signature=signature))
    if jobs:
        try:
            p=subprocess.run([home/'ModStudio.exe'],input=(json.dumps(['merge',jobs])+'\n').encode(),capture_output=True,timeout=100,creationflags=subprocess.CREATE_NO_WINDOW,check=True)
            results=json.loads(p.stdout)['data']
        except Exception:
            return {},[],['智能合并未完成，保留原有冲突限制。']
        for j,r in zip(jobs,results):
            k=j['key']
            if r.get('questions'):
                questions.extend(dict(q,group=j['id']) for q in r['questions'])
            if r['ok'] and Path(j['output']).is_file():
                merged[k]=Path(j['output'])
                if receipts is not None:receipts[k]=[j['signature'],digest(merged[k]),0]
                notes.append('智能合并通过  '+k+'  ｜  '+' + '.join(j['names'])+'  ·  已指定取值 '+str(r['resolved'])+' 处')
            else:notes.append('暂未合并  '+k+'  ｜  '+r.get('reason','请在预检详情选择要保留的值'))
    return merged,questions,notes


