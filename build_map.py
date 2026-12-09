"""Build the locally adapted MIT-licensed BotW Progress Map from the bundled source."""
from pathlib import Path
import hashlib
import os
import subprocess
import sys

def build_map(base, out):
    source=base/'map-source'
    key=hashlib.sha256()
    for path in sorted(source.rglob('*')):
        if path.is_file() and '__pycache__' not in path.parts:
            key.update(path.relative_to(source).as_posix().encode()+b'\0'+hashlib.sha256(path.read_bytes()).digest())
    target=out/'BotWProgressMap.exe'
    stamp=out/'map-build.txt'
    if target.is_file() and stamp.is_file() and stamp.read_text()==key.hexdigest()+' '+hashlib.sha256(target.read_bytes()).hexdigest():
        return target
    scratch=out/'map-build'
    scratch.mkdir(parents=True,exist_ok=True)
    venv=scratch/'venv'
    interpreter=venv/'Scripts/python.exe'
    if not interpreter.exists():
        subprocess.run([sys.executable,'-m','venv',venv],check=True)
    subprocess.run([interpreter,'-m','pip','install','--disable-pip-version-check','-r',source/'requirements.txt'],check=True)
    args=['--noconfirm','--clean','--onefile','--windowed','--name','BotWProgressMap',
          '--distpath',scratch/'dist','--specpath',scratch,'--workpath',scratch/'build',
          '--icon',source/'app.ico','--add-data',str(source/'web')+';web',
          '--hidden-import','texture2ddecoder','--hidden-import','PIL.WebPImagePlugin','--hidden-import','PIL.PngImagePlugin',
          '--collect-all','webview','--hidden-import','segno','--hidden-import','certifi',source/'server.py']
    subprocess.run([interpreter,'-m','PyInstaller',*args],cwd=scratch,check=True)
    os.replace(scratch/'dist/BotWProgressMap.exe',target)
    stamp.write_text(key.hexdigest()+' '+hashlib.sha256(target.read_bytes()).hexdigest())
    return target
