"""Read-only composite preview for the outfit tab in Mod Studio."""
import base64, json, re, struct, sys
from pathlib import Path

def labels(buf):
    sections={}
    offset=32
    while offset+16<=len(buf):
        n=struct.unpack_from('<I',buf,offset+4)[0]
        sections[buf[offset:offset+4]]=buf[offset+16:offset+16+n]
        offset=(offset+n+31)&~15
    group=sections[b'LBL1']
    txt=sections[b'TXT2']
    def num(b,i):return struct.unpack_from('<I',b,i)[0]
    for i in range(min(num(group,0),len(group)//8)):
        count,pos=struct.unpack_from('<II',group,4+i*8)
        for _ in range(count):
            length=group[pos];pos+=1
            name=group[pos:pos+length].decode('ascii','ignore')
            pos+=length
            index=num(group,pos);pos+=4
            if name.endswith('_Name') and index<num(txt,0):
                start=num(txt,4+index*4)
                text=txt[start:start+160].decode('utf-16-le','ignore').split('\0')[0].strip()
                if text and text.isprintable():yield name[:-5],text

class Wardrobe:
    def __init__(self,workspace,game,stock,archive,unpack,models,render):
        self.render=render
        self.unpack=unpack
        self.w=workspace
        self.stock=stock
        self.cache={}
        self.banks={}
        self.paths={}
        self.slots=[{}, {}, {}]
        root=Path(game)
        base=root/'ModManager/original/extracted'
        state=root/'ModManager/state.json'
        live=json.loads(state.read_bytes())['live'] if state.is_file() else {}
        def original(p):
            if 'extracted/'+p.as_posix() in live:return base/p
            return root/'extracted'/p
        def locate(p):
            if not stock and ((workspace.base/p).is_file() or p in workspace.changes):return workspace.base/p
            return original(p)
        def read(p):
            file=locate(p)
            if file==workspace.base/p and not stock:return workspace.read(p)
            return file.read_bytes()
        self.read=read
        title=archive(read(Path('romfs/Pack/TitleBG.pack')))
        for n in ('Link','Armor_Default'):
            for suf in ('.sbfres','.Tex.sbfres'):
                key=n+suf
                item=title.get_file('Model/'+key)
                if item:self.banks[key]=bytes(item.data)
        del title
        self.shared=unpack(self.banks['Link.Tex.sbfres']) if 'Link.Tex.sbfres' in self.banks else None
        names={}
        try:
            zh=archive(read(Path('romfs/Pack/Bootup_CNzh.pack')))
            data=archive(bytes(zh.get_file('Message/Msg_CNzh.product.ssarc').data))
            for kind in ('Head','Upper','Lower'):
                names.update(labels(bytes(data.get_file('ActorType/Armor'+kind+'.msbt').data)))
        except (AttributeError,ValueError,RuntimeError,KeyError,IndexError,OSError,struct.error):pass
        files=set()
        for folder in [root/'extracted',base]+([] if stock else [workspace.base]):
            for sub in ('romfs','aoc1'):
                files.update(p.relative_to(folder) for p in (folder/sub/'Model').glob('Armor_*.sbfres') if re.fullmatch('Armor_[A-Za-z0-9]+[.]sbfres',p.name))
        def add(key,f,buf):
            for name in models(buf):
                match=re.fullmatch(r'Armor_([A-Za-z0-9]+)_(Head|Upper|Lower)(?:_([A-Z]))?',name)
                if not match:continue
                code,kind,alt=match.groups()
                if code=='Default' and kind!='Head':continue
                slot=('Head','Upper','Lower').index(kind)
                title=names.get('Armor_'+code+'_'+kind,'基础发型' if code=='Default' else ('头饰','上衣','下装')[slot])
                label=title+('  '+alt if alt else '')+('  ·  '+code if code!='Default' else '')
                self.slots[slot][name]=dict(id=name,label=label,path=f.as_posix() if f and not stock and f in workspace.files else '')
                self.paths[name]=(key,f)
        if 'Armor_Default.sbfres' in self.banks:add('Armor_Default',None,self.banks['Armor_Default.sbfres'])
        for f in sorted(files,reverse=True):
            try:add(f.as_posix(),f,read(f))
            except (ValueError,RuntimeError,IndexError,OSError,struct.error):continue
        if not all(self.slots):raise ValueError('当前来源的服装资源不完整。')
        self.paths['Link']=('Link',None)
        self.catalog=[sorted(slot.values(),key=lambda it:(not it['id'].startswith('Armor_Default'),it['id'])) for slot in self.slots]

    def pair(self,name):
        key,f=self.paths[name]
        if f:
            content=self.read(f)
            try:tex=self.read(f.with_name(f.stem+'.Tex.sbfres'))
            except FileNotFoundError:tex=None
        else:
            content=self.banks[key+'.sbfres']
            tex=self.banks.get(key+'.Tex.sbfres')
        return (f.stem if f else key),content,tex

    def asset(self,name):
        key,_=self.paths[name]
        if key in self.cache:return self.cache[key]
        _,content,tex=self.pair(name)
        f=self.paths[name][1]
        helper=(Path(sys.executable) if getattr(sys,'frozen',False) else Path(__file__)).resolve().parent/'ModelPreview/ModelMesh.exe'
        doc=self.render(content,tex,helper,self.shared if f or key=='Armor_Default' else None)
        doc['mesh']=base64.b64decode(doc['mesh'])
        while self.cache and (len(self.cache)>=7 or sum(len(d['mesh'])+sum(map(len,d['textures'].values())) for d in self.cache.values())>48*1024**2):
            self.cache.pop(next(iter(self.cache)))
        self.cache[key]=doc
        return doc

    def assemble(self,picks):
        if len(picks)!=3 or not all(n in slot for n,slot in zip(picks,self.slots)):raise ValueError('请选择有效的头饰、上衣和下装。')
        rows=[];images={};mesh=bytearray();skipped=0
        for i,name in enumerate(['Link',*picks]):
            doc=self.asset(name)
            offset=0
            before=len(rows)
            for part in doc['rows']:
                start=offset;offset+=20*part['v']+4*part['n']
                if part['model']!=name:continue
                if name=='Link' and not part['part'].lower().startswith(('face','eye','earring','brow','mouth')):continue
                row=part.copy()
                if part['tex'] in doc['textures']:
                    row['tex']=str(i)+':'+part['tex']
                    images[row['tex']]=doc['textures'][part['tex']]
                rows.append(row)
                mesh.extend(doc['mesh'][start:offset])
            if len(rows)==before and name!='Link':raise ValueError('该部件没有可显示的网格 '+name)
            skipped+=doc['skipped']
        if len(mesh)*4//3+sum(map(len,images.values()))>48*1024**2:raise ValueError('组合过大，请另选一件服装。')
        return dict(rows=rows,textures=images,mesh=base64.b64encode(mesh).decode(),skipped=skipped)

