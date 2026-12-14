"""Apply capacity and preserve selected base resources after overlay merges."""
import io, sys, json, re
from pathlib import Path
import oead
from rstb import ResourceSizeTable
from difficulty_fix import raw, packed, write_actors
DATA='GameData/gamedata.ssarc'
EVENT='Event/EventInfo.product.sbyml'
def archive(src,changes):
    a=oead.Sarc(raw(src))
    writer=oead.SarcWriter.from_sarc(a)
    for k,v in changes.items():writer.files[k]=v
    b=bytes(writer.write()[1])
    check=oead.Sarc(b)
    for f in a.get_files():
        if bytes(check.get_file(f.name).data)!=changes.get(f.name,bytes(f.data)):raise ValueError(f.name)
    return packed(b) if src[:4]==b'Yaz0' else b
def resize(src,k,verify=False):
    sizes={n:1024 for n in ('PorchItem','PorchItem_Value1','PorchItem_EquipFlag')}
    sizes.update({'Porch'+kind+'_'+attr+'Sp':k for kind in ('Sword','Bow','Shield') for attr in ('Flag','Value')})
    caps={kind+'PorchStockNum' for kind in ('Weapon','Bow','Shield')}
    missing=set(sizes)|caps
    changes={}
    for f in oead.Sarc(raw(src)).get_files():
        if not re.search(r'/(?:s32|(?:bool|s32|string64)_array)_data_\d+\.bgdata$',f.name):continue
        doc=oead.byml.from_binary(bytes(f.data))
        changed=False
        for rows in doc.values():
            for v in rows:
                n=v['DataName']
                if n not in sizes and n not in caps:continue
                if n not in missing:raise ValueError('重复字段 '+n)
                missing.remove(n)
                if n in caps:
                    if int(v['MaxValue'])!=k:
                        if verify:raise ValueError(n)
                        v['MaxValue']=oead.S32(k)
                        changed=True
                else:
                    vs=v['InitValue'][0]['Values']
                    if len(vs)>sizes[n] or (verify and len(vs)!=sizes[n]):raise ValueError('容量不兼容 '+n)
                    while len(vs)<sizes[n]:
                        vs.append('' if n=='PorchItem' else oead.S32(0))
                        changed=True
        if changed:changes[f.name]=oead.byml.to_binary(doc,False,2)
    if missing:raise ValueError('缺少字段 '+str(missing))
    if not changes:return src
    out=archive(src,changes)
    resize(out,k,True)
    return out
def protect_actors(base,current,out,t):
    def rows(p):
        d=oead.byml.from_binary(raw(p.read_bytes()))
        a={int(h)&0xffffffff:v for h,v in zip(d['Hashes'],d['Actors'])}
        if len(a)!=len(d['Actors']) or len(a)!=len(d['Hashes']):raise ValueError('角色表索引错误')
        return d,a
    _,old=rows(base)
    doc,cur=rows(current)
    changed=False
    for key,actor in old.items():
        if key not in cur:
            cur[key]=actor
            changed=True
        elif actor.get('name')!=cur[key].get('name'):
            raise ValueError('角色表哈希冲突 '+str(actor.get('name')))
        elif int(actor.get('instSize',0))>int(cur[key].get('instSize',0)):
            cur[key]['instSize']=actor['instSize']
            changed=True
    size=len(raw(current.read_bytes()))
    if changed:
        keys=sorted(cur)
        doc['Hashes']=oead.byml.Array([oead.U32(i) for i in keys])
        doc['Actors']=oead.byml.Array([cur[i] for i in keys])
        dest=out/current.name
        size=write_actors(dest,doc)
        _,check=rows(dest)
        if any(int(check[i].get('instSize',0))<int(a.get('instSize',0)) for i,a in old.items()):raise ValueError('角色表回读校验失败')
    path='Actor/ActorInfo.product.byml'
    t.set_size(path,max(t.get_size(path),size+4096))
def reconcile(boot,table,base_boot,base_table,out,k,*actors):
    out.mkdir(exist_ok=True)
    src=boot.read_bytes()
    a=oead.Sarc(src)
    changes={}
    if base_boot!=boot:
        ref=oead.Sarc(base_boot.read_bytes())
        for f in ref.get_files():
            if not a.get_file(f.name):changes[f.name]=bytes(f.data)
        if ref.get_file(EVENT) and a.get_file(EVENT):
            old,cur=[oead.byml.from_binary(raw(bytes(x.get_file(EVENT).data))) for x in (ref,a)]
            lost=set(old.keys())-set(cur.keys())
            if lost:
                for n in lost:cur[n]=old[n]
                changes[EVENT]=packed(oead.byml.to_binary(cur,False,2))
    data=changes.get(DATA) or bytes(a.get_file(DATA).data)
    if k:changes[DATA]=resize(data,k)
    if changes:src=archive(src,changes)
    (out/boot.name).write_bytes(src)
    t=ResourceSizeTable(raw(table.read_bytes()),False)
    if table!=base_table:
        ref=ResourceSizeTable(raw(base_table.read_bytes()),False)
        for dst,old in [(t.crc32_map,ref.crc32_map),(t.name_map,ref.name_map)]:
            for key,v in old.items():dst[key]=max(dst.get(key,0),v)
    for name,minimum in [(DATA,6553600 if k else 0),(EVENT,0)]:
        v=oead.Sarc(src).get_file(name)
        if v:
            path=name.replace('.ssarc','.sarc').replace('.sbyml','.byml')
            t.set_size(path,max(t.get_size(path),minimum,len(raw(bytes(v.data)))+4096))
    if actors:protect_actors(*actors,out,t)
    buf=io.BytesIO()
    t.write(buf,False)
    dest=out/table.name
    dest.write_bytes(packed(buf.getvalue()))
    check=ResourceSizeTable(raw(dest.read_bytes()),False)
    if t.crc32_map!=check.crc32_map or t.name_map!=check.name_map:raise ValueError('资源表回读失败')
if __name__=='__main__':
    if sys.argv[1]=='--three':
        import three_tables
        three_tables.build(sys.argv[2]);sys.exit(0)
    if sys.argv[1]=='--blue':
        import blue_tables
        blue_tables.main(sys.argv[2]);sys.exit(0)
    if sys.argv[1]=='--fixed':
        import fixed_tables
        fixed_tables.main(sys.argv[2]);sys.exit(0)
    reconcile(*map(Path,sys.argv[1:6]),int(sys.argv[6]),*map(Path,sys.argv[7:]))
