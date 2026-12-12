"""Guardians of the Kingdom by kento1911, Switch 1.9 standalone."""
import io,json,sys
from pathlib import Path
import oead
from rstb import ResourceSizeTable

TABLE='System/Resource/ResourceSizeTable.product.srsizetable'
A=oead.aamp

def modify(data,changes):
    doc=A.ParameterIO.from_binary(data)
    if changes=='amiibo':
        header=doc.objects['Header'].params
        if header['TableNum'].v!=8: raise ValueError('守护者 amiibo 表结构不匹配')
        for i in range(1,9):
            obj=doc.objects[str(header['Table%02d'%i].v)]
            params=obj.params
            for j in range(2,params['ColumnNum'].v+1):
                for prefix in ('ItemName','ItemProbability'):
                    del params[prefix+'%02d'%j]
            for name in ('ColumnNum','RepeatNumMin','RepeatNumMax'):
                params[name]=A.Parameter(oead.S32(1))
            params['ItemName01']=A.Parameter(oead.FixedSafeString64('Enemy_Guardian_A'))
            params['ItemProbability01']=A.Parameter(100.0)
    else:
        for keys,val in changes:
            node=doc
            for key in keys[:-2]:node=node.lists[A.Name(key)]
            params=node.objects[A.Name(keys[-2])].params
            key=A.Name(keys[-1])
            if val=='+Guardian':
                targets=str(params[key].v).split(',')
                if 'Guardian' in targets:continue
                val=','.join(targets+['Guardian'])
            elif isinstance(val,float) and params[key].v!=val-0.5:
                continue # preserve custom timings
            params[key]=A.Parameter(val)
    return bytes(doc.to_binary())

def merge(plan,output):
    profile,inputs=json.loads(plan.read_text('utf8'))
    def read(k):return Path(inputs[k]).read_bytes()
    def raw(b):return bytes(oead.yaz0.decompress(b)) if b.startswith(b'Yaz0') else b
    def save(k,b):
        dest=output/k
        dest.parent.mkdir(exist_ok=True,parents=True)
        dest.write_bytes(b)
    rst=ResourceSizeTable(raw(read(TABLE)),False)
    def grow(name,b,c):
        size=rst.get_size(name)
        if size and len(c)>len(b):rst.set_size(name,size+8192+10*(len(c)-len(b)))
    for k,rules in profile.items():
        data=read(k)
        original=raw(data)
        writer=oead.SarcWriter.from_sarc(oead.Sarc(original))
        for name,changes in rules.items():
            try:
                old=bytes(writer.files[name])
                new=modify(old,changes)
            except Exception as e:raise ValueError(k+' / '+name+' '+str(e)) from e
            grow(name,old,new)
            writer.files[name]=new
        result=bytes(writer.write()[1])
        grow(k.replace('.sbactorpack','.bactorpack'),original,result)
        save(k,bytes(oead.yaz0.compress(result)) if data.startswith(b'Yaz0') else result)
    buf=io.BytesIO()
    rst.write(buf,False)
    save(TABLE,bytes(oead.yaz0.compress(buf.getvalue())))

if __name__=='__main__':merge(*map(Path,sys.argv[1:]))

