from collections import Counter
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
def has_hook(home,hook):
    return (home/hook).is_file() or (home/'compat_pack'/hook).is_file()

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
        key=hashlib.sha256((sha(p)+sha(self.h.parent/'sw-manifest.txt')+sha(self.h/'SWMM/swmm.exe')+sha(self.h/'SWMM/settings.yml')+sha(Path(__file__))+sha(self.h/'swmm_mod.py')+n).encode()).hexdigest()
        folder=self.h/'cache-v2'/key
        cached=folder/'package.zip'
        stamp=folder/'sha256'
        if folder.is_symlink() or folder.is_junction() or stamp.is_symlink():raise ValueError('缓存目录异常')
        if cached.is_symlink():raise ValueError('不支持缓存链接')
        if os.environ.get('SW_REBUILD')=='1' or not (cached.is_file() and stamp.is_file() and sha(cached)==stamp.read_bytes().decode('ascii','ignore')):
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
        if hook:return dict(groups=[],info=('已安装专用适配器' if has_hook(self.h,hook) else '缺少专用适配器，请先安装对应补丁')+' · '+hook)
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
        if n not in options:return self.files(n)
        picks=check(self.inspect(n)['groups'],options[n])
        return [select(p,i,picks,self.work/(hashlib.sha256(n.encode()).hexdigest()+str(i)+'.zip')) for i,p in enumerate(self.files(n))]

    def audit(self,names,options):
        owners={};lines=[];params=[];inner={};versions={};masters=[];base={};opaque=0
        from engine import path,digest
        import conflicts
        groups_by_path={}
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
            if (root/'extracted').is_dir() and not (n.endswith('.swmm') and (root/'swmm-package.json').is_file()):
                for key,p in conflicts.resources(root,path).items():
                    groups_by_path.setdefault(key.casefold(),[]).append((n,key,p))
                    k=key[len('extracted/'):]
                    base.setdefault(k,n)
                    if k.startswith(('romfs/','aoc1/')):sources.setdefault(key,p)
                continue
            if n.endswith('.swmm'):native.append(n)
            else:bnps.append(n)
            if adapter(root):
                special.append(n)
                if not has_hook(self.h,adapter(root)):mark([n],'red')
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
        merged,questions,notes=conflicts.prepare(self.h,self.old,groups_by_path,self.work)
        sources.update(merged)
        for k in merged:mark([n for n,_,_ in groups_by_path[k.casefold()]],'yellow')
        report=notes+conflicts.analyze(self.h,self.old,{k:v for k,v in groups_by_path.items() if v[0][1] not in merged},mark)
        for n,k,v in masters:
            if k not in versions:mark([n],'red')
            lines.append('依赖  '+n+' → '+str(k)+'  要求 '+str(v)+'  检测到 '+versions.get(k,('', '未找到同名项'))[1])
        structured=set('pack sbactorpack sblarc ssarc sarc sbeventpack sbquestpack sbgamedata sbyml byml smubin bgdata srsizetable sbactorinfo sbmsg bxml bgparamlist bshop bdrop brecipe'.split())
        hits=[]
        priority=[n for _,batch in layer_order(bnps,native,special,options,names,bool(groups_by_path)) for n in batch][::-1]
        if priority:lines.insert(0,'附加包优先级（高 → 低）  '+' → '.join(priority))
        for k,mods in owners.items():
            chain=[n for n,_,_ in groups_by_path.get(('extracted/'+k).casefold(),[])]+[n for n in priority if n in mods]
            if len(chain)<2:continue
            if any(p is None for _,_,p in groups_by_path.get(('extracted/'+k).casefold(),[])):
                mark(chain,'red')
                hits.append('删除与附加包写入重叠  '+k+'  ｜  '+' ↔ '.join(chain))
                continue
            label='尝试合并' if k.rsplit('.',1)[-1].lower() in structured else '可能覆盖'
            if label=='尝试合并':shared.update(chain)
            else:mark(chain,'red')
            hits.append(label+'  '+k+'\n    '+' → '.join(chain))
        detail=[k+'  ·  '+' → '.join(d) for k,d in inner.items() if len(set(d.values()))>1]
        if detail:lines.append('包内同名资源内容不同  '+str(len(detail))+' 项（可能改动不同字段）\n'+'\n'.join(detail[:100]))
        if diffs:from ukparams import compare
        for member,items in diffs.items():
            if len(set(inner[member].values()))<2:continue
            try:
                changed,count,samples=compare(items)
                if changed:
                    mark(changed,'orange')
                    lines.append(member+'  参数差异 '+str(count)+' 处  '+' → '.join(n for n in names if n in changed)+'\n    '+'\n    '.join(samples))
            except Exception:
                uncertain.update(n for n,_,_ in items)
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
                    output=layers(self,sources,live,bnps,native,options,names)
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
        stats=Counter(badges.values())
        headline='阻止或需补丁 %d   ·   参数覆盖 %d   ·   试合并通过 %d   ·   待确认 %d   ·   未发现冲突 %d'%(stats['red'],stats['orange'],stats['yellow'],stats['unknown'],stats['green'])
        intro=[headline,'优先级从高到低：有底包时底包、SWMM / UKMM、BNP。无底包时附加包按列表从上到下。']
        if hits:report.append('附加包共享路径 %d 项。试合并仅验证能否生成资源。'%len(hits))
        return dict(choices=questions,badges=badges,info='\n'.join(intro+report+lines+hits[:600]+(['仅列前 600 条共享路径'] if len(hits)>600 else [])+['范围：当前所选模组与组件。高难组合、专用补丁、DLL 和游戏内行为仍需单独验证。']))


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
    from importlib import import_module
    for folder,module in [('blue_outfit_patch_v3','blue_outfit'),('blue_outfit_fixed_a2fc8549','blue_outfit'),('wiiu_three_adapter_v1','adapter')]:
        script=Path(folder)/(module+'.py')
        if not (home/script).is_file() and (home/'compat_pack'/script).is_file():
            handler=import_module('compat_pack.'+folder+'.'+module).adapt
            def wrapped(*args,previous=fn,apply=handler):return apply(previous,*args)
            fn=wrapped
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
    if index.is_file() and not index.is_symlink() and os.environ.get('SW_REBUILD')!='1':
        try:
            info=json.loads(index.read_bytes())
            if isinstance(info,dict) and info['key']==key and isinstance(info.get('files'),dict) and info['files'] and info.get('seal')==hashlib.sha256(json.dumps([key,info['files']],sort_keys=True).encode()).hexdigest():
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
            hashes={k:sha(p) for k,p in merged.items()}
            seal=hashlib.sha256(json.dumps([key,hashes],sort_keys=True).encode()).hexdigest()
            (new/'index.json').write_text(json.dumps(dict(key=key,files=hashes,seal=seal)))
            if root.exists():root.rename(stage/'obsolete-cache')
            new.rename(root)
        except OSError:pass
    return merged

