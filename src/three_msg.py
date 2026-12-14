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

