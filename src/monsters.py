"""Monster edits are staged in the same undo transaction as their supporting tables."""
import hashlib,base64,io,json,math,re,secrets,struct,zlib
from pathlib import Path
import oead
from rstb import ResourceSizeTable
from wardrobe import labels

INFO=Path('romfs/Actor/ActorInfo.product.sbyml')
RSTB=Path('romfs/System/Resource/ResourceSizeTable.product.srsizetable')
FIELDS=[
 ('General','Life','生命值',1,9999999,'generalLife'),
 ('Attack','Power','基础攻击力',0,999999,'attackPower'),
 ('Attack','PowerForPlayer','对玩家攻击力（-1 跟随默认）',-1,999999,None),
 ('General','Speed','速度参数',0,10000,None),
 ('Enemy','Rank','等级参数',0,10000,'enemyRank'),
 ('Enemy','LostDist','脱离追踪距离',-1,10000,None),
 ('Enemy','LODLostDist','远景脱离距离',-1,10000,None),
 ('Attack','Range','攻击范围参数',0,1000,None)]
PROFILES={'Enemy','GelEnemy','EnemySwarm','GiantEnemy','Guardian','Sandworm','SiteBoss','LastBoss'}
def check(value,msg):
    if not value:raise ValueError(msg)
def raw(data):
    return bytes(oead.yaz0.decompress(data)) if data.startswith(b'Yaz0') else data
def byml(data):return oead.byml.from_binary(raw(data))
def encode(doc,src):
    data=raw(src)
    check(data[:2]==b'YB','仅支持 Switch 小端资源')
    b=bytes(oead.byml.to_binary(doc,False,int.from_bytes(data[2:4],'little')))
    return bytes(oead.yaz0.compress(b)) if src.startswith(b'Yaz0') else b
def number(value,lo,hi):
    v=float(value)
    check(math.isfinite(v) and lo<=v<=hi,f'请填写 {lo:g} 到 {hi:g} 之间的数字')
    return v