def layer_order(bnps,native,special,options,order,base):
    # Saved plans store add-ons lowest first, so later changes win.
    known=set(bnps+native)
    seq=bnps+native if base or order is None else [n for n in order if n in known]
    if len(seq)!=len(known) or set(seq)!=known:raise ValueError('附加包顺序不完整')
    split=bool(special)
    batches=[]
    for n in seq:
        title='swmm' if n in native else 'special' if split and n in special else 'bnp'
        if not batches or title=="special" or title!=batches[-1][0]:batches.append((title,[]))
        batches[-1][1].append(n)
    return batches

def protect_base(session,protected,results,sources,live):
    from engine import digest
    # Global tables and system packs are reconciled by the dedicated resource
    # pass. For individual resources prefer the base only where changes collide.
    jobs=[]
    for k in sorted(protected.keys() & results.keys()):
        p=protected[k];q=results[k]
        if p and k.lower().endswith(('.pack','.ssarc','.srsizetable','.sblarc','/actorinfo.product.sbyml')):continue
        stock=(session.h/'original' if k in session.old['live'] else session.h.parent)/k
        baseline=session.old['original'].get(k) if k in session.old['live'] else digest(stock)
        if p and digest(p)==baseline:continue
        if p and baseline and k.lower().endswith(('.sbactorpack','.sbyml','.byml','.smubin','.sbeventpack','.sbquestpack','.bgparamlist','.bshop','.bdrop','.brecipe','.sstera')) and live[k]!=digest(p):
            ident=hashlib.sha256(k.encode()).hexdigest()
            dest=session.work/('priority-'+ident+stock.suffix)
            jobs.append(dict(key=k,names=['底包','附加包'],id=ident,inputs=list(map(str,[stock,p,q])),hashes=[baseline,digest(p),live[k]],output=str(dest),choices={}))
        sources[k]=p;live[k]=digest(p) if p else None
        del results[k]
    def merge(items):
        proc=subprocess.run([session.h/'ModStudio.exe'],input=(json.dumps(['merge',items])+'\n').encode(),capture_output=True,timeout=120,creationflags=subprocess.CREATE_NO_WINDOW,check=True)
        out=json.loads(proc.stdout)['data']
        if len(out)!=len(items):raise ValueError('底包优先级校验未完成')
        return out
    for start in range(0,len(jobs),48):
        batch=jobs[start:start+48]
        for attempt in range(2):
            if not batch:break
            retry=[]
            for job,answer in zip(batch,merge(batch)):
                if answer['ok']:
                    k=job['key'];p=Path(job['output'])
                    if not p.is_file():raise ValueError('未生成合并结果 '+k)
                    if digest(p)!=live[k]:
                        sources[k]=results[k]=p;live[k]=digest(p)
                elif not attempt and answer.get('questions'):
                    job['choices']={q['id']:0 for q in answer['questions']}
                    retry.append(job)
            batch=retry



