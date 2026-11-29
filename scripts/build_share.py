"""Build a clean single-file distribution without copying local user data."""
import datetime
import hashlib
import json
import marshal
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys


ROOT = Path(__file__).resolve().parents[1]
SOURCES = ['app.py', 'config.py', 'detail_config.py', 'professional_routes.py',
           'spu_routes.py', 'translation_routes.py']
PROMPTS = ['生图固定版本.txt', '生图固定版本-详情图版.txt', '商品简介模板.txt']


def secret_values(value):
    found = []
    if isinstance(value, dict):
        for key, child in value.items():
            if any(word in key.lower() for word in ('key', 'token', 'secret', 'password')) and isinstance(child, str) and len(child) >= 8:
                found.append(child.encode('utf-8'))
            else:
                found.extend(secret_values(child))
    elif isinstance(value, list):
        for child in value:
            found.extend(secret_values(child))
    return found


def check_bytes(content, label, secrets):
    if any(secret in content for secret in secrets) or re.search(rb'(?<![A-Za-z0-9_])sk-[A-Za-z0-9_-]{20,}', content):
        raise RuntimeError('Credential match found in ' + label)


def main():
    import PyInstaller
    from PyInstaller.archive.readers import CArchiveReader
    if sys.version_info[:2] != (3, 8) or PyInstaller.__version__ != '5.13.2':
        raise RuntimeError('Use Python 3.8 with PyInstaller 5.13.2')
    stamp = datetime.datetime.now().strftime('%Y%m%d_%H%M%S')
    build = ROOT / 'build' / ('share_' + stamp)
    stage = build / 'source'
    stage.mkdir(parents=True)
    destination = ROOT / 'release' / ('share_' + stamp)
    secrets = secret_values(json.loads((ROOT / 'settings.json').read_text(encoding='utf-8')))
    before = hashlib.sha256((ROOT / 'settings.json').read_bytes()).hexdigest()
    for name in SOURCES + PROMPTS:
        shutil.copy2(str(ROOT / name), str(stage / name))
    (stage / 'services').mkdir()
    for path in (ROOT / 'services').glob('*.py'):
        shutil.copy2(str(path), str(stage / 'services' / path.name))
    for folder in ('templates', 'static'):
        shutil.copytree(str(ROOT / folder), str(stage / folder),
                        ignore=shutil.ignore_patterns('__pycache__', '*.pyc', '*.bak', '*.map'))
    defaults = json.loads((ROOT / 'settings.example.json').read_text(encoding='utf-8'))
    if secret_values(defaults):
        raise RuntimeError('Example configuration contains credentials')
    (stage / 'settings.json').write_text(json.dumps(defaults, ensure_ascii=False, indent=2), encoding='utf-8')
    for path in stage.rglob('*'):
        if path.is_file():
            check_bytes(path.read_bytes(), str(path.relative_to(stage)), secrets)
    stem = 'AI图片工作台_分享版_' + stamp[:8]
    spec = '''# -*- mode: python ; coding: utf-8 -*-
import os
root = SPECPATH
datas = [(os.path.join(root, 'templates'), 'templates'), (os.path.join(root, 'static'), 'static')]
for name in {prompts!r} + ['settings.json']:
    datas.append((os.path.join(root, name), '.'))
a = Analysis([os.path.join(root, 'app.py')], pathex=[root], binaries=[], datas=datas,
             hiddenimports=[], hookspath=[], runtime_hooks=[], excludes=[], noarchive=False)
pyz = PYZ(a.pure)
exe = EXE(pyz, a.scripts, a.binaries, a.datas, [], name={stem!r}, debug=False,
          strip=False, upx=False, console=True, icon=os.path.join(root, 'static', 'assets', 'app_icon.ico'))
'''.format(prompts=PROMPTS, stem=stem)
    spec_path = stage / 'share.spec'
    spec_path.write_text(spec, encoding='utf-8')
    with (build / 'build.log').open('w', encoding='utf-8') as log:
        subprocess.run([sys.executable, '-m', 'PyInstaller', '--noconfirm', '--clean',
                        '--distpath', str(destination), '--workpath', str(build / 'work'), str(spec_path)],
                       cwd=str(stage), stdout=log, stderr=subprocess.STDOUT, check=True)
    exe = destination / (stem + '.exe')
    archive = CArchiveReader(str(exe))
    checked = 0
    for name in archive.toc:
        if name.endswith('.pyz'):
            embedded = archive.open_embedded_archive(name)
            for module in embedded.toc:
                value = embedded.extract(module)
                content = value if isinstance(value, bytes) else marshal.dumps(value)
                check_bytes(content, module, secrets)
                checked += 1
        else:
            content = archive.extract(name)
            if content is not None:
                check_bytes(content, name, secrets)
                checked += 1
    bundled_settings = json.loads(archive.extract('settings.json').decode('utf-8'))
    if secret_values(bundled_settings):
        raise RuntimeError('Bundled configuration contains credentials')
    forbidden = {'history', 'uploads', 'generated', 'storage', 'logs', 'backups', 'report'}
    if any(set(Path(name.replace('\\', '/')).parts) & forbidden for name in archive.toc):
        raise RuntimeError('Private runtime directories present in bundle')
    after = hashlib.sha256((ROOT / 'settings.json').read_bytes()).hexdigest()
    if before != after:
        raise RuntimeError('Local settings changed during packaging')
    report = {'exe': str(exe), 'size_bytes': exe.stat().st_size,
              'sha256': hashlib.sha256(exe.read_bytes()).hexdigest(),
              'archive_entries_checked': checked, 'bundled_api_keys_empty': True,
              'local_settings_unchanged': True, 'runtime_data_excluded': True}
    (build / 'audit.json').write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding='utf-8')
    print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
