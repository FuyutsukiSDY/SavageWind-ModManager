from pathlib import Path
import zipfile,struct,hashlib,io,shutil
def pack_variant(reference, variant):
    """Copy matching ZIP records from the reference and carry the remaining bytes literally."""
    def records(data):
        with zipfile.ZipFile(io.BytesIO(data)) as z:
            offsets=sorted([(i.header_offset,i.filename) for i in z.infolist()])
            ends=[o for o,_ in offsets[1:]]+[z.start_dir]
            return [(n,start,end) for (start,n),end in zip(offsets,ends)]
    shared={n:(a,b) for n,a,b in records(reference)}
    out=io.BytesIO()
    out.write(b'SWD1'+hashlib.sha256(variant).digest()+struct.pack('<i',len(variant)))
    cursor=0
    def literal(end):
        if end>cursor:
            out.write(struct.pack('<ii',-1,end-cursor));out.write(variant[cursor:end])
    for n,start,end in records(variant):
        r=shared.get(n)
        if r and reference[r[0]:r[1]]==variant[start:end]:
            literal(start);out.write(struct.pack('<ii',r[0],end-start));cursor=end
    literal(len(variant))
    return out.getvalue()

def pack_tool(basis,tool):
    """Use the existing SWD1 format to reuse identical runtime entries, byte for byte."""
    from PyInstaller.archive.readers import CArchiveReader
    def records(path):
        a=CArchiveReader(str(path))
        for offset,length,*_ in a.toc.values():
            if length>1024:yield a._start_offset+offset,length
    ref=basis.read_bytes();data=tool.read_bytes()
    bank={ref[i:i+n]:i for i,n in records(basis)}
    result=io.BytesIO()
    result.write(b'SWD1'+hashlib.sha256(data).digest()+struct.pack('<i',len(data)))
    cursor=0
    def literal(end):
        if end>cursor:
            result.write(struct.pack('<ii',-1,end-cursor));result.write(data[cursor:end])
    for pos,size in sorted(records(tool)):
        match=bank.get(data[pos:pos+size])
        if match is None or pos<cursor:continue
        literal(pos)
        result.write(struct.pack('<ii',match,size))
        cursor=pos+size
    literal(len(data))
    return result.getvalue()
