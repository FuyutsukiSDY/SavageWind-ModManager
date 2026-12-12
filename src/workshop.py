"""Local UKMM/SWMM integration. Never modify a source archive or deploy via SWMM."""
import subprocess,hashlib,json,os,shutil,sys,tempfile,zipfile,_winapi
from pathlib import Path
import yaml
from swmm_mod import normalized,runner

def sha(p):
    with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()

def dump_tree(home,old,changes,dst):
    tree={}
    for k in set(old['live'])|set(changes):
        parts=k.split('/')
        if parts[:2] not in (['extracted','romfs'],['extracted','aoc1']):continue
        if any(not x or x in ('.','..') or ':' in x or '\\' in x for x in parts):raise ValueError(k)
        node=tree
        for part in parts[1:-1]:node=node.setdefault(part,{})
        node[parts[-1]]=changes[k] if k in changes else (home/'original'/k if old['original'][k] else None)
    def project(src,target,node):
        target.mkdir()
        for n in set(node)|({p.name for p in src.iterdir()} if src.is_dir() else set()):
            p=node.get(n,src/n);q=target/n
            if isinstance(p,dict):project(src/n,q,p)
            elif p is None:continue
            elif p.is_dir():_winapi.CreateJunction(str(p),str(q))
            else:
                try:os.link(p,q)
                except OSError:shutil.copyfile(p,q)
    dst.mkdir()
    for n in ('romfs','aoc1'):project(home.parent/'extracted'/n,dst/n,tree.get(n,{}))
    return dst

class Reader(yaml.SafeLoader):pass
Reader.add_constructor('!Specific',lambda loader,node:loader.construct_scalar(node))
def document(z,n):
    if z.getinfo(n).file_size>16000000:raise ValueError('清单过大')
    return yaml.load(z.read(n),Loader=Reader)

def groups(meta,i):
    seen=set()
    for group in meta.get('option_groups',[]):
        multi=group['type']=='Multiple'
        defaults=group.get('defaults',[]) if multi else [group.get('default')]
        items=[]
        for o in group['options']:
            p=o['path']
            if p in seen or not p or '..' in p.split('/') or ':' in p or '\\' in p or p.startswith('/'):raise ValueError('无效组件目录 '+p)
            seen.add(p)
            items.append(dict(id=str(i)+'/'+p,name=o['name'],hint=o.get('description') or '',checked=p in defaults,requires=o.get('requires',[])))
        if group['required'] and not any(o['checked'] for o in items):items[0]['checked']=True
        yield dict(name=meta['name']+' · '+group['name'],required=group['required'],multi=multi,items=items)

def check(gs,chosen):
    ids={o['id'] for group in gs for o in group['items']}
    if chosen is None:chosen=[o['id'] for group in gs for o in group['items'] if o['checked']]
    if set(chosen)-ids:raise ValueError('组件已变化，请重新选择组件')
    for g in gs:
        picks=[o for o in g['items'] if o['id'] in chosen]
        if (g['required'] and not picks) or (not g['multi'] and len(picks)>1):raise ValueError('请检查选择数量 '+g['name'])
        for o in picks:
            for req in o['requires']:
                if o['id'].split('/')[0]+'/'+str(req) not in chosen:raise ValueError(o['name']+' 需要 '+str(req))
    return chosen

def select(p,i,chosen,dest):
    with zipfile.ZipFile(p) as src:
        meta=document(src,'meta.yml')
        gs=list(groups(meta,i))
        if not gs:return p
        # Keep all tags and metadata. Only change defaults in a temporary package.
        text=src.read('meta.yml').decode('utf8')
        node=yaml.compose(text,Loader=Reader)
        field=next(v for k,v in node.value if k.value=='option_groups')
        edits=[]
        for group,g in zip(field.value,gs):
            picks=[o['id'].split('/',1)[1] for o in g['items'] if o['id'] in chosen]
            key='defaults' if g['multi'] else 'default'
            v=next(v for k,v in group.value if k.value==key)
            val=picks if g['multi'] else next(iter(picks),None)
            edits.append((v.start_mark.index,v.end_mark.index,json.dumps(val,ensure_ascii=False)))
        for a,b,t in reversed(edits):
            tail=text[a:b]
            text=text[:a]+t+tail[len(tail.rstrip()):]+text[b:]
        with zipfile.ZipFile(dest,'x',allowZip64=True) as dst:
            for item in src.infolist():
                if item.filename=='meta.yml':dst.writestr(zipfile.ZipInfo('meta.yml'),text)
                else:
                    with src.open(item) as f,dst.open(zipfile.ZipInfo(item.filename),'w',force_zip64=True) as out:shutil.copyfileobj(f,out)
    return dest

