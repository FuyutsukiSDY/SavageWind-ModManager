import sys,json,tempfile,struct
from pathlib import Path
import py7zr,oead,io
from rstb import ResourceSizeTable
def raw(b):return bytes(oead.yaz0.decompress(b)) if b.startswith(b'Yaz0') else b
def gather(p,tmp):
    with py7zr.SevenZipFile(p) as z:
        names=[x.filename for x in z.list() if not x.is_directory]
        if 'info.json' not in names or not any(n.endswith('/deepmerge.aamp') for n in names):return None
        if any(n!='info.json' and n!='logs/rstb.json' and not n.endswith('/deepmerge.aamp') for n in names):return None
        if any('..' in n.split('/') or ':' in n or n.startswith('/') or '\\' in n for n in names):raise ValueError('invalid archive path')
        z.extract(path=tmp,targets=names)
    meta=json.loads((tmp/'info.json').read_text('utf-8-sig'))
    if meta.get('platform')!='switch':return None
    opts=meta.get('options') or {};wanted=['logs/deepmerge.aamp']
    for group in opts.get('single',[]):
        if group.get('required'):
            if len(group['options'])!=1:return None
            wanted.append('options/'+group['options'][0]['folder']+'/logs/deepmerge.aamp')
    return [oead.aamp.ParameterIO.from_binary((tmp/n).read_bytes()) for n in wanted if (tmp/n).exists()]
def overlay(dst,src):
    for k,o in src.objects.items():
        if k not in dst.objects:dst.objects[k]=o
        else:
            for p,v in o.params.items():dst.objects[k].params[p]=v
    for k,o in src.lists.items():
        if k not in dst.lists:dst.lists[k]=o
        else:overlay(dst.lists[k],o)
def edit(b,edits,key,rst):
    if not isinstance(edits,dict):
        d=oead.aamp.ParameterIO.from_binary(raw(b))
        for e in edits:overlay(d,e)
        data=bytes(d.to_binary())
    else:
        a=oead.Sarc(raw(b));w=oead.SarcWriter.from_sarc(a)
        for k,e in edits.items():w.files[k]=edit(bytes(a.get_file(k).data),e,k,rst)
        data=bytes(w.write()[1])
    res=key.removeprefix('romfs/')
    if res.endswith('.sbactorpack'):res=res.replace('.sbactorpack','.bactorpack')
    old=rst.get_size(res)
    if old and not res.startswith('Pack/'):
        growth=max(0,len(data)-len(raw(b)))
        rst.set_size(res,max(old,old+growth*10+8192))
    return bytes(oead.yaz0.compress(data)) if b.startswith(b'Yaz0') else data
def main():
    dump,out=map(Path,sys.argv[1:3]);trees={}
    for p in sys.argv[3:]:
        with tempfile.TemporaryDirectory() as t:logs=gather(p,Path(t))
        if logs is None:return 10
        for log in logs:
            for o in log.objects.values():
                for param in o.params.values():
                    name=str(param.v);path,*members=name.split('//')
                    if not path.startswith('01007EF00011E000/romfs/'):return 10
                    path=path.split('/',1)[1]
                    if any(x in ('','.','..') or ':' in x or '\\' in x for x in path.split('/')):raise ValueError(path)
                    seq=[path]+members;d=trees
                    for k in seq[:-1]:d=d.setdefault(k,{})
                    d.setdefault(seq[-1],[]).append(log.lists[name])
    if not trees:return 10
    rk='romfs/System/Resource/ResourceSizeTable.product.srsizetable'; rb=(dump/rk).read_bytes(); rst=ResourceSizeTable(raw(rb),False)
    for k,e in trees.items():
        p=out/k;p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes(edit((dump/k).read_bytes(),e,k,rst))
    buf=io.BytesIO();rst.write(buf,False);p=out/rk;p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes(bytes(oead.yaz0.compress(buf.getvalue())))
    return 0
if __name__=='__main__':sys.exit(main())