def layers(session,sources,live,bnps,native,options,order=None):
    from engine import path,digest
    home=session.h;game=home.parent;old=session.old
    results={}
    special=[]
    for n in bnps:
        hook=adapter(session.lib/n)
        if hook:
            if not has_hook(home,hook):raise ValueError(n+' 需要先安装对应专用适配补丁')
            special.append(n)
    if sum('blue_outfit' in adapter(session.lib/n) for n in special)>1:raise ValueError('蓝色全服装只能选一份')
    protected=dict(sources)
    batches=layer_order(bnps,native,special,options,order, bool(protected))
    for index,(title,names) in enumerate(batches):
        stage=session.work/('layer-%d-%s'%(index,title));stage.mkdir()
        if title=='special' or (title=='bnp' and not any(n in options for n in names)):
            merged=legacy(home,game,old,sources,names,stage)
        else:
            if title=='bnp' and len(names)==29 and (home/'BNP/triple29/profile.json').is_file():
                raise ValueError('专用适配组合需保留 BNP 默认组件。请将要自选组件的普通 BNP 用「导入 SWMM」导入。')
            packages=[p for n in names for p in session.prepared(n,options)]
            merged=cached_layer(session,stage,title+str(index),packages,sources,live)
        for k,p in merged.items():
            if k.startswith(('extracted/romfs/logs/','extracted/aoc1/logs/')):continue
            path(game,k);sources[k]=p;live[k]=digest(p);results[k]=p
    if protected:protect_base(session,protected,results,sources,live)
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