ADAPTERS={
    8467758:('1d068e463b6a6aba9f3ccd4d7f7a9df6a1459a9505d163d4865c56d477c21ef6','wiiu_three_adapter_v1/adapter.py'),
    241531604:('a2fc854908550fbace8554b2ef86cbfc851adfb68b3367adf12be7d686a67d16','blue_outfit_fixed_a2fc8549/blue_outfit.py'),
    240945032:('46f76a33a915ecdd9452f2abadba29286d83831c28ff0ee820516b9861b03f37','blue_outfit_patch_v3/blue_outfit.py')
}
def adapter(root):
    if root.suffix.lower()!='.bnp' or not root.is_file():return None
    entry=ADAPTERS.get(root.stat().st_size)
    if entry and sha(root)==entry[0]:return entry[1]

class Session:
    def __init__(self,home,old,lib,work):
        self.h=home;self.old=old;self.lib=lib;self.work=work;self.memo={}
    def files(self,n):
        if (self.h/'cache-v2').is_symlink() or (self.h/'cache-v2').is_junction():raise ValueError('缓存目录不能是链接')
        if Path(n).name!=n or ':' in n or n in ('','.','..'):raise ValueError('无效模组名')
        p=self.lib/n
        if p.is_symlink() or p.is_junction():raise ValueError('不支持模组链接')
        if n.endswith('.swmm'):return list(normalized(p))
        if p.suffix.lower()!='.bnp' or not p.is_file():raise ValueError('仅支持附加包 '+n)
        if n in self.memo:return self.memo[n]
        key=hashlib.sha256((sha(p)+sha(self.h.parent/'sw-manifest.txt')+sha(self.h/'SWMM/swmm.exe')+n).encode()).hexdigest()
        folder=self.h/'cache-v2'/key
        cached=folder/'package.zip'
        stamp=folder/'sha256'
        if folder.is_symlink() or folder.is_junction() or stamp.is_symlink():raise ValueError('缓存目录异常')
        if not (cached.is_file() and stamp.is_file() and sha(cached)==stamp.read_text()):
            dump=self.work/'clean'
            if not dump.exists():dump_tree(self.h,self.old,{},dump)
            w=self.work/key
            run=runner(self.h,self.h.parent,dump,w)
            run('install',p)
            f,=(w/'data/mods').glob('*.zip')
            folder.mkdir(parents=True,exist_ok=True)
            os.replace(f,cached);stamp.write_text(sha(cached))
        self.memo[n]=[cached]
        return [cached]
    def inspect(self,n):
        if Path(n).name!=n or ':' in n:raise ValueError('无效名称')
        hook=adapter(self.lib/n)
        if hook:return dict(groups=[],info=('已安装专用适配器' if (self.h/hook).exists() else '缺少专用适配器，请先安装对应补丁')+' · '+hook)
        gs=[];info=[]
        for i,p in enumerate(self.files(n)):
            with zipfile.ZipFile(p) as z:
                meta=document(z,'meta.yml')
                gs.extend(groups(meta,i))
                info.append(meta['name']+'  '+str(meta['version'])+'   '+str(meta.get('author') or ''))
        if n.endswith('.swmm'):
            reports=json.loads((self.lib/n/'swmm-package.json').read_bytes()).get('report',[])
            info.extend(str(x)[-1600:] for x in reports)
        return dict(groups=gs,info='\n'.join(info))
    def prepared(self,n,options):
        if n not in options:return self.files(n) if n.endswith('.swmm') else [self.lib/n]
        picks=check(self.inspect(n)['groups'],options[n])
        return [select(p,i,picks,self.work/(hashlib.sha256(n.encode()).hexdigest()+str(i)+'.zip')) for i,p in enumerate(self.files(n))]

    def audit(self,names,options):
        owners={};lines=[];params=[];inner={};versions={};masters=[];base={};opaque=0
        from engine import path,digest
        sources={};bnps=[];native=[]
        badges={n:'green' for n in names}
        def mark(names_,color):
            rank=['green','unknown','yellow','orange','red']
            for n in names_:
                if n in badges and rank.index(color)>rank.index(badges[n]):badges[n]=color
        special=[]
        diffs={}
        shared=set()
        uncertain=set()
        for n in names:
            if Path(n).name!=n or ':' in n or n in ('.','..',''):raise ValueError('无效名称')
            root=self.lib/n
            if root.is_symlink() or root.is_junction():raise ValueError('模组目录不能为链接')
            if (root/'extracted').is_dir():
                for p in (root/'extracted').rglob('*'):
                    if p.is_file():
                        k=p.relative_to(root/'extracted').as_posix()
                        if k in base:lines.append('底包冲突  '+k);mark([base[k],n],'red')
                        base[k]=n
                        if k.startswith(('romfs/','aoc1/')):sources['extracted/'+k]=path(root,'extracted/'+k)
                if (root/'remove.json').is_file():
                    for key in json.loads((root/'remove.json').read_bytes()):
                        path(root,key)
                        if key.startswith(('extracted/romfs/','extracted/aoc1/')):sources[key]=None
                continue
            if n.endswith('.swmm'):native.append(n)
            else:bnps.append(n)
            if adapter(root):
                special.append(n)
                if not (self.h/adapter(root)).is_file():mark([n],'red')
                lines.append(n+'  '+self.inspect(n)['info']+'（专用层，不参与通用清单检查）')
                continue
            try:
                chosen=check(self.inspect(n)['groups'],options.get(n))
                if n.lower().endswith('.bnp'):params.append([str(root),chosen])
                for i,p in enumerate(self.files(n)):
                    with zipfile.ZipFile(p) as z:
                        meta=document(z,'meta.yml')
                        if meta['name'] in versions:mark([n,versions[meta['name']][0]],'red');lines.append('同名模组，请检查是否重复  '+meta['name'])
                        versions[meta['name']]=(n,str(meta['version']))
                        masters.extend((n,k,v) for k,v in (meta.get('masters') or {}).items())
                        paths=set()
                        for part in ['']+['options/'+x.split('/',1)[1]+'/' for x in chosen if x.startswith(str(i)+'/')]:
                            manifest=document(z,part+'manifest.yml')
                            for section,prefix in [('content','romfs/'),('aoc','aoc1/')]:
                                for rel in manifest.get(section,[]):
                                    if not rel.startswith('logs/'):paths.add(prefix+rel)
                        for f in z.infolist():
                            rel=f.filename
                            if rel.startswith('options/'):
                                parts=rel.split('/',2)
                                if len(parts)!=3 or str(i)+'/'+parts[1] not in chosen:continue
                                rel=parts[2]
                            if rel.startswith(('Actor/','Model/','Map/','Message/')) and rel not in ('manifest.yml','meta.yml'):
                                inner.setdefault(rel,{})[n]=(f.CRC,f.file_size)
                                if rel.endswith(('.baiprog','.bgparamlist','.bas','.bshop','.bdrop','.brecipe','.bphysics','.baslist','.bmodellist')):
                                    diffs.setdefault(rel,[]).append((n,p,f.filename))
                        for k in sorted(paths):owners.setdefault(k,[]).append(n)
                        lines.append('清单  '+n+'   '+str(len(paths))+' 项  '+str(meta['version']))
            except Exception as e:
                opaque+=1;uncertain.add(n);mark([n],'unknown');lines.append('需专用适配或无法解析  '+n+'  '+str(e)[-300:])
        for n,k,v in masters:
            if k not in versions:mark([n],'red')
            lines.append('依赖  '+n+' → '+str(k)+'  要求 '+str(v)+'  检测到 '+versions.get(k,('', '未找到同名项'))[1])
        structured=set('pack sbactorpack sblarc ssarc sarc sbeventpack sbquestpack sbgamedata sbyml byml smubin bgdata srsizetable sbactorinfo sbmsg bxml bgparamlist bshop bdrop brecipe'.split())
        hits=[]
        for k,mods in owners.items():
            chain=([base[k]] if k in base else [])+list(dict.fromkeys(mods))
            if len(chain)<2:continue
            label='尝试合并' if k.rsplit('.',1)[-1].lower() in structured else '可能覆盖'
            if label=='尝试合并':shared.update(chain)
            else:mark(chain,'red')
            hits.append(label+'  '+k+'\n    '+' → '.join(chain))
        detail=[k+'  ·  '+' → '.join(d) for k,d in inner.items() if len(set(d.values()))>1]
        if detail:lines.append('包内同名资源内容不同  '+str(len(detail))+' 项（可能改动不同字段）\n'+'\n'.join(detail[:100]))
        from ukparams import compare
        for member,items in diffs.items():
            if len(set(inner[member].values()))<2:continue
            try:
                changed,count=compare(items)
                if changed:
                    mark(changed,'orange')
                    lines.append(member+'  参数差异 '+str(count)+' 处  '+' → '.join(n for n in names if n in changed))
            except Exception:
                lines.append('未能比较包内参数  '+member)
        if params:
            req=self.work/'params.json';out=self.work/'params.txt'
            req.write_text(json.dumps(params),'utf8')
            rc=subprocess.run([self.h/'gameplay/params.exe',req,out],capture_output=True,creationflags=subprocess.CREATE_NO_WINDOW)
            if rc.returncode:mark(bnps,'unknown');lines.append('参数日志检查未完成')
            elif out.stat().st_size:
                result=json.loads(out.read_bytes())
                mark(result['orange'],'orange');mark(result['errors'],'unknown')
                lines.insert(0,result['text'].replace('\\n','\n'))
        if shared or special or 'orange' in badges.values():
            if 'red' not in badges.values():
                try:
                    live={k:digest(p) if p else None for k,p in sources.items()}
                    output=layers(self,sources,live,bnps,native,options)
                    if not output:raise ValueError('未生成资源')
                    mark(shared|set(special),'yellow')
                    lines.insert(0,'隔离试合并成功，生成 '+str(len(output))+' 项资源。未写入游戏目录。')
                    for k in owners:
                        if len(set(owners[k]))+(k in base)>1 and 'extracted/'+k not in output:
                            for n in owners[k]+([base[k]] if k in base else []):
                                if badges[n]=='yellow':badges[n]='unknown'
                except Exception as ex:
                    mark(shared|set(special)|{n for n in names if badges[n]=='orange'},'red')
                    lines.insert(0,'试合并失败，涉及的组合需检查\n'+str(ex)[-700:])
            else:mark(shared|set(special),'unknown')
        for n in uncertain:
            if badges[n]!='red':badges[n]='unknown'
        if opaque:
            for n in badges:
                if badges[n]=='green':badges[n]='unknown'
        return dict(badges=badges,info='共享资源 '+str(len(hits))+' 项    未解析 '+str(opaque)+' 包\n详情按生效顺序列出，箭头指向高优先级。字段检查覆盖可读的 BNP 参数日志和部分 UKMM 动作、角色参数。专用补丁和 DLL 需另行验证。\n\n'+'\n'.join(lines+hits[:600])+('\n仅展示前 600 项' if len(hits)>600 else ''))

