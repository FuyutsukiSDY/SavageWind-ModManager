"""Exact-build Second Wind + Linkle + Relics reconstruction from local compiler objects."""
from pathlib import Path
import hashlib,struct,bz2,json,subprocess
SOURCE='99c39b87002d4dbdd7501002b4de414b21ab352e695d765d08fa1105dacb6cc7'
BASE='62d8d42395ff61739af29537e959b8b32b12f5aab496767851c077c8060ff9fb'
RESULT='ec8d960ee74be455a2d38857105275ecdba5a77fed22ffb99951d80fc9460ae7'
def sha(b):return hashlib.sha256(b).hexdigest()
def number(buf,i):
    v=struct.unpack_from('<Q',buf,i)[0];return -(v&0x7fffffffffffffff) if v>>63 else v
def apply_delta(base,delta):
    assert delta[:8]==b'BSDIFF40'
    c,d,n=(number(delta,j) for j in (8,16,24));assert 0<n<16*1024*1024 and c>=0 and d>=0
    ctrl=bz2.decompress(delta[32:32+c]);diff=bz2.decompress(delta[32+c:32+c+d]);extra=bz2.decompress(delta[32+c+d:])
    out=bytearray();a=i=j=0
    for pos in range(0,len(ctrl),24):
        x,y,z=(number(ctrl,pos+k) for k in (0,8,16));assert 0<=x<=n-len(out) and 0<=y<=n-len(out)-x
        for t in range(x):
            old=base[a+t] if 0<=a+t<len(base) else 0
            out.append((old+diff[i+t])&255)
        out.extend(extra[j:j+y]);i+=x;j+=y;a+=x+z
    assert len(out)==n and i==len(diff) and j==len(extra)
    return bytes(out)
SOURCES = {
    SOURCE: ('trio', '三合一'),
    '22a46b7b2c2d003b878a212020340c498a10c441123c1bf54454e37a5a0de309': ('solo', '第二荒野'),
    '9e1958aad05d72b47872f2d1ed83f713e6f9402894732aa1b0fd7a017cc177af': ('relic', '第二荒野＋遗迹'),
}

def rebuild(home,game,scratch,profile,build_id):
    from autodll import port
    rec = home / 'trio07'
    pairs = profile['pairs']
    cache = game / 'cache/gamecode'
    objs=sorted(cache.glob('*.o'));cc=game/'zig/zig.exe';rt=game/'zig/rt'
    if len(objs)!=1094 or not cc.is_file():raise ValueError('第二荒野系列重编需要此构建的完整编译缓存和 Zig。请先用原版启动器完成游戏编译。')
    ordered=[];done=set()
    for obj in objs:
        if obj.name in pairs:
            raw=obj.read_bytes();before,after,delta=pairs[obj.name]
            if sha(raw)!=before:raise ValueError('模组编译缓存与已验证版本不一致：'+obj.name)
            code=apply_delta(raw,(rec/delta).read_bytes())
            if sha(code)!=after:raise ValueError('模组补丁校验失败')
            done.add(obj.name);obj=scratch/obj.name;obj.write_bytes(code)
        ordered.append('"'+obj.as_posix()+'"')
    if done!=set(pairs):raise ValueError('缺少第二荒野系列重编所需的目标文件。')
    def run(*args):
        proc=subprocess.run([cc,*args],cwd=scratch,capture_output=True,creationflags=subprocess.CREATE_NO_WINDOW)
        if proc.returncode:raise ValueError('第二荒野系列重编失败：'+proc.stderr.decode('utf8','replace')[-600:])
    inc=game/'gamelib-src';entry=scratch/'entry.o';rsp=scratch/'trio.rsp';out=scratch/profile['filename']
    rsp.write_text('\n'.join(ordered),'utf8')
    run('cc','-O1','-DGAMELIB_ID="'+build_id+'"','-I'+str(inc),'-c',inc/'gamelib_entry.c','-o',entry)
    run('lld-link','@'+str(rt/'link.rsp'),'-TIMESTAMP:1796594883','-LIBPATH:'+str(rt),'-OUT:'+str(out),entry,'@'+str(rsp),game/'savagewind.dll.a')
    b=out.read_bytes()
    if profile['budget']:
        b=port(b,'budget')
    if sha(b)!=profile['result']:raise ValueError('第二荒野系列重编的 DLL 与已实测版本不同，已停止安装。')
    return b
