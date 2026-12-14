"""Build the manager and the installer on Windows with Python 3.9+ and .NET Framework 4.x."""
import hashlib, json, os, re, subprocess, zipfile
from pathlib import Path
base=Path(__file__).resolve().parent
src=base/'src'
out=base/'out'
out.mkdir(exist_ok=True)
deps=base/'manager-dependencies.zip'
def sha(p): return hashlib.sha256(p.read_bytes()).hexdigest()
import sys
subprocess.run([sys.executable,'-B',str(base/'test_compat07.py')],check=True)
from build_map import build_map
map_file=build_map(base,out)
assert sha(deps)==(base/'dependencies.sha256').read_text().strip(), 'Dependency archive does not match'
net=Path(os.environ['WINDIR'])/'Microsoft.NET/Framework64/v4.0.30319'
v=(src/'version.txt').read_text(encoding='utf-8-sig').strip()
assert re.fullmatch(r'(?:0|[1-9][0-9]*)\.(?:0|[1-9][0-9]*)',v)
repo=(src/'default-repository.txt').read_text(encoding='utf-8-sig').strip()
assert not repo or re.fullmatch(r'[\w-]+/[\w.-]+',repo)
pub=(src/'public.xml').read_text().strip()
assert '<D>' not in pub
(out/'OnlineRelease.cs').write_text('class OnlineRelease { public const string Version='+json.dumps(v)+', DefaultRepo='+json.dumps(repo)+', PublicKey='+json.dumps(pub)+';}','utf-8-sig')
def compile(name,refs,paths):
 subprocess.run([str(net/'csc.exe'),'/nologo','/platform:x64','/target:winexe','/win32icon:'+str(src/'Winter.ico'),'/out:'+str(out/name),*refs,*map(str,paths)],check=True)
# Build the resource BNP writer separately from the bundled Python runtime.
import sys
preview=src/'ModelPreview'
subprocess.run([str(net/'csc.exe'),'/nologo','/platform:x64','/target:exe',
                '/out:'+str(out/'ModelMesh.exe'),
                *['/r:'+str(net/'WPF'/(n+'.dll')) for n in ('WindowsBase','PresentationCore')],
                *['/r:'+str(p) for p in preview.glob('*.dll')],str(src/'ModelMesh.cs')],check=True)
maker=out/'maker-build'
maker.mkdir(exist_ok=True)
subprocess.run([sys.executable,'-m','PyInstaller','--clean','--noconfirm','--onefile',
               '--distpath',out,'--workpath',maker/'build','--specpath',maker,
               src/'pouch_resources.py'],check=True)
subprocess.run([sys.executable,'-m','PyInstaller','--clean','--noconfirm','--onefile',
                '--distpath',out,'--workpath',maker/'build','--specpath',maker,
                src/'gameplay/makebnp.py'],check=True)
subprocess.run([sys.executable,'-m','PyInstaller','--clean','--noconfirm','--onefile',
               '--collect-data','rstb','--name','difficulty-fix','--distpath',out,'--workpath',maker/'build',
               '--specpath',maker,src/'difficulty_fix.py'],check=True)
subprocess.run([sys.executable,'-m','PyInstaller','--clean','--noconfirm','--onefile',
               '--name','ModStudio','--distpath',out,'--workpath',maker/'build','--specpath',maker,
               src/'studio.py'],check=True)
def compile_map_host(dll):
 subprocess.run([str(net/'csc.exe'),'/nologo','/platform:x64','/target:library','/out:'+str(out/'MapHost.dll'),'/r:System.Xaml.dll','/r:System.Windows.Forms.dll',*['/r:'+str(net/'WPF'/(n+'.dll')) for n in ('PresentationCore','PresentationFramework','WindowsBase')],*['/r:'+str(dll/('Microsoft.Web.WebView2.'+n+'.dll')) for n in ['Core','Wpf']],str(src/'MapHost.cs')],check=True)
