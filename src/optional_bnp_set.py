from pathlib import Path
import hashlib
import json

def digest(path):
    if path is None or not path.is_file():
        return None
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()

def match_profile(home, game, old, sources, selected):
    if len(selected) != 29 or any(Path(name).name != name for name in selected):
        return None
    folder = home / 'BNP' / 'triple29'
    manifest = folder / 'profile.json'
    if not manifest.is_file():
        return None
    profile = json.loads(manifest.read_text('utf8'))
    base = (__import__('pathlib').Path(__import__('os').environ.get('SW_CUSTOM_LIBRARY',str(game/'mods')))) / profile['base']
    if not any(p is not None and p.is_relative_to(base) for p in sources.values()):
        return None
    if sorted(digest((__import__('pathlib').Path(__import__('os').environ.get('SW_CUSTOM_LIBRARY',str(game/'mods')))) / name) or '' for name in selected) != profile['inputs']:
        return None
    for key, expected in profile['base_files'].items():
        path = sources.get(key)
        if key not in sources:
            path = home / 'original' / key if key in old['live'] else game / key
        if digest(path) != expected:
            raise ValueError('三合一底包已更新，请更新 29 BNP 适配包。')
    files = {key: folder / key for key in profile['files']}
    for key, path in files.items():
        if digest(path) != profile['files'][key]:
            raise ValueError('29 BNP 适配文件缺失或损坏：' + key)
    return files
