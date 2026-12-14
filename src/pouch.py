"""Local verified capacity profiles. No changes to save data."""
import hashlib,json,os,shutil,struct,subprocess,time,zlib
from pathlib import Path
ACTOR='extracted/romfs/Actor/ActorInfo.product.sbyml'
DLL='extracted/swgame.dll'
BOOT='extracted/romfs/Pack/Bootup.pack'
TABLE='extracted/romfs/System/Resource/ResourceSizeTable.product.srsizetable'
def sha(p):
    with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def check_save(p,k):
    b=p.read_bytes()
    crc=zlib.crc32(b'PorchItem')
    words=b''.join(v for h,v in struct.iter_unpack('<I4s',b[12:12+((len(b)-12)//8)*8]) if h==crc)
    if not words or len(words)%64:raise ValueError('无法验证背包 '+str(p))
    items=[words[i:i+64].split(b'\0')[0] for i in range(0,len(words),64)]
    if k==0:
        if any(items[420:]):raise ValueError('存档在第 420 格之后仍有物品，已停止还原 '+str(p))
        return
    for label,prefix,limit in [('近战',(b'Weapon_Sword_',b'Weapon_Lsword_',b'Weapon_Spear_'),k),('弓',b'Weapon_Bow_',k),('盾',b'Weapon_Shield_',k),('防具',b'Armor_',208 if k==200 else 400),('物品总数',b'',1024)]:
        count=sum(1 for n in items if n and n.startswith(prefix))
        if count>limit:raise ValueError(f'{p.parent.parent.name}/{p.parent.name} {label}已有 {count} 件，上限 {limit}，已停止切换。')
def stack_profile(home,game,old):
    import trio_rebuild as tr, tempfile
    index=home/'trio07/stack.json'
    if not index.is_file() or not (game/(DLL+'.id')).is_file():return None
    db=json.loads(index.read_bytes())
    ident=(game/(DLL+'.id')).read_text().strip()
    rec=next((r for r in db['cpus'].values() if r['id']==ident),None)
    if rec is None:return None
    native=(home/'original' if DLL in old['live'] else game)/DLL
    blob=native.read_bytes()
    original=tr.sha(blob)
    if DLL in old['live'] and old['original'].get(DLL)!=original:
        raise ValueError('原版 DLL 备份与应用记录不一致，请保留备份并核对游戏版本。')
    if original==rec['native']:return db,rec
    # A stock PE contains the player's own link time. Only normalize the
    # timestamp for comparison, never write the normalized bytes to disk.
    tr.pe_timestamp(blob)
    offset=struct.unpack_from('<I',blob,60)[0]+8
    stamp={'82b4531e3d8307d8':1796605103,'4b84ee9f4e2915de':1797073249}.get(ident)
    normalized=hashlib.sha256()
    normalized.update(memoryview(blob)[:offset])
    if stamp is not None:normalized.update(struct.pack('<I',stamp))
    normalized.update(memoryview(blob)[offset+4:])
    if stamp is None or normalized.hexdigest()!=rec['native']:
        # A different link order must reproduce the original byte for byte.
        with tempfile.TemporaryDirectory(dir=home,prefix='verify-pouch-') as tmp:
            tr.verify_stock(home,game,Path(tmp),blob,ident)
    return db,dict(rec,native=original)

def stack_image(home,game,scratch,db,rec,requested,k):
    import trio_rebuild as tr
    group=db['requests'].get(sha(requested) if requested else 'none')
    if not group:raise ValueError('未识别底包 DLL，不能安全套用背包扩容。')
    title=group+str(k)
    rule=rec['rules'][title]
    folder=home/'pouch-local'
    if folder.is_symlink() or folder.is_junction():raise ValueError('扩容目录不能为链接')
    folder.mkdir(exist_ok=True)
    dest=folder/('stack-'+rule['result']+'.dll')
    if dest.is_symlink():raise ValueError('扩容文件不能为链接')
    if not dest.is_file() or sha(dest)!=rule['result']:
        pairs=rule['pairs']
        objs=tr.object_index(game/'cache/gamecode',pairs)
        resolved={name:pairs[stem] for name,stem,digest in objs if stem in pairs and digest==pairs[stem][0]}
        if len(resolved)!=len(pairs) or len({v[1] for v in resolved.values()})!=len(pairs):
            raise ValueError('本机扩容所需编译缓存不完整，请先用同版本原版完成编译。')
        stage=scratch/'stack-link';stage.mkdir()
        profile=dict(filename='swgame.dll',pairs=resolved,canonical=True,budget=True,result=rule['result'])
        image=tr.rebuild(home,game,stage,profile,rec['id'])
        tmp=stage/'verified.dll';tmp.write_bytes(image)
        if sha(tmp)!=rule['result']:raise ValueError('物品堆叠回读校验失败')
        os.replace(tmp,dest)
    return dest

def excess_materials(game):
    for p in (game/'save').glob('save_*/*/game_data.sav'):
        b=p.read_bytes();raw=bytearray();values=[]
        for key,v in struct.iter_unpack('<II',b[12:12+((len(b)-12)//8)*8]):
            if key==0x5f283289:raw.extend(struct.pack('<I',v))
            elif key==zlib.crc32(b'PorchItem_Value1'):values.append(v)
        if not raw or len(raw)!=len(values)*64:raise ValueError('无法核对存档材料数量 '+str(p))
        for i,v in enumerate(values):
            n=bytes(raw[64*i:64*i+64]).split(b'\0')[0]
            if v>999 and n.startswith(('Item_'.encode(),b'Animal_Insect_',b'BeeHome',b'Animal_Fish_')):
                return str(p.parent.relative_to(game/'save'))+'  '+n.decode('ascii','replace')+' × '+str(v)
    return ''


def prepare(home,old,sources,live,scratch,ref,k,enabled,overlays,stack=None):
    game=home.parent
    folder=home/'pouch-local'
    def current(key):
        return sources.get(key,(home/'original' if key in old['live'] else game)/key)
    if old.get('capacity') and not enabled:
        for p in (game/'save').glob('save_*/*/game_data.sav'):check_save(p,0)
    if enabled:
        if k not in (100,200):raise ValueError('无效的容量方案')
        if stack is None:stack=stack_profile(home,game,old)
        if stack:
            db,rec=stack
            requested=ref.get(DLL)
            patch=stack_image(home,game,scratch,db,rec,requested,k)
            digest=sha(patch);file=patch.name;manifest=rec
        else:
            manifest=json.loads((folder/'profiles.json').read_bytes())
            native=(home/'original' if DLL in old['live'] else game)/DLL
            if sha(native)!=manifest['native'] or (game/(DLL+'.id')).read_text().strip()!=manifest['id']:
                raise ValueError('当前 CPU 构建与扩容配置不匹配，请重新适配。')
            requested=ref.get(DLL)
            recipe=manifest['requests'].get(sha(requested) if requested else 'none')
            if not recipe:raise ValueError('没有与此 DLL 匹配的扩容配置')
            file=recipe+str(k)+'.dll'
            patch=folder/file
            digest=sha(patch)
            if digest!=manifest['files'][file]:raise ValueError('容量补丁校验失败')
        for save in (game/'save').glob('save_*/*/game_data.sav'):check_save(save,k)
        proof=home/'dll-ports'
        proof.mkdir(exist_ok=True)
        (proof/(digest+'.json')).write_text(json.dumps([manifest['native'],sha(requested) if requested else None,'pouch-'+file]),'utf8')
        sources[DLL]=patch
        live[DLL]=digest
    if enabled or overlays:
        boot,table=(current(n) for n in (BOOT,TABLE))
        out=scratch/'capacity'
        actors=[ref[ACTOR],current(ACTOR)] if overlays and current(ACTOR)!=ref[ACTOR] else []
        proc=subprocess.run([home/'pouch_resources.exe',boot,table,ref.get(BOOT,boot),ref.get(TABLE,table),out,str(k if enabled else 0),*actors],capture_output=True,creationflags=subprocess.CREATE_NO_WINDOW,env=dict(os.environ,PYTHONUTF8='1'))
        if proc.returncode:raise ValueError('背包或资源表校验失败 '+proc.stderr.decode('utf8','replace')[-450:])
        for n in ([BOOT,TABLE,ACTOR] if (out/Path(ACTOR).name).exists() else [BOOT,TABLE]):
            sources[n]=out/Path(n).name
            live[n]=sha(sources[n])
    if old.get('capacity',0)!=(k if enabled else 0) or bool(old.get('stack9999'))!=bool(enabled and stack):
        dest=home/'SaveBackups'/('capacity-'+str(time.time_ns()))
        for p in (game/'save').glob('save_*/*/game_data.sav'):
            target=dest/p.relative_to(game/'save')
            target.parent.mkdir(exist_ok=True,parents=True)
            shutil.copy2(p,target)
            if sha(p)!=sha(target):raise IOError('存档备份校验失败')
    return k if enabled else 0

