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
