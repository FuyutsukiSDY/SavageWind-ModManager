from pathlib import Path
import struct,oead,sys,json,zlib,base64,io,hashlib
from rstb import ResourceSizeTable
def raw(b):
    return bytes(oead.yaz0.decompress(b)) if b[:4]==b'Yaz0' else b
def pack(b,like):
    return bytes(oead.yaz0.compress(b)) if like[:4]==b'Yaz0' else b
def sarc_edit(b,edits):
    w=oead.SarcWriter.from_sarc(oead.Sarc(raw(b)))
    for key,value in edits.items():w.files[key]=value
    return pack(bytes(w.write()[1]),b)
def sections(b):
    if b[:8]!=b'MsgStdBn' or b[8:10]!=b'\xff\xfe':raise ValueError('未知消息格式')
    pos=32
    while pos<len(b):
        size=struct.unpack_from('<I',b,pos+4)[0]
        yield b[pos:pos+16],b[pos+16:pos+16+size]
        pos=(pos+16+size+15)&~15
def labels(data):
    groups=[]
    for i in range(struct.unpack_from('<I',data)[0]):
        count,pos=struct.unpack_from('<II',data,4+i*8);group={}
        for _ in range(count):
            n=data[pos];key=data[pos+1:pos+1+n].decode('ascii');pos+=1+n
            group[key]=struct.unpack_from('<I',data,pos)[0];pos+=4
        groups.append(group)
    return groups
def strings(data):
    n=struct.unpack_from('<I',data)[0]
    offsets=[*struct.unpack_from('<'+'I'*n,data,4),len(data)]
    return [data[a:b] for a,b in zip(offsets,offsets[1:])]
def message(b,edits):
    sec={h[:4]:d for h,d in sections(b)}
    groups=labels(sec[b'LBL1']);text=strings(sec[b'TXT2'])
    old_count=len(text)
    for name,string in edits.items():
        code=0
        for c in name.encode():code=(code*0x492+c)&0xffffffff
        group=groups[code%len(groups)]
        if name not in group:group[name]=len(text);text.append(b'')
        text[group[name]]=base64.b64decode(string)
    table=bytearray(struct.pack('<I',len(groups)));rows=bytearray()
    for group in groups:
        table.extend(struct.pack('<II',len(group),4+8*len(groups)+len(rows)))
        for k,i in group.items():rows.extend(bytes([len(k)])+k.encode()+struct.pack('<I',i))
    sec[b'LBL1']=table+rows
    offsets=bytearray(struct.pack('<I',len(text)));pos=4+4*len(text)
    for value in text:offsets.extend(struct.pack('<I',pos));pos+=len(value)
    sec[b'TXT2']=offsets+b''.join(text)
    if b'ATR1' in sec:
        count,width=struct.unpack_from('<II',sec[b'ATR1'])
        if count!=old_count or len(sec[b'ATR1'])!=8+count*width:raise ValueError('未知的 MSBT 属性布局')
        sec[b'ATR1']=struct.pack('<II',len(text),width)+sec[b'ATR1'][8:]+bytes((len(text)-count)*width)
    out=bytearray(b[:32])
    for h,_ in sections(b):
        v=sec[h[:4]];out.extend(h[:4]+struct.pack('<I',len(v))+h[8:]+v);out.extend(b'\xab'*(-len(out)%16))
    struct.pack_into('<I',out,18,len(out))
    return bytes(out)
def main(request):
    args=json.loads(Path(request).read_bytes());data=Path(args['data']);dest=Path(args['out'])
    paths={k:Path(v) for k,v in args['base'].items()}
    table_key='System/Resource/ResourceSizeTable.product.srsizetable'
    table=ResourceSizeTable(raw(paths[table_key].read_bytes()),False)
    def reserve(k,v):
        if v>table.get_size(k):table.set_size(k,v)
    for k,v in json.loads((data/'budgets.json').read_bytes()).items():reserve(k,v)
    def growth(k,b,n):
        before,after=len(raw(b)),len(raw(n))
        if after>before:reserve(k,max(table.get_size(k),before)+after-before+4096)
    def output(k,b):
        p=dest/k;p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes(b)
    k='Actor/ActorInfo.product.sbyml';old=paths[k].read_bytes();d=oead.byml.from_binary(raw(old))
    registry={int(h):row for h,row in zip(d['Hashes'],d['Actors'],strict=True)}
    def overlay(dst,src):
        for field,val in src.items():
            if field in dst and isinstance(val,oead.byml.Hash) and isinstance(dst[field],oead.byml.Hash):overlay(dst[field],val)
            elif field=='instSize' and field in dst and int(dst[field])>int(val):continue
            else:dst[field]=val
    for h,row in oead.byml.from_text((data/'actorinfo.yml').read_text('utf8')).items():
        h=int(h)
        if h in registry:overlay(registry[h],row)
        else:registry[h]=row
    keys=sorted(registry);d['Hashes']=oead.byml.Array([oead.U32(i) for i in keys]);d['Actors']=oead.byml.Array([registry[i] for i in keys])
    n=pack(bytes(oead.byml.to_binary(d,big_endian=False)),old);growth('Actor/ActorInfo.product.byml',old,n);output(k,n)
    shops=oead.aamp.ParameterIO.from_binary(Path(args['shop']).read_bytes())
    for id in ('03','08'):
        actor='Npc_TripMaster_'+id;k='Actor/Pack/'+actor+'.sbactorpack';entry='Actor/ShopData/'+actor+'.bshop'
        b=paths[k].read_bytes();sarc=oead.Sarc(raw(b));old=bytes(sarc.get_file(entry).data);shop=oead.aamp.ParameterIO.from_binary(old)
        normal=shop.objects['Normal'].params;count=int(normal['ColumnNum'].v)
        indexes={str(normal[f'ItemName{i:03}'].v):i for i in range(1,count+1)}
        items=shops.lists['01007EF00011E000/romfs/'+k+'//'+entry].lists['Additions'].lists['Normal'].objects
        for obj in items.values():
            name=str(obj.params['ItemName'].v);i=indexes.get(name)
            if i is None:
                count+=1;i=count;indexes[name]=i;normal[f'ItemSort{i:03}']=oead.aamp.Parameter(oead.S32(i-1))
            for field in ('ItemName','ItemNum','ItemAdjustPrice','ItemLookGetFlg','ItemAmount'):
                normal[f'{field}{i:03}']=obj.params[field]
        normal['ColumnNum']=oead.aamp.Parameter(oead.S32(count));new=bytes(shop.to_binary());growth(entry,old,new)
        n=sarc_edit(b,{entry:new});growth(k.replace('.sb','.b'),b,n);output(k,n)
    for lang,files in json.loads((data/'messages.json').read_bytes()).items():
        k=f'Pack/Bootup_{lang}.pack'
        if k not in paths:continue
        b=paths[k].read_bytes();arc=oead.Sarc(raw(b));entry=f'Message/Msg_{lang}.product.ssarc'
        inner=bytes(arc.get_file(entry).data);messages=oead.Sarc(raw(inner));edits={}
        for f,rows in files.items():edits[f]=message(bytes(messages.get_file(f).data),rows)
        new=sarc_edit(inner,edits);growth(entry.replace('.ssarc','.sarc'),inner,new)
        output(k,sarc_edit(b,{entry:new}))
    buf=io.BytesIO();table.write(buf,False);output(table_key,bytes(oead.yaz0.compress(buf.getvalue())))