class Monsters:
    def __init__(self,w,game,replace,mode=4):
        self.w=w;self.game=Path(game);self.replace=replace
        self.home=self.game/'ModManager'
        state=self.home/'state.json'
        self.live=json.loads(state.read_bytes())['live'] if state.is_file() else {}
        profiles=PROFILES if mode==4 else {n for n in GEAR if n.startswith('Weapon' if mode==5 else 'Armor')}
        names={}
        try:
            boot=oead.Sarc(raw(self.read(Path('romfs/Pack/Bootup_CNzh.pack'))))
            texts=oead.Sarc(raw(bytes(boot.get_file('Message/Msg_CNzh.product.ssarc').data)))
            for profile in profiles:
                f=texts.get_file('ActorType/'+profile+'.msbt')
                if f:names.update(labels(bytes(f.data)))
        except (AttributeError,ValueError,RuntimeError,KeyError,IndexError,OSError,struct.error):pass
        records=byml(self.read(INFO))['Actors']
        self.catalog={}
        for i,actor in enumerate(records):
            name=actor.get('name','')
            if actor.get('profile') not in profiles or not re.fullmatch(r'Enemy_[A-Za-z0-9_]+' if mode==4 else r'[A-Za-z0-9_]+',name):continue
            for part in ('aoc1','romfs'):
                p=Path(part)/'Actor/Pack'/(name+'.sbactorpack')
                if self.exists(p):
                    self.catalog[p]=(i,name,names.get(name,''),actor['profile'])
                    break
        if mode!=4:
            self.records=records;self.names=names
            return
        self.static_cache={}
        self.tiles={}
        for letter in 'ABCDEFGHIJ':
            for num in range(1,9):
                cell=letter+'-'+str(num)
                for layer in ('aoc1','romfs'):
                    path=Path(layer)/'Map/MainField'/cell/(cell+'_Dynamic.smubin')
                    if self.exists(path):
                        self.tiles[cell]=path
                        break
    def source(self,p):
        local=self.w.base/p
        if local.is_file():return local
        if self.w.base!=self.game/'extracted' and 'extracted/'+p.as_posix() in self.live:return self.home/'original/extracted'/p
        return self.game/'extracted'/p
    def exists(self,p):return p in self.w.changes or self.source(p).is_file()
    def read(self,p):return self.w.changes[p] if p in self.w.changes else self.source(p).read_bytes()
    def commit(self,files,sizes):
        src=self.read(RSTB)
        table=ResourceSizeTable(raw(src),False)
        changed=False
        for name,size in sizes:
            old=table.get_size(name)
            if old and old<size+(4096 if name.endswith('.mubin') else 512):
                table.set_size(name,size+4096)
                changed=True
        if changed:
            buf=io.BytesIO();table.write(buf,False)
            files[RSTB]=bytes(oead.yaz0.compress(buf.getvalue()))
            again=ResourceSizeTable(raw(files[RSTB]),False)
            check(again.crc32_map==table.crc32_map and again.name_map==table.name_map,'资源表校验失败')
        for path in files:
            if path not in self.w.changes:
                self.w.monster_base[path]=hashlib.sha256(self.read(path)).hexdigest()
        self.w.commit(files)
    def params(self,p):
        check(p in self.catalog,'请选择怪物')
        data=self.read(p)
        arc=oead.Sarc(raw(data))
        found=[f for f in arc.get_files() if f.name.endswith('.bgparamlist')]
        check(len(found)==1,'角色包没有唯一的独立参数表，暂不支持修改')
        f=found[0]
        doc=oead.aamp.ParameterIO.from_binary(bytes(f.data))
        return data,f.name,doc
    def describe(self,p):
        rows=[];warning=''
        try:
            _,_,doc=self.params(p)
            for i,(group,key,label,lo,hi,field) in enumerate(FIELDS):
                if group not in doc.objects or key not in doc.objects[group].params:continue
                value=doc.objects[group].params[key].v
                if type(value) in (float,int):rows.append([i,label,str(value)])
        except (ValueError,RuntimeError) as e:warning=str(e)
        _,name,title,profile=self.catalog[p]
        return dict(name=name,title=title or name,rows=rows,warning=warning,cells=list(self.tiles),place=profile not in ('SiteBoss','LastBoss'))
    def update(self,p,edits):
        data,inner,doc=self.params(p)
        index,name,_,_=self.catalog[p]
        src=self.read(INFO);info=byml(src)
        if index>=len(info['Actors']) or info['Actors'][index].get('name')!=name:
            found=[i for i,a in enumerate(info['Actors']) if a.get('name')==name]
            check(len(found)==1,'无法唯一定位怪物，请刷新列表')
            index=found[0]
        actor=info['Actors'][index]
        check(actor['name']==name,'角色表已变化，请刷新列表')
        altered={};mirror={}
        for i,value in edits:
            check(type(i)==int and 0<=i<len(FIELDS),'未知参数')
            group,key,_,lo,hi,field=FIELDS[i]
            param=doc.objects[group].params[key]
            v=number(value,lo,hi)
            if type(param.v)==int:
                check(v.is_integer(),key+' 需要整数');v=int(v)
            else:check(type(param.v)==float,'参数类型错误')
            if v==param.v:continue
            kind=param.type();param.v=oead.S32(v) if type(v)==int else v;altered[(group,key)]=(kind,param.v)
            if field:
                actor[field]=oead.S32(v);mirror[field]=v
        check(altered,'没有参数变化')
        out=bytes(doc.to_binary())
        verify=oead.aamp.ParameterIO.from_binary(out)
        check(all((verify.objects[g].params[k].type(),verify.objects[g].params[k].v)==v for (g,k),v in altered.items()),'参数回读失败')
        files={p:self.replace(data,inner,out)}
        sizes=[(inner,len(out)),(p.relative_to(p.parts[0]).as_posix().replace('.sbactorpack','.bactorpack'),len(raw(files[p])))]
        if mirror:
            files[INFO]=encode(info,src)
            check(all(int(byml(files[INFO])['Actors'][index][k])==v for k,v in mirror.items()),'角色表回读失败')
            sizes.append(('Actor/ActorInfo.product.byml',len(raw(files[INFO]))))
        self.commit(files,sizes)
        return self.describe(p)
    def static(self,cell):
        if cell in self.static_cache:return self.static_cache[cell]
        key='Map/MainField/'+cell+'/'+cell+'_Static.smubin'
        for layer,pack in [('aoc1','AocMainField.pack'),('romfs','MainField.pack')]:
            p=Path(layer)/'Pack'/pack
            if self.exists(p):
                arc=oead.Sarc(raw(self.read(p)));f=arc.get_file(key)
                if f:return byml(bytes(f.data))
            p=Path(layer)/key
            if self.exists(p):return byml(self.read(p))
        return {'Objs':[]}
    @staticmethod
    def uid(obj):
        try:return int(obj.get('HashId',0))&0xffffffff
        except (TypeError,ValueError):return 0

    def context(self,cell):
        check(cell in self.tiles,'地图分区无效')
        src=self.read(self.tiles[cell])
        doc=byml(src)
        static=self.static(cell)
        objects=list(doc['Objs'])+list(static['Objs'])
        targets=set()
        counts={}
        for obj in objects:
            key=self.uid(obj)
            counts[key]=counts.get(key,0)+1
            for link in obj.get('LinksToObj',[]):
                target=link.get('DestUnitHashId',0)
                if isinstance(target,str):
                    if not re.fullmatch(r'(?:0x[0-9a-fA-F]+|[0-9]+)',target):continue
                    target=int(target,16 if target.startswith('0x') else 10)
                targets.add(int(target)&0xffffffff)
        names={n:(label,profile) for _,n,label,profile in self.catalog.values()}
        def reason(obj):
            uid=self.uid(obj)
            x0=(ord(cell[0])-65)*1000-5000;z0=(int(cell[2])-1)*1000-4000
            t=obj.get('Translate')
            if t is None or len(t)!=3 or not (x0<=float(t[0])<=x0+999.999 and z0<=float(t[2])<=z0+999.999 and -2000<=float(t[1])<=5000):return '坐标超出本区'
            if not uid or counts[uid]!=1:return '标识缺失或重复'
            if uid in targets or obj.get('LinksToObj') or obj.get('LinksToRail'):return '存在对象或轨道联动'
            if set(obj.keys())-{'!Parameters','HashId','UnitConfigName','Translate','SRTHash','Rotate','Scale'}:return '包含特殊配置'
            name=obj['UnitConfigName']
            if names.get(name,('',''))[1] not in ('Enemy','GelEnemy','EnemySwarm'):return '首领或特殊角色'
            params=obj.get('!Parameters',{})
            if any(re.search('Event|Quest|UniqueName|Ichigeki|LinkTag|Flag|Save|Dungeon|Demo',k,re.I) for k in params.keys()) or re.search('Quest|Demo|Event',name,re.I):return '涉及特殊事件或条件'
            rot=obj.get('Rotate')
            if rot is not None and not (isinstance(rot,oead.F32) or (isinstance(rot,oead.byml.Array) and len(rot)==3)):return '特殊旋转格式'
            return ''
        return src,doc,static,names,reason

    def heights(self,x,z):
        # MainField covers 16 km. Level 5 groups four 500 m tiles per sector.
        ix,iz=x+3,z+4
        index=sum((((ix>>k)&1)+2*((iz>>k)&1))<<(2*k) for k in range(4))
        for lod,first in ((5,index*4),(4,index)):
            prefix=f'5{lod}'
            path=Path('romfs/Terrain/A/MainField')/f'{prefix}{first&~3:08X}.hght.sstera'
            try:
                arc=oead.Sarc(raw(self.read(path)))
                tiles=[bytes(arc.get_file(f'{prefix}{first+i:08X}.hght').data) for i in range(4 if lod==5 else 1)]
                if any(len(t)!=131072 for t in tiles):continue
                if lod==4:return base64.b64encode(tiles[0]).decode()
                buf=b''.join(tiles[j][i:i+512] for row in (0,2) for i in range(0,131072,512) for j in (row,row+1))
                return base64.b64encode(buf).decode()
            except (OSError,RuntimeError,ValueError,AttributeError):continue
        return ''


    def cell(self,cell):
        src,doc,static,names,reason=self.context(cell)
        from PIL import Image
        x=ord(cell[0])-65;z=int(cell[2])-1
        png=''
        for lod in ('01','02'):
            tile=self.home/'progress-map/assets/tiles/surface'/lod/f'{x+1}-{z+1}.webp'
            if tile.is_file():
                buf=io.BytesIO()
                with Image.open(tile) as im:im.save(buf,'PNG')
                png=base64.b64encode(buf.getvalue()).decode()
                break
        points=[]
        for layer in (doc,static):
            for obj in layer['Objs']:
                t=obj.get('Translate')
                if t is None or len(t)!=3:continue
                n=obj.get('UnitConfigName','')
                if not n.startswith('Enemy_'):
                    points.append([*[round(float(v),3) for v in t],''])
                    continue
                lock='静态地图对象' if layer is static else reason(obj)
                rot=obj.get('Rotate',0)
                if isinstance(rot,oead.byml.Array):rot=rot[1] if len(rot)==3 else 0
                uid=self.uid(obj)
                points.append([*[float(v) for v in t],n,f'{uid:08X}',math.degrees(float(rot)),lock,names.get(n,('',))[0] or n])
        return dict(png=png,height=self.heights(x,z),x=x*1000-5000,z=z*1000-4000,points=points,revision=hashlib.sha256(src).hexdigest())

    def edit_point(self,args):
        cell,revision,token,action,coords=args
        check(action in ('move','delete'),'未知地图操作')
        src,doc,static,names,reason=self.context(cell)
        check(hashlib.sha256(src).hexdigest()==revision,'分区已变化，请重新载入后再编辑')
        sequence=doc['Objs']
        index=next((i for i,o in enumerate(sequence) if f'{self.uid(o):08X}'==token),None)
        check(index is not None,'找不到该动态怪物')
        obj=sequence[index]
        name=obj.get('UnitConfigName','')
        check(name.startswith('Enemy_'),'请选择怪物点位')
        lock=reason(obj)
        check(not lock,'仅可查看 · '+lock)
        if action=='delete':
            del sequence[index]
        else:
            x,y,z,angle=coords
            x0=(ord(cell[0])-65)*1000-5000;z0=(int(cell[2])-1)*1000-4000
            x=number(x,x0,x0+999.999);z=number(z,z0,z0+999.999);y=number(y,-2000,5000)
            rot=math.radians(number(angle,-360,360))
            for other in list(sequence)+list(static['Objs']):
                if self.uid(other)==self.uid(obj) or other.get('UnitConfigName')!=name:continue
                if 'Translate' in other:check(math.dist([float(v) for v in other['Translate']],[x,y,z])>.5,'目标位置已有同种怪物')
            oldrot=obj.get('Rotate',0)
            tilted=isinstance(oldrot,oead.byml.Array)
            before=float(oldrot[1] if tilted else oldrot)
            if abs(before-rot)<1e-7:rot=before
            elif tilted:oldrot[1]=oead.F32(rot)
            else:obj['Rotate']=oead.F32(rot)
            pos=oead.byml.Array([oead.F32(n) for n in (x,y,z)])
            check(rot!=before or list(map(float,pos))!=list(map(float,obj['Translate'])),'尚未改变位置或朝向')
            obj['Translate']=pos
            sig=zlib.crc32(struct.pack('<4fI',x,y,z,rot,self.uid(obj)))
            obj['SRTHash']=oead.S32(sig if sig<2**31 else sig-2**32)
        result=encode(doc,src)
        again=byml(result)
        check(oead.byml.to_binary(again,False)==oead.byml.to_binary(doc,False),'地图回读校验失败')
        self.write_map(cell,result)
        return cell+' 已'+('移除' if action=='delete' else '移动')+' '+(names[name][0] or name)+' · '+token

    def write_map(self,cell,out):
        path=self.tiles[cell]
        key=path.relative_to(path.parts[0]).as_posix().replace('.smubin','.mubin')
        if path.parts[0]=='aoc1':key='Aoc/0010/'+key
        self.commit({path:out},[(k,len(raw(out))) for k in {key,key.removeprefix('Aoc/0010/')}])


    def add(self,p,args):
        cell,x,y,z,deg=args
        check(cell in self.tiles,'地图分区无效')
        _,name,_,profile=self.catalog[p]
        check(profile not in ('SiteBoss','LastBoss'),'剧情首领依赖专用事件，不能直接放置')
        x0=(ord(cell[0])-65)*1000-5000;z0=(int(cell[2])-1)*1000-4000
        x=number(x,x0,x0+999.999);z=number(z,z0,z0+999.999);y=number(y,-2000,5000)
        rot=math.radians(number(deg,-360,360))
        path=self.tiles[cell];src=self.read(path);doc=byml(src)
        existing=list(doc['Objs'])+list(self.static(cell)['Objs'])
        ids={self.uid(o) for o in existing}
        for obj in existing:
            if obj.get('UnitConfigName')==name and 'Translate' in obj:
                check(math.dist([float(t) for t in obj['Translate']],[x,y,z])>.5,'此处已有同种怪物，请移动位置')
        uid=secrets.randbits(32)
        while uid in ids or not uid:uid=secrets.randbits(32)
        sig=zlib.crc32(struct.pack('<4fI',x,y,z,rot,uid))
        item=oead.byml.Hash({'UnitConfigName':name,'HashId':oead.U32(uid),
          'SRTHash':oead.S32(sig if sig<2**31 else sig-2**32),'Rotate':oead.F32(rot),
          'Translate':oead.byml.Array([oead.F32(n) for n in (x,y,z)]),
          '!Parameters':oead.byml.Hash({'LevelSensorMode':oead.S32(0),'IsNearCreate':False})})
        doc['Objs'].append(item)
        out=encode(doc,src);again=byml(out)
        check(len(again['Objs'])==len(doc['Objs']) and int(again['Objs'][-1]['HashId'])==uid and again['Objs'][-1]['UnitConfigName']==name,'放置回读失败')
        self.write_map(cell,out)
        return f'{cell} 已添加 {name}  ·  {uid:08X}'


