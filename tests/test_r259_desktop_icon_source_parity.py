"""Same Electron desktop product, same icon across independent source transports."""
import json
from pathlib import Path
from zipfile import ZipFile

from expert_project_profile import inspect_profile
from tests.test_r255_unified_card_adapters import _github


def test_declared_electron_icon_outranks_nextjs_artwork_for_folder_zip_github(tmp_path, monkeypatch):
    files = {
        'package.json': json.dumps({'name': 'web-frontend', 'version': '0.1.0',
                                    'dependencies': {'next': '15', 'electron': '32', 'electron-builder': '25'}}),
        'desktop/electron-builder.yml': ('productName: Teacher Desktop\nappId: tr.teacher.desktop\n'
                                         'directories:\n  app: desktop/electron\n'
                                         'win:\n  icon: assets/app.ico\n'),
        'desktop/electron/package.json': json.dumps({'name': 'teacher-desktop', 'version': '1.0.19',
                                                    'main': 'main.js', 'author': 'Publisher'}),
        'desktop/electron/main.js': '',
        'desktop/assets/app.ico': b'\x00\x00\x01\x00' + b'\x00' * 24,
        'public/icon.png': b'not actual desktop icon',
    }
    root = tmp_path / 'project'; root.mkdir()
    archive = tmp_path / 'source.zip'
    with ZipFile(archive, 'w') as z:
        for name, value in files.items():
            raw = value.encode() if isinstance(value, str) else value
            target = root / name; target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(raw)
            z.writestr(name, raw)
    calls = _github(monkeypatch, files)
    results = [inspect_profile(str(root)), inspect_profile(str(archive)),
               inspect_profile('test/product', mode='github')]
    for field in ('name', 'version', 'publisher', 'app_id', 'technology'):
        assert len({r.get(field) for r in results}) == 1, (field, [r.get(field) for r in results])
    assert results[0]['version'] == '1.0.19'
    assert Path(results[0]['icon']).resolve() == (root / 'desktop/assets/app.ico').resolve()
    assert results[1]['icon'] == results[2]['icon'] == 'desktop/assets/app.ico'
    downloads = [p for p in calls if '/contents/' in p]
    assert len(downloads) == len(set(downloads))


def test_desktop_with_unreadable_icon_does_not_adopt_nextjs_icon():
    from source_profile_pipeline import resolve_card_profile
    from source_manifest_readers import decode_manifest
    files = {
        'package.json': json.dumps({'name':'frontend', 'dependencies':{'next':'15'}}),
        'electron-builder.yml': 'directories:\n  app: desktop\nproductName: Desktop\nwin:\n  icon: assets/missing.ico\n',
        'desktop/package.json': json.dumps({'name':'desktop', 'version':'1.0.0','main':'main.js'}),
        'desktop/main.js': '',
        'public/icon.png': b'web-icon',
    }
    def read(name):
        if name not in files:
            raise KeyError(name)
        v = files[name]
        return decode_manifest(name, v.encode() if isinstance(v, str) else v)
    profile = resolve_card_profile(set(files), read)
    assert profile['icon'] == ''