with zipfile.ZipFile(deps) as dep:
 for part in ('Core','Wpf'):
  dep.extract('ModManager/SaveEditor/Microsoft.Web.WebView2.'+part+'.dll',out/'map-refs')
 compile_map_host(out/'map-refs/ModManager/SaveEditor')

 compile('模组管理器.exe',['/r:System.Windows.Forms.dll','/r:System.Xaml.dll','/r:System.Web.Extensions.dll',*['/r:'+str(net/'WPF'/(n+'.dll')) for n in ('PresentationCore','PresentationFramework','WindowsBase','WindowsFormsIntegration')]],[src/'Launcher.cs',src/'Final.cs',src/'Studio.cs',src/'Workshop.cs',src/'Browse.cs',src/'Coop.cs',src/'Online.cs',out/'OnlineRelease.cs'])
 owned={n:'ModManager/'+n for n in ['Launcher.cs','Final.cs','settings_backup.py','Winter.ico','MapHost.cs','Studio.cs','Manager.xaml','fields.txt','bridge.py','conflicts.py','engine.py','autodll.py','dll-catalog.json','import_mod.py','library_ops.py','swmm_mod.py','trio_rebuild.py','optional_bnp_set.py']}
 for item in (src/'trio07').iterdir():owned['trio07/'+item.name]='ModManager/trio07/'+item.name
 for name in ('Coop.cs','coop.py','coop-files.json','Browse.cs','Workshop.cs','workshop.py','ukparams.py','pouch.py'):owned[name]='ModManager/'+name
 for item in (src/'compat_pack').rglob('*'):
  if item.is_file() and item.suffix in ('.py','.json','.yml'):owned[item.relative_to(src).as_posix()]='ModManager/'+item.relative_to(src).as_posix()
 for f in (src/'yaml').iterdir():
  if f.is_file():owned['yaml/'+f.name]='ModManager/yaml/'+f.name
 for item in preview.iterdir():
  if item.suffix in ('.dll','.txt'):owned['ModelPreview/'+item.name]='ModManager/ModelPreview/'+item.name
 owned['cpu06.py']='ModManager/cpu06.py'
 for folder in ('cpu06','progress-map','gameplay','difficulty'):
  for item in (src/folder).iterdir():
   if item.is_file() and not (folder in ('difficulty','gameplay') and item.suffix in ('.zip','.exe')):owned[folder+'/'+item.name]='ModManager/'+folder+'/'+item.name
 owned.update({'bridge-editor.js':'ModManager/SaveEditor/bridge-editor.js','deepmerge.py':'ModManager/SWMM/deepmerge.py'})
 for item in (src/'editor-site').rglob('*'):
  if item.is_file():owned[item.relative_to(src).as_posix()]='ModManager/SaveEditor/site/'+item.relative_to(src/'editor-site').as_posix()
 with zipfile.ZipFile(out/'bundle.zip','w',8,compresslevel=3) as z:
  from pack_variant import pack_variant,pack_tool
  variants={'ModManager/difficulty/'+b+'.zip':'ModManager/difficulty/'+a+'.zip' for a,b in [('sword09','sword12'),('sword07','sword08'),('map01','map02')]}
  # Replace just the stale actor diff from the pinned dependency archive.
  import io
  purple='ModManager/difficulty/map02.zip'
  fixed=io.BytesIO()
  with zipfile.ZipFile(io.BytesIO(dep.read(purple))) as original,zipfile.ZipFile(fixed,'w') as updated:
   for item in original.infolist():
    data=original.read(item)
    if item.filename=='Actor/ActorInfo.product.byml':
     data=(src/'difficulty/map02-actor.bin').read_bytes()
    updated.writestr(item,data)
  for name in dep.namelist():
   if name in variants:
    data=fixed.getvalue() if name==purple else dep.read(name)
    z.writestr(name+'.delta',pack_variant(dep.read(variants[name]),data))
    continue
   if not name.startswith('ModManager/SaveEditor/site/') and name not in owned.values() and name!='模组管理器.exe':z.writestr(name,dep.read(name))
  for k,name in owned.items():z.write(src/k,name)
  z.writestr('ModManager/pouch_resources.exe.delta',pack_tool(out/'ModStudio.exe',out/'pouch_resources.exe'))
  z.writestr('ModManager/difficulty-fix.exe.delta',pack_tool(out/'ModStudio.exe',out/'difficulty-fix.exe'))
  z.write(out/'ModelMesh.exe','ModManager/ModelPreview/ModelMesh.exe')
  z.write(out/'ModStudio.exe','ModManager/ModStudio.exe')
  z.writestr('ModManager/gameplay/makebnp.exe.delta',pack_tool(out/'ModStudio.exe',out/'makebnp.exe'))
  z.write(out/'MapHost.dll','ModManager/SaveEditor/MapHost.dll')
  z.write(map_file,'ModManager/progress-map/BotWProgressMap.exe')
  z.write(out/'模组管理器.exe','模组管理器.exe')
t=(src/'Setup.cs').read_text('utf-8-sig')
(out/'Setup.cs').write_text(t.replace('@HASH@',sha(out/'bundle.zip').upper()),'utf-8-sig')
compile('manager-setup.exe',['/r:System.IO.Compression.dll','/r:System.IO.Compression.FileSystem.dll','/resource:'+str(out/'bundle.zip')+',bundle'],[out/'Setup.cs'])
p=out/'manager-setup.exe'
if p.stat().st_size>268435456:raise ValueError('Installer exceeds online update size limit')
(out/'manager-version.txt').write_bytes(f'{v}|{sha(p)}|{p.stat().st_size}'.encode('ascii'))
# Keep the frozen migration pointer for clients which only parse four-part versions.
for name in ('manager-release.txt','manager-release.sig'):
 bridge=base/'compat'/name
 if bridge.exists(): (out/name).write_bytes(bridge.read_bytes())
print('Built v'+v)