def diagnose(home,old,lib):
    import re,datetime
    lines=['崩溃诊断  ·  只读分析','当前启用  '+(' + '.join(old['names']) or '原版')]
    if (home/'pending.json').exists():lines.append('上次切换未完成，请先恢复。')
    summary=old.get('switch_summary')
    if summary:lines.append('上次切换  核对 {checked} 项，写入 {written} 项，其中还原 {restored} 项，复用字段合并 {reused} 项。'.format(**summary))
    names=[n for n in old['names'] if Path(n).name==n and n not in ('.','..') and ':' not in n]
    aliases={}
    for k in old['live']:aliases.setdefault(Path(k).name.lower(),[]).append(k)
    crash=re.compile(r'\b(?:exception\s+(?:0x)?[0-9a-f]{8}|access violation|fatal(?: error)?|panic|unhandled exception|assertion failed|out of memory|device_lost|segmentation fault)\b',re.I)
    issue=re.compile(r'\[(?:error|fatal)\]|failed to (?:load|read|open)|not found|could not load|missing resource|decompress.*fail',re.I)
    found=False
    for log in (home.parent/'savagewind.log',home.parent/'savagewind.prev.log',home/'error.txt'):
        if not log.is_file():continue
        found=True
        size=log.stat().st_size
        with log.open('rb') as f:
            f.seek(max(0,size-2048*1024));raw=f.read().decode('utf-8-sig','replace').splitlines()
        lines+=['',log.name+'  ·  '+datetime.datetime.fromtimestamp(log.stat().st_mtime).strftime('%Y-%m-%d %H:%M')]
        if log.name=='error.txt':
            lines.extend(['最近一次管理器错误，可能已解决',*raw[-4:]]);continue
        fatal=[i for i,v in enumerate(raw) if crash.search(v)]
        errors=[i for i,v in enumerate(raw) if issue.search(v)]
        if not fatal and not errors:
            lines.append('日志末段没有匹配到常见异常。');continue
        lines.append('检测到异常信号' if fatal else '有资源或运行警告，未确认崩溃')
        if (home/'state.json').exists() and log.stat().st_mtime<(home/'state.json').stat().st_mtime:lines.append('日志早于当前方案，下面仅按当前文件比对。')
        hits=set()
        for i in sorted(set(fatal[-2:]+errors[-6:])):
            lines.append('    '+raw[i][:320])
            for line in raw[max(0,i-4):i+2]:
                for leaf in re.findall(r'[\w.-]+[.][a-z0-9_]{2,18}\b',line.lower()):
                    matches=aliases.get(leaf,[])
                    for k in matches:
                        if k.lower().removeprefix('extracted/') in line.lower().replace('\\','/') or len(matches)==1:hits.add(k)
        if not hits:lines.append('附近没有可对应到已加载资源的路径，不能据此判定具体模组。')
        for k in sorted(hits)[:18]:
            if '..' in Path(k).parts or not k.startswith('extracted/') or ':' in k:continue
            owners=[n for n in names if (lib/n/k).is_file()]
            lines.append('关联资源  '+k+'  ｜  '+('、'.join(owners) or '可能来自合并层或补丁，无法确认来源'))
    if not found:lines.append('尚未找到运行日志。')
    lines+=['','关联仅用于排查。建议保存当前方案，先关闭最近加入的附加包，逐项复测同一场景。']
    return dict(info='\n'.join(lines))


if __name__=='__main__':
    import engine
    home=engine.home
    try:
        request=json.loads(Path(sys.argv[1]).read_text('utf-8-sig'))
        if request['action']=='diagnose':
            Path(sys.argv[2]).write_text(json.dumps(diagnose(home,engine.read(engine.state),engine.mods)), 'utf8');sys.exit(0)
        if engine.pending.exists():raise ValueError('请先应用模组恢复中断的切换')
        with tempfile.TemporaryDirectory(dir=home) as t:
            session=Session(home,engine.read(engine.state),engine.mods,Path(t))
            if request['action']=='info':answer=session.inspect(request['name'])
            elif request['action']=='forecast':
                selected=list(request['names'])
                additions=[n for n in request['incoming'] if n not in selected]
                selected=selected+[n for n in additions if n.lower().endswith('.bnp')]
                answer=session.audit(selected,request['options'])
                summary=['导入预测 · 未勾选或应用新包','当前组合  '+(' + '.join(request['names']) or '原版')]
                for n in additions:
                    summary.append(n+'  ·  '+{'red':'存在冲突或缺少依赖','orange':'同一参数有不同取值','yellow':'隔离试合并通过','green':'清单未发现冲突','unknown':'信息不足，需核对'}.get(answer['badges'].get(n),'未识别'))
                answer['info']='\n'.join(summary)+'\n\n'+answer['info']
            else:answer=session.audit(request['names'],request['options'])
            Path(sys.argv[2]).write_text(json.dumps(answer,ensure_ascii=False),'utf8')
    except Exception as e:
        Path(sys.argv[2]).write_text(str(e),'utf8');sys.exit(1)

