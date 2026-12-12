"""Read BCML parameter logs without unpacking game assets."""
from pathlib import Path
import sys,json,zipfile,io,re
import py7zr,oead
from py7zr.io import BytesIOFactory

def scan(p,picks):
    def valid(n):
        return n=='logs/deepmerge.aamp' or bool(re.fullmatch(r'options/[^/\\:]+/logs/deepmerge\.aamp',n) and '0/'+n.split('/')[1] in picks)
    if zipfile.is_zipfile(p):
        with zipfile.ZipFile(p) as z:
            entries=[e for e in z.infolist() if valid(e.filename)]
            if sum(e.file_size for e in entries)>32000000:raise ValueError('log too large')
            logs=[z.read(e) for e in entries]
    else:
        with py7zr.SevenZipFile(p) as z:
            entries=[e for e in z.list() if valid(e.filename)]
            if not entries:return {}
            if sum(e.uncompressed for e in entries)>32000000:raise ValueError('log too large')
            factory=BytesIOFactory(32000000)
            z.extract(targets=[e.filename for e in entries],factory=factory)
            logs=[factory.get(e.filename).read() for e in entries]
    values={}
    def visit(node,key):
        for obj,o in node.objects.items():
            for param,v in o.params.items():
                values[key+'/'+str(obj.hash)+'/'+str(param.hash)]=v
        for n,child in node.lists.items():visit(child,key+'/'+str(n.hash))
    for log in logs:
        doc=oead.aamp.ParameterIO.from_binary(log)
        for obj in doc.objects.values():
            for v in obj.params.values():
                n=str(v.v)
                if n in doc.lists:visit(doc.lists[n],n)
    return values

def report(req):
    previous={};hits=[];summary=[];owners={};conflicts=set();errors=[]
    for p,picks in req:
        try:params=scan(Path(p),picks)
        except Exception:errors.append(Path(p).name);summary.append('无法读取参数日志  '+Path(p).name);continue
        if not params:continue
        summary.append(Path(p).name+'  '+str(len(params))+' 个参数')
        for k,v in params.items():
            owners.setdefault(k,set()).add(Path(p).name)
            if k in previous and previous[k][1]!=v:
                conflicts.add(k)
                hits.append('同一参数值不同  '+k+'\n    '+previous[k][0]+' → '+Path(p).name)
            previous[k]=(Path(p).name,v)
    return dict(orange=sorted({n for k in conflicts for n in owners[k]}),errors=errors,
                text=('BNP 参数日志  '+str(len(hits))+' 处取值冲突\\n'+'\\n'.join(summary+hits[:100])) if summary else '')

if __name__=='__main__':
    req,out=map(Path,sys.argv[1:])
    out.write_text(json.dumps(report(json.loads(req.read_bytes())),ensure_ascii=False),'utf8')
