"""Rebuild verified SW 0.6 game-code patches for the legacy x64 CPU profile."""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import hashlib
import json
import os
import struct
import subprocess

from autodll import decode
from trio_rebuild import SOURCES, portable_object, apply_delta

IDENTITY = b'6b368760feeef2a0'
STOCK = 'c2ebbf348e76f60bb071aa717d5e6eea497540f775a1d05be3afb75ded1ce0b1'
KEY = 'extracted/swgame.dll'


def sha(data):
    return hashlib.sha256(data).hexdigest()


def build(game, home, scratch, variant):
    recipes = home / 'cpu06'
    specs = json.loads((recipes / 'objects.json').read_bytes())
    known = json.loads((recipes / 'results.json').read_bytes())
    cache = home / 'dll-builds' / STOCK
    cache.mkdir(parents=True, exist_ok=True)
    target = cache / (known[variant] + '.dll')
    if target.is_file() and sha(target.read_bytes()) == known[variant]:
        return target
    gen = game / 'swgen/swgen.exe'
    zig = game / 'zig/zig.exe'
    inc = game / 'gamelib-src'
    rt = game / 'zig/rt'
    exefs = game / 'extracted/exefs'
    def run(*args):
        proc = subprocess.run(args, cwd=scratch, capture_output=True, creationflags=subprocess.CREATE_NO_WINDOW)
        if proc.returncode:
            raise ValueError('兼容 CPU 编译失败：' + proc.stderr.decode('utf8','replace')[-500:])
    run(gen, 'layout', exefs, scratch)
    sources = [inc/'gamelib_entry.c', scratch/'layout.c']
    for module in ('main', 'sdk', 'subsdk0'):
        directory = scratch / module
        run(gen, module, exefs/module, scratch/'layout.txt', directory,
            *(['--hle', inc/'hle_symbols.txt'] if module != 'main' else []), '--locals')
        sources.extend(sorted(directory.rglob('*.c')))
    if len(sources) != 1060:
        raise ValueError('游戏代码单元数量与 CPU 兼容方案不符')
    def compile_unit(item):
        index, source = item
        out = scratch / (str(index)+'.o')
        run(zig, 'cc', '-O1', '-fno-strict-aliasing', '-Wno-return-type', '-Wno-unused-label',
            '-fvisibility=hidden', '-D_FILE_OFFSET_BITS=64', '-mcpu=x86_64', '-Xclang', '-O1',
            '-fno-vectorize', '-fno-slp-vectorize', '-g0', '-fomit-frame-pointer',
            '-I'+str(inc), '-DGAMELIB_ID="'+IDENTITY.decode()+'"', '-c', source, '-o', out)
        return out
    with ThreadPoolExecutor(min(6,os.cpu_count() or 1)) as pool:
        objects = list(pool.map(compile_unit, enumerate(sources)))
    for name in ('solo','relic','trio'):
        if name == 'relic':
            output = bytearray(solo)
        else:
            pairs = specs[name]
            ordered = list(objects)
            for rel, (before, after, delta) in pairs.items():
                i = sources.index(scratch/rel)
                original = portable_object(objects[i].read_bytes())
                if sha(original) != before:
                    raise ValueError('CPU 编译对象与方案不匹配：'+rel)
                result = apply_delta(original,(recipes/delta).read_bytes())
                if sha(result) != after:
                    raise ValueError('CPU 对象补丁校验失败：'+rel)
                ordered[i] = scratch/(name+'-'+str(i)+'.o')
                ordered[i].write_bytes(result)
            rsp = scratch/'cpu06.rsp'
            rsp.write_text('\n'.join('"'+p.as_posix()+'"' for p in ordered), 'utf8')
            dll = scratch/'swgame.dll'
            run(zig,'lld-link','@'+str(rt/'link.rsp'),'-LIBPATH:'+str(rt),'-TIMESTAMP:0',
                '-OUT:'+str(dll),'@'+str(rsp),game/'savagewind.dll.a')
            output = bytearray(dll.read_bytes())
        if name == 'solo':
            solo = output
        if name == 'trio':
            for pos,old,new in known['trio_edits']:
                old=bytes.fromhex(old)
                if output[pos:pos+len(old)]!=old:
                    raise ValueError('三合一附加修复与本机构建不符')
                output[pos:pos+len(old)]=bytes.fromhex(new)
        if name != 'solo':
            _,values,sites=decode(output)
            if values != [200,0xf00000,0x300000,0x100000]:
                raise ValueError('资源初始容量不符')
            for pos,v in zip(sites[1:],(0x1800000,0x600000,0x200000)):
                struct.pack_into('<I',output,pos,v)
        if sha(output)!=known[name]:
            raise ValueError('CPU 兼容 DLL 成品校验失败：'+name)
        tmp=cache/(known[name]+'.tmp')
        tmp.write_bytes(output)
        os.replace(tmp,cache/(known[name]+'.dll'))
    return target


def integrate(home,game,old,sources,live,scratch):
    def original(key):
        return (home/'original' if key in old['live'] else game)/key
    ident=original(KEY+'.id')
    if not ident.is_file() or ident.read_bytes().strip()!=IDENTITY or not sources.get(KEY):
        return ''
    blob=original(KEY).read_bytes()
    base,unused,sites=decode(blob)
    if base!=STOCK or blob.count(IDENTITY)!=1:
        raise ValueError('CPU 兼容版原始 DLL 与构建标识不一致')
    requested=live[KEY]
    variants=dict(SOURCES)
    variants['504c7ce456ea495d578d2f89dc85c4d3dd2d8b993bb64652a2a635d93eb54aa6']=('solo','第二荒野')
    if requested in variants:
        variant,label=variants[requested]
        output=build(game,home,scratch,variant)
    else:
        donor=sources[KEY].read_bytes()
        normalized,values,_=decode(donor)
        if normalized not in (STOCK,'9eeab4c75589ee78a2f8410aec570345b750d7537eed647c0bf00a572bdac58d'):
            raise ValueError('此模组的 DLL 尚无已验证的旧 CPU 配方')
        result=bytearray(blob)
        for pos,value in zip(sites,values):
            struct.pack_into('<I',result,pos,value)
        if decode(result)[:2]!=(STOCK,values):
            raise ValueError('旧 CPU 容量补丁校验失败')
        output=scratch/'cpu-capacity.dll'
        output.write_bytes(result)
        label='模组容量'
    sources[KEY]=output
    live[KEY]=sha(output.read_bytes())
    for k in list(sources):
        if k==KEY+'.id':
            sources.pop(k);live.pop(k,None)
    return '已自动识别旧 CPU 兼容构建，'+label+' DLL 已按本机方案校验并启用。'
