from pathlib import Path
import sys,json,zipfile,io,zlib
import oead as o
from rstb import ResourceSizeTable
from three_msg import raw,pack,sarc_edit,message

def arc(data):
    return {f.name:bytes(f.data) for f in o.Sarc(raw(data)).get_files()}

def merge_params(dst, changed, vanilla):
    for field,value in changed.params.items():
        if field not in vanilla.params or value!=vanilla.params[field] or field not in dst.params:
            dst.params[field]=value

def merge_lists(dst,changed,vanilla):
    for field,obj in changed.objects.items():
        if field not in dst.objects:dst.objects[field]=obj
        else:merge_params(dst.objects[field],obj,vanilla.objects[field] if field in vanilla.objects else o.aamp.ParameterObject())
    for field,row in changed.lists.items():
        if field not in dst.lists:dst.lists[field]=row
        else:merge_lists(dst.lists[field],row,vanilla.lists[field] if field in vanilla.lists else o.aamp.ParameterList())

def merge_shop(dst,src):
    header=src.objects['Header'].params
    target=dst.objects['Header'].params
    groups=[str(target[f'Table{i:02}'].v) for i in range(1,int(target['TableNum'].v)+1)]
    for j in range(1,int(header['TableNum'].v)+1):
        group=str(header[f'Table{j:02}'].v)
        if group not in groups:
            groups.append(group);target[f'Table{len(groups):02}']=header[f'Table{j:02}']
        if group not in dst.objects:
            dst.objects[group]=src.objects[group];continue
        d=dst.objects[group].params;s=src.objects[group].params
        count=int(d['ColumnNum'].v)
        rows={str(d[f'ItemName{i:03}'].v):i for i in range(1,count+1)}
        for j2 in range(1,int(s['ColumnNum'].v)+1):
            name=str(s[f'ItemName{j2:03}'].v)
            if name not in rows:
                count+=1;rows[name]=count;d[f'ItemSort{count:03}']=o.aamp.Parameter(o.S32(count-1))
            i=rows[name]
            for field in ('ItemName','ItemNum','ItemAdjustPrice','ItemLookGetFlg','ItemAmount'):
                sk=f'{field}{j2:03}'
                if sk in s:d[f'{field}{i:03}']=s[sk]
        d['ColumnNum']=o.aamp.Parameter(o.S32(count))
    target['TableNum']=o.aamp.Parameter(o.S32(len(groups)))

def build(req):
    args=json.loads(Path(req).read_bytes());out=Path(args['out'])
    def base(k):
        p=args['base'].get(k);return Path(p).read_bytes() if p else None
    def write(k,b):
        p=out/k;p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes(b)
    key='System/Resource/ResourceSizeTable.product.srsizetable';table=ResourceSizeTable(raw(base(key)),False)
    def reserve(k,n):
        if table.get_size(k)<n:table.set_size(k,n)
    def grow(k,b,v):
        a=len(raw(b));delta=len(raw(v))-a
        if delta>0:reserve(k,max(table.get_size(k),a)+delta+4096)
    with zipfile.ZipFile(args['package']) as z:
        s=json.loads(z.read('manifest.json'))
        def blob(h):return z.read('data/'+h)
        for k,v in s['budgets'].items():reserve(k,v)
        for k,v in s['direct'].items():write(k,blob(v))
        k='Pack/TitleBG.pack';b=base(k);member='EventFlow/Demo001_0.bfevfl';ev=blob(s['cook']);before=bytes(o.Sarc(raw(b)).get_file(member).data)
        grow(member,before,ev);write(k,sarc_edit(b,{member:ev}))
        for k,members in s['packs'].items():
            b=base(k)
            if b is None:
                write(k,blob(s['fallback'][k]));continue
            current=arc(b);patched={}
            for n,params in members.items():
                mode,h,*ref=params;v=blob(h)
                if n in current and mode in ('shop','aamp'):
                    src=o.aamp.ParameterIO.from_binary(v);dst=o.aamp.ParameterIO.from_binary(current[n])
                    if mode=='shop':merge_shop(dst,src)
                    else:merge_lists(dst,src,o.aamp.ParameterIO.from_binary(blob(ref[0])))
                    v=bytes(dst.to_binary())
                if current.get(n)!=v:
                    if n in current:grow(n,current[n],v)
                    patched[n]=v
            if patched:
                v=sarc_edit(b,patched);grow(k.replace('.sb','.b'),b,v);write(k,v)
        k='Actor/ActorInfo.product.sbyml';b=base(k);d=o.byml.from_binary(raw(b))
        rows={int(h):v for h,v in zip(d['Hashes'],d['Actors'],strict=True)}
        edits=o.byml.from_binary(blob(s['actors']))
        for name,record in o.byml.from_binary(blob(s['allactors'])).items():
            h=zlib.crc32(name.encode())
            if h not in rows:rows[h]=record
            elif name in edits:
                for field,value in edits[name].items():
                    if field=='instSize' and int(rows[h].get(field,0))>int(value):continue
                    rows[h][field]=value
        keys=sorted(rows);d['Hashes']=o.byml.Array([o.U32(h) for h in keys]);d['Actors']=o.byml.Array([rows[h] for h in keys])
        v=pack(bytes(o.byml.to_binary(d,big_endian=False)),b);grow('Actor/ActorInfo.product.byml',b,v);write(k,v)
        k='Pack/Bootup_CNzh.pack';b=base(k);n='Message/Msg_CNzh.product.ssarc';inner=arc(b)[n];files=arc(inner)
        v=sarc_edit(inner,{f:message(files[f],edits) for f,edits in s['texts'].items()});grow(n.replace('.ssarc','.sarc'),inner,v);write(k,sarc_edit(b,{n:v}))
        k='Pack/Bootup.pack';b=base(k);parents=arc(b);updated={};allowed=set()
        for section,n in [('flags','GameData/gamedata.ssarc'),('save','GameData/savedataformat.ssarc')]:
            members=arc(parents[n]);known=set();tables={};targets={}
            for path,original in members.items():
                obj=o.byml.from_binary(raw(original));tables[path]=obj
                if section=='save':
                    if obj['file_list'][0]['file_name']!='game_data.sav':continue
                    lists={'save':obj['file_list'][1]}
                else:lists=obj
                for typ,vals in lists.items():
                    for row in vals:known.add(row['DataName'])
                    targets.setdefault(typ,[]).append(path)
            dirty=set()
            for name,(path,typ,h) in s[section].items():
                if name in known or (section=='save' and name not in allowed):continue
                if path not in targets.get(typ,[]):path=targets[typ][-1]
                obj=tables[path];rows=obj['file_list'][1] if section=='save' else obj[typ]
                rows.append(o.byml.from_binary(blob(h)));known.add(name);dirty.add(path)
            if section=='flags':allowed=known
            if dirty:
                updated[n]=sarc_edit(parents[n],{p:pack(bytes(o.byml.to_binary(tables[p],big_endian=False)),members[p]) for p in dirty})
                grow(n.replace('.ssarc','.sarc'),parents[n],updated[n])
        if updated:write(k,sarc_edit(b,updated))
    buf=io.BytesIO();table.write(buf,False);write(key,bytes(o.yaz0.compress(buf.getvalue())))
