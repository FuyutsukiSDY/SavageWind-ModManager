"""Reconcile bundled difficulty overlays against the selected mod's actual resources."""
import sys,io,json,struct
from pathlib import Path
import oead
from rstb import ResourceSizeTable

ACTOR='romfs/Actor/ActorInfo.product.sbyml'
TABLE='romfs/System/Resource/ResourceSizeTable.product.srsizetable'
def raw(data):
    return bytes(oead.yaz0.decompress(data)) if data[:4]==b'Yaz0' else data
def packed(data):
    plain=bytes(data)
    for level in (7,5,1):
        compressed=bytes(oead.yaz0.compress(plain,level=level))
        try:
            if raw(compressed)==plain:return compressed
        except (ValueError,RuntimeError):pass
    raise ValueError('资源压缩回读不一致，已停止切换')
def write_actors(dest,doc):
    if 'Hashes' not in doc or 'Actors' not in doc or len(doc['Hashes'])!=len(doc['Actors']):
        raise ValueError('角色表缺少索引或记录')
    for attempt in range(2):
        binary=bytes(oead.byml.to_binary(doc,False))
        try:
            if oead.byml.from_binary(binary)!=doc:continue
            encoded=packed(binary)
            dest.write_bytes(encoded)
            data=dest.read_bytes()
            if data==encoded and raw(data)==binary and load(dest)==doc:return len(binary)
        except (ValueError,KeyError,RuntimeError):pass
    raise ValueError('角色表完整性校验失败，已停止切换')
def load(path):
    return oead.byml.from_binary(raw(path.read_bytes()))
def reconcile(base,files,out,large_trial=False):
    out.mkdir(exist_ok=True)
    table=ResourceSizeTable(raw((base/TABLE).read_bytes()),False)
    donor=ResourceSizeTable(raw(files[TABLE].read_bytes()),False)
    stats=dict(restored=0,skipped=0,expanded=0)
    if ACTOR in files:
        ref=load(base/ACTOR)
        current=load(files[ACTOR])
        def rows(obj):
            if 'Hashes' not in obj or 'Actors' not in obj or len(obj['Hashes'])!=len(obj['Actors']):raise ValueError('角色表索引不完整')
            return {int(k)&0xffffffff:v for k,v in zip(obj['Hashes'],obj['Actors'])}
        originals=rows(ref)
        merged=rows(current)
        # The large sword trials carry unrelated records from a different
        # mod's actor database. Keep supplied packs and placed map actors.
        packs={Path(n).stem for n in files if n.endswith('.sbactorpack')}
        placed=set()
        if large_trial:
            for path,unit in files.items():
                if path.endswith('.smubin'):
                    doc=load(unit)
                    placed.update(o.get('UnitConfigName') for o in doc.get('Objs',[]))
        for k,actor in list(merged.items()):
            if not actor.get('name'):
                if k in originals:merged[k]=originals[k]
                else:del merged[k]
                stats['skipped']+=1
            elif k not in originals and large_trial:
                name=actor['name']
                if name not in packs and name not in placed and not (base/'romfs/Actor/Pack'/(name+'.sbactorpack')).is_file():
                    del merged[k]
                    stats['skipped']+=1
            elif k in originals:
                prev=originals[k]
                if int(prev.get('instSize',0))>int(actor.get('instSize',0)):
                    actor['instSize']=prev['instSize']
                    stats['restored']+=1
        for k,v in originals.items():
            if k not in merged:merged[k]=v
        if stats['skipped'] or stats['restored'] or len(merged)!=len(current['Actors']):
            keys=sorted(merged)
            expected={k:(a.get('name'),int(a.get('instSize',0))) for k,a in merged.items()}
            current['Hashes']=oead.byml.Array([oead.U32(k) for k in keys])
            current['Actors']=oead.byml.Array([merged[k] for k in keys])
            dest=out/Path(ACTOR).name
            write_actors(dest,current)
            check=load(dest)
            if {k:(a.get('name'),int(a.get('instSize',0))) for k,a in rows(check).items()}!=expected:raise ValueError('角色表回读校验失败')
            files[ACTOR]=dest
    def grow(name,size,margin=512):
        before=table.get_size(name)
        if not before:return
        if before>=size+256:return
        after=max(before,size+margin)
        if after>before:
            table.set_size(name,after)
            stats['expanded']+=1
    def inspect(name,data,actor=False):
        filename=name.replace('.sbyml','.byml').replace('.ssarc','.sarc').replace('.smubin','.mubin').replace('.sbactorpack','.bactorpack').replace('.sbfres','.bfres').replace('.sbeventpack','.beventpack')
        if filename.startswith('Aoc/0010/'):filename=filename[9:]
        size=struct.unpack_from('>I',data,4)[0] if data[:4]==b'Yaz0' else len(data)
        for candidate in (filename,'Aoc/0010/'+filename):
            prior=table.get_size(candidate)
            if actor and donor.get_size(candidate)>prior:
                table.set_size(candidate,donor.get_size(candidate))
                stats['expanded']+=1
            elif prior:
                grow(candidate,size,4096 if filename=='Actor/ActorInfo.product.byml' else 512)
            elif donor.get_size(candidate) and not filename.endswith('.pack'):
                table.set_size(candidate,max(size+512,donor.get_size(candidate)))
        if name.endswith(('.pack','.sbactorpack','.sbeventpack')):
            for item in oead.Sarc(raw(data)).get_files():
                if item.name:inspect(item.name,bytes(item.data),name.endswith(".sbactorpack"))
    for name,path in files.items():
        if name!=TABLE:inspect(name.split('/',1)[1],path.read_bytes())
    buf=io.BytesIO()
    table.write(buf,False)
    dest=out/Path(TABLE).name
    dest.write_bytes(packed(buf.getvalue()))
    check=ResourceSizeTable(raw(dest.read_bytes()),False)
    if check.crc32_map!=table.crc32_map or check.name_map!=table.name_map:raise ValueError('资源表回读校验失败')
    (out/'stats.json').write_text(json.dumps(stats),'utf8')
    return stats
if __name__=='__main__':
    base,plan,out=map(Path,sys.argv[1:4])
    reconcile(base,{k:Path(v) for k,v in json.loads(plan.read_bytes()).items()},out,bool({'sword09','sword12'} & set(sys.argv[4:])))