GEAR={'WeaponSmallSword':'单手','WeaponLargeSword':'双手','WeaponSpear':'长柄','WeaponBow':'弓','WeaponShield':'盾','ArmorHead':'头部','ArmorUpper':'上衣','ArmorLower':'下装'}
EFFECTS={'None':'无','AttackUp':'攻击提升','Quietness':'潜行','ResistCold':'耐寒','ResistHot':'耐热','ResistElectric':'电麻防护','ResistBurn':'耐火','ResistAncient':'古代兵装耐性','SwimSpeed':'游泳加速','ClimbSpeed':'攀登加速','SnowMove':'雪地移动','SandMove':'沙地移动','ResistFreeze':'防冻','ResistLightning':'防雷'}
GEAR_FIELDS=[
 ('Attack','Power','攻击力',0,999999,'attackPower'),
 ('General','Life','耐久值',1,99999999,'generalLife'),
 ('WeaponCommon','GuardPower','防御力',0,99999,'weaponCommonGuardPower'),
 ('Armor','DefenceAddLevel','防御力',0,9999,'armorDefenceAddLevel'),
 ('ArmorEffect','EffectType','附加效果',None,None,'armorEffectEffectType'),
 ('ArmorEffect','EffectLevel','效果等级',0,3,'armorEffectEffectLevel'),
 ('ArmorEffect','AncientPowUp','古代武器加成',None,None,'armorEffectAncientPowUp'),
 ('ArmorEffect','EnableClimbWaterfall','允许攀瀑',None,None,'armorEffectEnableClimbWaterfall'),
 ('ArmorEffect','EnableSpinAttack','游泳旋转攻击',None,None,'armorEffectEnableSpinAttack'),
 ('SeriesArmor','EnableCompBonus','允许套装奖励',None,None,'seriesArmorEnableCompBonus'),
 ('Item','BuyingPrice','购买价格',-1,999999,'itemBuyingPrice'),
 ('Item','SellingPrice','出售价格',-1,999999,'itemSellingPrice')]

