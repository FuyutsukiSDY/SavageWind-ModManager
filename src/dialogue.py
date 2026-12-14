"""Read-only CNzh message and MainField placement lookup for the event editor."""
import base64,io,json,math,re,struct
from pathlib import Path
import oead
from monsters import raw,byml

def messages(b):
    if b[:10]!=b'MsgStdBn\xff\xfe' or b[12]!=1:raise ValueError('Unsupported MSBT')
    sections={};p=32
    while p+16<=len(b):
        n=struct.unpack_from('<I',b,p+4)[0]
        sections[b[p:p+4]]=b[p+16:p+16+n]
        p=(p+n+31)&~15
    labels,txt=sections[b'LBL1'],sections[b'TXT2']
    def u32(b,p):return struct.unpack_from('<I',b,p)[0]
    def decode(pos):
        out=bytearray()
        while pos+2<=len(txt):
            c=struct.unpack_from('<H',txt,pos)[0];pos+=2
            if not c:break
            if c==14:
                group,typ,length=struct.unpack_from('<HHH',txt,pos)
                pos+=6+length
                if group==2:out.extend('〔变量〕'.encode('utf-16le'))
            elif c==15:pos+=4
            elif c>=32 or c in (10,13):out.extend(txt[pos-2:pos])
        return out.decode('utf-16le','replace').strip()
    out={}
    for j in range(min(u32(labels,0),len(labels)//8)):
        count,pos=struct.unpack_from('<II',labels,4+8*j)
        for _ in range(count):
            length=labels[pos];pos+=1
            key=labels[pos:pos+length].decode('utf8','replace');pos+=length
            index=u32(labels,pos);pos+=4
            if index<u32(txt,0):out[key]=decode(u32(txt,4+index*4))
    return out

class Dialogue:
    def __init__(self,w,game):
        self.w=w;self.game=Path(game);self.home=self.game/'ModManager'
        self.names={};self.banks={};self.texts=None;self.points=None;self.images={}
        state=self.home/'state.json'
        try:self.live=json.loads(state.read_bytes()).get('live',{}) if state.exists() else {}
        except (OSError,ValueError):self.live={}
        try:
            boot=oead.Sarc(raw(self.read(Path('romfs/Pack/Bootup_CNzh.pack'))))
            self.texts=oead.Sarc(raw(bytes(boot.get_file('Message/Msg_CNzh.product.ssarc').data)))
            for kind in ('NPC','DemoNPC','MapConstActive','MapDynamicActive'):
                self.names.update({k[:-5]:v for k,v in self.bank('ActorType/'+kind).items() if k.endswith('_Name') and v})
        except (ValueError,AttributeError,RuntimeError,OSError):pass
    def read(self,p):
        if p in self.w.changes or (self.w.base/p).is_file():return self.w.read(p)
        if 'extracted/'+p.as_posix() in self.live:return (self.home/'original/extracted'/p).read_bytes()
        return (self.game/'extracted'/p).read_bytes()
    def bank(self,key):
        if key not in self.banks:
            try:
                f=self.texts.get_file(key+'.msbt')
                self.banks[key]=messages(bytes(f.data)) if f else {}
            except (AttributeError,ValueError,KeyError,IndexError,struct.error,RuntimeError):self.banks[key]={}
        return self.banks[key]
    def index(self):
        self.points={};packs={}
        for layer,name in [('aoc1','AocMainField'),('romfs','MainField')]:
            try:packs[layer]=oead.Sarc(raw(self.read(Path(layer)/'Pack'/(name+'.pack'))))
            except (OSError,RuntimeError,ValueError):pass
        def resource(key,static):
            for layer in ('aoc1','romfs'):
                p=Path(layer)/key
                if p in self.w.changes:return self.w.read(p)
                if static and layer in packs:
                    f=packs[layer].get_file(key)
                    if f:return bytes(f.data)
                try:return self.read(p)
                except OSError:continue
        for letter in 'ABCDEFGHIJ':
            for digit in '12345678':
                cell=letter+'-'+digit
                for suffix in ('Static','Dynamic'):
                    try:
                        data=resource(f'Map/MainField/{cell}/{cell}_{suffix}.smubin',suffix=='Static')
                        if not data:continue
                        doc=byml(data)
                        for obj in doc.get('Objs',[]):
                            n=obj.get('UnitConfigName','')
                            if not (n.startswith(('Npc_','NPC_','TwnObj_')) or n in self.names):continue
                            pos=obj.get('Translate')
                            if pos is None or len(pos)!=3:continue
                            xyz=tuple(round(float(v),2) for v in pos)
                            if all(map(math.isfinite,xyz)):self.points.setdefault(n,set()).add(xyz)
                    except (OSError,RuntimeError,ValueError,TypeError,KeyError):continue
    def marker(self,xyz):
        x,y,z=xyz;i=math.floor(x/1000)+5;j=math.floor(z/1000)+4
        cell=chr(65+i)+'-'+str(j+1) if 0<=i<10 and 0<=j<8 else ''
        key=f'{x},{z}' if cell else ''
        if key and key not in self.images:
            if len(self.images)>192:self.images.clear()
            self.images[key]=''
            try:
                from PIL import Image
                canvas=Image.new('RGB',(240,240),(18,32,44))
                # Keep the reference point centered across 1 km map boundaries.
                left=(x+5000)*.48-120;top=(z+4000)*.48-120
                found=False
                for col in range(math.floor(left/480),math.floor((left+239)/480)+1):
                    for row in range(math.floor(top/480),math.floor((top+239)/480)+1):
                        for lod in ('01','02'):
                            path=self.home/'progress-map/assets/tiles/surface'/lod/f'{col+1}-{row+1}.webp'
                            if not path.exists():continue
                            with Image.open(path) as im:
                                canvas.paste(im.convert('RGB').resize((480,480)),(round(col*480-left),round(row*480-top)))
                            if (col,row)==(i,j):found=True
                            break
                if found:
                    buf=io.BytesIO();canvas.save(buf,'JPEG',quality=91)
                    self.images[key]=base64.b64encode(buf.getvalue()).decode()
            except (ImportError,ValueError,OSError):pass
        return [cell,x,y,z,key]
    def enrich(self,graph):
        places={};tiles={}
        nodes=graph['nodes']
        parents=[[] for _ in nodes]
        calls={}
        for src,node in enumerate(nodes):
            for label,dest in node['edges']:
                if label=='调用':calls.setdefault(dest,[]).append(src)
                else:parents[dest].append(src)
        for i,node in enumerate(nodes):
            actor=node['actor'];msg=node['msg']
            node['speaker']=self.names.get(actor,'')
            node['line']=''
            if node['dynamic']:
                todo=[i];seen=set();variants=[]
                while todo:
                    step=todo.pop()
                    if step in seen:continue
                    seen.add(step);todo.extend(parents[step])
                    for src in calls.get(step,[]):
                        caller=nodes[src];ref=caller['msg']
                        if msg!='MessageId' or ':' not in ref or caller['dynamic']:continue
                        key,label=ref.split(':',1)
                        phrase=self.bank(key).get(label)
                        if phrase:variants.append(caller['name']+' · '+phrase)
                node['line']='动态对话 · 由调用方传入'
                if variants:node['line']='动态对话 · 可能的调用来源\n'+'\n\n'.join(variants)
            elif ':' in msg:
                bank,label=msg.split(':',1)
                node['line']=self.bank(bank).get(label,'')
            if not actor or actor in places or not (msg or node['speaker'] or actor.startswith('Npc_')):continue
            if self.points is None:self.index()
            places[actor]=[]
            for point in sorted(self.points.get(actor,())):
                marker=self.marker(point);places[actor].append(marker)
                key=marker[-1]
                if self.images.get(key):tiles[key]=self.images[key]
        graph.update(places=places,tiles=tiles)
        return graph

