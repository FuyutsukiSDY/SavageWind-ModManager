"""Conservative multi-way merge for loose Switch resources."""
import hashlib, io, json, struct
from pathlib import Path
import oead, evfl

def check(ok,reason):
    if not ok:raise ValueError(reason)

def sha(b):return hashlib.sha256(b).hexdigest()

def raw(b):
    if b[:4]!=b'Yaz0':return b
    check(len(b)>16 and int.from_bytes(b[4:8],'big')<=32*1024**2,'解压体积超限')
    return bytes(oead.yaz0.decompress(b))

def byml(data):
    doc=oead.byml.from_binary(data)
    leaves={}
    def walk(v,path,depth):
        check(depth<=24 and len(leaves)<200000,'结构过大')
        if isinstance(v,oead.byml.Hash):
            for k,child in v.items():walk(child,path+(k,),depth+1)
        elif isinstance(v,oead.byml.Array):
            for i,child in enumerate(v):walk(child,path+(i,),depth+1)
        else:
            # oead scalar wrappers alias the document and change when reset in place.
            leaves[path]=type(v)(v.v) if hasattr(v,'v') else v
    walk(doc,(),0)
    def save(changes):
        for path,v in changes.items():
            parent=doc
            for k in path[:-1]:parent=parent[k]
            parent[path[-1]]=v
        return bytes(oead.byml.to_binary(doc,False,int.from_bytes(data[2:4],'little')))
    return leaves,save

def event(data):
    f=evfl.EventFlow();f.read(data)
    check(f.flowchart is not None,'不支持时间轴')
    leaves={};targets={}
    for e in f.flowchart.events:
        p=getattr(e.data,'params',None)
        if p:
            for name,val in p.data.items():
                if type(val) in (int,float,bool,str):
                    k=(e.name,'参数',name)
                    leaves[k]=val;targets[k]=p.data
        if hasattr(e.data,'entry_point_name'):
            k=(e.name,'入口')
            leaves[k]=e.data.entry_point_name;targets[k]=e.data
    def save(changes):
        for k,v in changes.items():
            if len(k)==2:targets[k].entry_point_name=v
            else:targets[k][k[-1]]=v
        buf=io.BytesIO();check(f.write(buf),'事件写入失败')
        return buf.getvalue()
    return leaves,save

def aamp(data):
    doc=oead.aamp.ParameterIO.from_binary(data)
    names=oead.aamp.get_default_name_table()
    leaves={};targets={}
    def walk(node,path):
        for n,obj in node.objects.items():
            for i,(key,param) in enumerate(obj.params.items()):
                if type(param.v) in (int,bool,float,str):
                    k=path+(n.hash,names.get_name(key.hash,i,n.hash) or key.hash)
                    leaves[k]=param.v;targets[k]=param
        for n,child in node.lists.items():walk(child,path+(n.hash,))
    walk(doc,())
    def save(changes):
        for k,v in changes.items():targets[k].v=oead.S32(v) if type(v) is int else v
        return bytes(doc.to_binary())
    return leaves,save

class Merger:
    def __init__(self,job):
        self.job=job
        self.questions=[]
        self.count=0
        self.remaining=128*1024**2
        self.resolved=0
    def select(self,field,values):
        self.count+=1
        v=values[0][1]
        if all(value==v for i,value in values):return v
        check(len(self.questions)<100,'争议字段超过 100 处，请使用专用合并包')
        token=sha(json.dumps([self.job['id'],field],ensure_ascii=True).encode())
        labels=[self.job['names'][i]+'   ·   '+repr(value)[:100] for i,value in values]
        idx=self.job['choices'].get(token,-1)
        if not isinstance(idx,int) or not 0<=idx<len(values):idx=-1
        self.questions.append(dict(id=token,path=self.job['key'],field=' / '.join(map(str,field)),labels=labels,selected=idx))
        if idx>=0:self.resolved+=1
        return values[max(0,idx)][1]
    def merge(self,parts,path,depth=0):
        check(depth<=3,'嵌套层数过多')
        base=parts[0]
        changed={b for b in parts[1:] if b!=base}
        if not changed:return base
        if len(changed)==1:return next(iter(changed))
        data=[raw(b) for b in parts]
        self.remaining-=sum(map(len,data))
        check(self.remaining>=0,'超过单项合并预算')
        b=data[0]
        check(all(v[:2]==b[:2] for v in data) or str((path or ('',))[-1]).endswith('.hght'),'格式不一致')
        if b[:4]==b'SARC':
            arcs=[oead.Sarc(v) for v in data]
            members=[{f.name:bytes(f.data) for f in a.get_files()} for a in arcs]
            check(all(m.keys()==members[0].keys() for m in members),'包内成员有增删')
            writer=oead.SarcWriter.from_sarc(arcs[0])
            expected={}
            for name in members[0]:
                vs=[m[name] for m in members]
                expected[name]=self.merge(vs,path+(name,),depth+1)
                if expected[name]!=vs[0]:writer.files[name]=expected[name]
            out=bytes(writer.write()[1])
            test=oead.Sarc(out)
            check({f.name:bytes(f.data) for f in test.get_files()}==expected,'包内回读失败')
        elif str((path or ('',))[-1]).endswith('.hght'):
            check(all(len(v)==131072 for v in data),'高度图尺寸不符')
            vals=[struct.unpack('<65536H',v) for v in data]
            grid=list(vals[0])
            for k,row in enumerate(zip(*vals)):
                changes=[(i,v) for i,v in enumerate(row[1:]) if v!=row[0]]
                if changes:grid[k]=self.select(path+('X=%d Z=%d'%(k%256,k//256),),changes)
            out=struct.pack('<65536H',*grid)
        else:
            parse=byml if b[:2]==b'YB' else event if b[:8]==b'BFEVFL\0\0' else aamp if b[:4]==b'AAMP' else None
            check(parse is not None,'同一成员无法安全合并：'+str((path or ('',))[-1]))
            original,save=parse(b)
            canonical=save({})
            fields={}
            for i,v in enumerate(data[1:]):
                if v==b:continue
                other,reset=parse(v)
                check(original.keys()==other.keys(),'字段或节点有增删')
                diff={}
                for k,x in other.items():
                    check(type(x)==type(original[k]),'字段类型不同')
                    if x!=original[k]:
                        check(k and k[-1] not in ('HashId','name','UnitConfigName','DestUnitHashId'),'对象标识或顺序变化')
                        diff[k]=x
                        fields.setdefault(k,[]).append((i,x))
                check(reset({k:original[k] for k in diff})==canonical,'包含不支持的结构或连线修改')
            selected={k:self.select(path+k,values) for k,values in fields.items()}
            out=save(selected)
            readback,reset=parse(out)
            check(readback==(original|selected),'字段回读失败')
            check(reset({k:original[k] for k in selected})==canonical,'非目标内容发生变化')
        check(len(out)<=max(map(len,data))+64,'合并后资源增大，请先核对资源额度')
        return bytes(oead.yaz0.compress(out)) if base.startswith(b'Yaz0') else out
    def run(self):
        j=self.job
        data=[Path(p).read_bytes() for p in j['inputs']]
        check([sha(v) for v in data]==j['hashes'],'检查期间文件发生变化')
        result=self.merge(data,())
        done=len(self.questions)==self.resolved
        if done:Path(j['output']).write_bytes(result)
        return dict(ok=done,questions=self.questions,count=self.count,resolved=self.resolved)

def process(jobs):
    result=[]
    for job in jobs:
        try:result.append(Merger(job).run())
        except Exception as e:result.append(dict(ok=False,reason=str(e)[:180] or type(e).__name__))
    return result