class Equipment(Monsters):
    def __init__(self,w,game,replace,mode):
        super().__init__(w,game,replace,mode)
        if mode==5:
            self.catalog={p:v for p,v in self.catalog.items() if v[1].startswith('Weapon_') or v[1] in self.names or not v[1].lower().startswith(('npc_','obj_','enemy_','priest_','dgnobj_','umii_'))}
        self.effects=sorted({a.get('armorEffectEffectType') for a in self.records if a.get('armorEffectEffectType')})
        stages={a['name']:a for a in self.records if a.get('profile') in GEAR}
        previous={a.get('armorNextRankName'):n for n,a in stages.items() if a.get('armorNextRankName')}
        self.links={}
        lookup={v[1]:p.as_posix() for p,v in self.catalog.items()}
        for p,(i,n,title,kind) in self.catalog.items():
            a=stages[n];rank=int(a.get('armorStarNum',0))
            root=n;seen=set()
            while root in previous and root not in seen:
                seen.add(root);root=previous[root]
            base=self.names.get(root) or title or n
            label=GEAR[kind]+' · '+base+('  +'+str(rank-1) if rank>1 else '')
            self.catalog[p]=(i,n,label,kind)
            self.links[p]=[lookup.get(previous.get(n),''),lookup.get(a.get('armorNextRankName'),'')]
        del self.records
    def form(self,p,doc):
        kind=self.catalog[p][3];armor=kind.startswith('Armor')
        for i,(group,key,label,lo,hi,mirror) in enumerate(GEAR_FIELDS):
            if group!='Item' and armor!=(group in ('Armor','ArmorEffect','SeriesArmor')):continue
            if group=='WeaponCommon' and kind!='WeaponShield':continue
            if group=='Attack' and kind=='WeaponShield':continue
            if group not in doc.objects or key not in doc.objects[group].params:continue
            v=doc.objects[group].params[key].v
            options=[]
            if key=='EffectType' and isinstance(v,oead.FixedSafeString32):
                options=[[x,EFFECTS.get(x,x)] for x in sorted(set(self.effects)|{str(v)})]
            elif type(v)==bool and lo is None:options=[['False','关闭'],['True','开启']]
            elif type(v) not in (int,oead.U32,oead.S32) or lo is None:continue
            elif type(v)==oead.U32:lo=max(0,lo)
            yield [i,label,str(v),options,'' if options else f'{lo} ～ {hi}']
    def describe(self,p):
        _,name,title,kind=self.catalog[p]
        rows=[];warning=''
        try:
            data,inner,d=self.params(p)
            check(Path(inner).stem==name,'使用共享参数表，暂不支持单独修改')
            rows=list(self.form(p,d))
        except (RuntimeError,ValueError) as e:warning=str(e)
        return dict(name=name,title=title,rows=rows,warning=warning,links=self.links[p])
    def update(self,p,edits):
        data,inner,d=self.params(p)
        _,name,_,_=self.catalog[p]
        check(Path(inner).stem==name,'共享参数表不可改写')
        src=self.read(INFO);info=byml(src)
        matches=[a for a in info['Actors'] if a.get('name')==name]
        check(len(matches)==1,'角色记录不唯一，请核对模组')
        actor=matches[0]
        rows={r[0]:r for r in self.form(p,d)}
        changes={}
        for i,text in edits:
            check(type(i)==int and i in rows and i not in changes,'无效属性')
            group,key,label,lo,hi,mirror=GEAR_FIELDS[i]
            param=d.objects[group].params[key]
            old=param.type()
            if rows[i][3]:
                check(text in [x[0] for x in rows[i][3]],label+' 无效')
                if key=='EffectType':param.v=oead.FixedSafeString32(text);actor[mirror]=text
                else:param.v=text=='True';actor[mirror]=text=='True'
            else:
                check(re.fullmatch(r'-?[0-9]{1,9}',text) and lo<=int(text)<=hi,label+' 请填写 '+rows[i][4]+' 的整数')
                unsigned=type(param.v)==oead.U32
                check(not unsigned or int(text)>=0,label+' 不能为负值')
                param.v=(oead.U32 if unsigned else oead.S32)(int(text))
                actor[mirror]=(oead.U32 if type(actor.get(mirror))==oead.U32 and int(text)>=0 else oead.S32)(int(text))
            check(param.type()==old,'属性类型不匹配')
            if str(param.v)!=rows[i][2]:changes[i]=str(param.v)
        check(changes,'没有属性变化')
        payload=bytes(d.to_binary());new=encode(info,src)
        verify=oead.aamp.ParameterIO.from_binary(payload)
        result=byml(new)
        again=next(a for a in result['Actors'] if a.get('name')==name)
        for i,value in changes.items():
            group,key,_,_,_,mirror=GEAR_FIELDS[i]
            check(str(verify.objects[group].params[key].v)==value==str(again[mirror]),'装备属性回读不一致')
        packed=self.replace(data,inner,payload)
        self.commit({p:packed,INFO:new},[(inner,len(payload)),(p.relative_to(p.parts[0]).with_suffix('.bactorpack').as_posix(),len(raw(packed))),('Actor/ActorInfo.product.byml',len(raw(new)))])
        return self.describe(p)