def legacy(home,game,old,sources,names,stage):
    import bridge
    fn=bridge.merge
    code=(home/'bridge.py').read_text('utf-8-sig')
    if (home/'blue_outfit_fixed_a2fc8549/blue_outfit.py').is_file() and 'import adapt' not in '\n'.join(l for l in code.splitlines() if 'blue_outfit_fixed_a2fc8549' in l):
        from blue_outfit_fixed_a2fc8549.blue_outfit import adapt as blue
        def with_blue(*args,previous=fn):return blue(previous,*args)
        fn=with_blue
    if (home/'wiiu_three_adapter_v1/adapter.py').is_file() and 'wiiu_three_adapter_v1' not in code:
        from wiiu_three_adapter_v1.adapter import adapt as trio
        def with_trio(*args,previous=fn):return trio(previous,*args)
        fn=with_trio
    return fn(home,game,old,sources,names,stage,False)


def cached_layer(session,stage,title,packages,sources,live):
    from bridge import merge_packaged
    from engine import path
    h=session.h
    root=h/'cache-v2'/title
    # A downstream layer depends on the exact base and every preceding output.
    parts=[sha(h.parent/'sw-manifest.txt'),sha(h/'SWMM/swmm.exe'),sha(h/'SWMM/settings.yml'),
           sha(Path(__file__)),sha(h/'bridge.py'),sha(h/'swmm_mod.py'),
           sorted(live.items()),[(f.name,sha(f)) for f in packages]]
    key=hashlib.sha256(json.dumps(parts).encode()).hexdigest()
    index=root/'index.json'
    if root.parent.is_symlink() or root.parent.is_junction() or root.is_symlink() or root.is_junction():raise ValueError('缓存目录不能是链接')
    if index.is_file():
        try:
            info=json.loads(index.read_bytes())
            if info['key']==key and info['files']:
                rows={k:path(root,k) for k in info['files'] if k.startswith(('extracted/romfs/','extracted/aoc1/'))}
                if len(rows)==len(info['files']) and all(sha(p)==info['files'][k] for k,p in rows.items()):
                    return rows
        except (OSError,ValueError,TypeError,KeyError):pass
    merged=merge_packaged(h,h.parent,session.old,sources,[],stage,native=True,packages=packages)
    merged={k:p for k,p in merged.items() if not k.startswith(('extracted/romfs/logs/','extracted/aoc1/logs/'))}
    if not merged:raise ValueError('没有可加载的资源')
    if sum(p.stat().st_size for p in merged.values())<min(512*1024**2,shutil.disk_usage(h).free//4):
        try:
            root.parent.mkdir(exist_ok=True)
            new=stage/'layer-cache'
            for k,p in merged.items():
                q=path(new,k);q.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(p,q)
            (new/'index.json').write_text(json.dumps(dict(key=key,files={k:sha(p) for k,p in merged.items()})))
            if root.exists():root.rename(stage/'obsolete-cache')
            new.rename(root)
        except OSError:pass
    return merged

def layers(session,sources,live,bnps,native,options):
    from engine import path,digest
    home=session.h;game=home.parent;old=session.old
    results={}
    special=[]
    for n in bnps:
        hook=adapter(session.lib/n)
        if hook:
            if not (home/hook).is_file():raise ValueError(n+' 需要先安装对应专用适配补丁')
            special.append(n)
    if sum('blue_outfit' in adapter(session.lib/n) for n in special)>1:raise ValueError('蓝色全服装只能选一份')
    split=bool(special and any(n in options for n in bnps))
    for title,names in [('bnp',[n for n in bnps if not split or n not in special]),('special',special if split else []),('swmm',native)]:
        if not names:continue
        stage=session.work/('layer-'+title);stage.mkdir()
        if title=='special' or (title=='bnp' and not any(n in options for n in names)):
            merged=legacy(home,game,old,sources,names,stage)
        else:
            if title=='bnp' and len(names)==29 and (home/'BNP/triple29/profile.json').is_file():
                raise ValueError('专用适配组合需保留 BNP 默认组件。请将要自选组件的普通 BNP 用「导入 SWMM」导入。')
            packages=[p for n in names for p in session.prepared(n,options)]
            merged=cached_layer(session,stage,title,packages,sources,live)
        for k,p in merged.items():
            if k.startswith(('extracted/romfs/logs/','extracted/aoc1/logs/')):continue
            path(game,k);sources[k]=p;live[k]=digest(p);results[k]=p
    return results

def export(session,base,results,target):
    if not results:raise ValueError('请先勾选需要导出的附加包')
    if target.exists() or target.suffix.lower()!='.zip':raise ValueError('请选择未使用的 ZIP 文件名')
    w=session.work/'export';w.mkdir()
    root=w/'layers'
    dump=dump_tree(session.h,session.old,base,w/'dump')
    for k,p in results.items():
        if not k.startswith(('extracted/romfs/','extracted/aoc1/')) or not p:raise ValueError('不支持导出删除项或程序补丁')
        _,kind,rel=k.split('/',2)
        original=dump/kind/rel
        if original.exists() and sha(original)==sha(p):continue
        out=root/('01007EF00011E000' if kind=='romfs' else '01007EF00011F001')/'romfs'/rel
        out.parent.mkdir(exist_ok=True,parents=True)
        shutil.copyfile(p,out)
    if not root.exists():raise ValueError('没有新增或修改的资源')
    meta=w/'meta.yml'
    meta.write_text('api: 0.17.1\nname: '+json.dumps(target.stem,ensure_ascii=False)+'\nversion: 1.0.0\nauthor: ""\ncategory: Other\ndescription: "Savage Wind 2.0"\nplatform: !Specific Switch\nurl: null\noption_groups: []\nmasters: {}\n','utf8')
    run=runner(session.h,session.h.parent,dump,w/'pack')
    run('package',root,w/'output.zip',meta)
    f,=w.glob('*.zip')
    with zipfile.ZipFile(f) as z:
        manifest=document(z,'manifest.yml')
        if not any(manifest.get(key) for key in ('content','aoc')) or z.testzip():raise ValueError('导出包校验失败')
    with tempfile.NamedTemporaryFile(dir=target.parent,delete=False) as temp:
        tmp=Path(temp.name)
        with f.open('rb') as stream:shutil.copyfileobj(stream,temp)
    try:tmp.rename(target)
    finally:tmp.unlink(missing_ok=True)

if __name__=='__main__':
    import engine
    home=engine.home
    try:
        request=json.loads(Path(sys.argv[1]).read_text('utf-8-sig'))
        if engine.pending.exists():raise ValueError('请先应用模组恢复中断的切换')
        with tempfile.TemporaryDirectory(dir=home) as t:
            session=Session(home,engine.read(engine.state),engine.mods,Path(t))
            if request['action']=='info':answer=session.inspect(request['name'])
            else:answer=session.audit(request['names'],request['options'])
            Path(sys.argv[2]).write_text(json.dumps(answer,ensure_ascii=False),'utf8')
    except Exception as e:
        Path(sys.argv[2]).write_text(str(e),'utf8');sys.exit(1)

