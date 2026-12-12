"""Read bounded scalar changes from UKMM's definite-length CBOR diffs."""
from pathlib import Path
from compression import zstd
import struct
from functools import lru_cache

@lru_cache(maxsize=1)
def dictionary():
    return zstd.ZstdDict((Path(__file__).parent/'gameplay/zsdic').read_bytes())

def scalars(z,entry):
    limit=4*1024*1024
    if entry.file_size>limit:return {}
    blob=zstd.ZstdDecompressor(zstd_dict=dictionary()).decompress(z.read(entry),max_length=limit+1)
    if len(blob)>limit:raise ValueError('large diff')
    pos=0
    values={}
    def take(n):
        nonlocal pos
        pos+=n
        if pos>len(blob):raise ValueError('CBOR')
        return blob[pos-n:pos]
    def read(path=(),key=False):
        if len(path)>64 or len(values)>30000:raise ValueError('complex diff')
        major,tag=divmod(take(1)[0],32)
        if tag>27:raise ValueError('unsupported CBOR')
        raw=take(1<<(tag-24)) if tag>=24 else b''
        n=int.from_bytes(raw,'big') if raw else tag
        if major==5 and not key:
            for _ in range(n):
                field=read(path,True)
                read(path+(field,))
            return
        if major==4 and not key:
            for i in range(n):read(path+(i,))
            return
        if major in (0,1):v=n if major==0 else -1-n
        elif major==3:v=take(n).decode('utf8')
        elif major==2:take(n);return
        elif major==7 and tag in (20,21):v=tag==21
        elif major==7 and tag in (25,26,27):v=struct.unpack('>'+{25:'e',26:'f',27:'d'}[tag],raw)[0]
        elif major==7 and tag==22:return
        else:raise ValueError('unsupported CBOR')
        if key:return v
        if path[:1]==('Mergeable',) and ('params' in path or 'objects' in path) and 'def' not in path:
            values[path]=v
    read()
    return values

def compare(entries):
    import zipfile
    seen={};changed=set();count=0
    for name,package,member in entries:
        with zipfile.ZipFile(package) as z:
            for k,v in scalars(z,z.getinfo(member)).items():
                if k in seen and seen[k][0]!=name and seen[k][1]!=v:
                    changed.update((name,seen[k][0]));count+=1
                seen[k]=(name,v)
    return changed,count

