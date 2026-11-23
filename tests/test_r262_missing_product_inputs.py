"""Missing GitHub product configs are not silently displaced by library manifests."""
import json
from pathlib import Path
from zipfile import ZipFile
from expert_project_profile import inspect_profile
from tests.test_r255_unified_card_adapters import _github
from source_profile_core import card_manifest_priority, identity_backfill_candidates


def test_nested_desktop_config_precedes_many_library_manifests(tmp_path, monkeypatch):
    files = {'package.json': json.dumps({'name': 'frontend', 'version': '0.1.0',
                                         'dependencies': {'next': '15'}}),
             'public/favicon.ico': b'web',
             'desktop/Product.csproj': ('<Project><PropertyGroup><Product>Desktop Product</Product>'
                                       '<Version>8.4.2</Version><ApplicationIcon>assets/app.ico</ApplicationIcon>'
                                       '</PropertyGroup></Project>'),
             'desktop/assets/app.ico': b'\x00\x00\x01\x00' + bytes(24)}
    files.update({f'packages/lib{i:03}/package.json': json.dumps({'name': f'lib{i}'})
                  for i in range(42)})
    order = card_manifest_priority(files)
    assert order.index('desktop/Product.csproj') < order.index('packages/lib000/package.json')
    root = tmp_path / 'source'; root.mkdir()
    archive = tmp_path / 'source.zip'
    with ZipFile(archive, 'w') as z:
        for name, raw in files.items():
            content = raw.encode() if isinstance(raw, str) else raw
            path = root / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(content)
            z.writestr(name, content)
    calls = _github(monkeypatch, files)
    local = inspect_profile(str(root))
    zipped = inspect_profile(str(archive))
    remote = inspect_profile('test/product', mode='github')
    assert zipped['icon'] == remote['icon'] == 'desktop/assets/app.ico'
    assert Path(local['icon']).resolve() == (root / 'desktop/assets/app.ico').resolve()
    assert remote['version'] == zipped['version'] == local['version']
    assert sum('/contents/' in c for c in calls) <= 32


def test_optional_icon_and_id_backfill_uses_core_product_candidates():
    files = {'pyproject.toml', 'some/App.csproj', 'some/setup.iss'}
    candidates = identity_backfill_candidates(files, already={'pyproject.toml'},
                                             missing={'icon', 'app_id'})
    assert 'some/App.csproj' in candidates
    assert 'some/setup.iss' not in candidates


def test_owned_desktop_field_provenance_is_not_root_web_package():
    from source_profile_core import resolve_card_profile
    from source_manifest_readers import decode_manifest
    files = {
        'package.json': json.dumps({'name': 'web', 'version': '0.1.0',
                                    'dependencies': {'next': '15'}}),
        'electron-builder.yml': 'productName: Desktop App\nappId: org.example.desktop\ndirectories:\n  app: desktop\n',
        'desktop/package.json': json.dumps({'name': 'desktop', 'version': '5.4.3',
                                           'main': 'index.js', 'author': 'Example'}),
        'desktop/index.js': b'',
    }
    def read(path):
        data = files[path]
        return decode_manifest(path, data.encode() if isinstance(data, str) else data)
    profile = resolve_card_profile(files, read)
    assert profile['version'] == '5.4.3'
    assert profile['_field_evidence']['version']['path'] == 'desktop/package.json'
    assert profile['_field_evidence']['app_id']['path'] == 'electron-builder.yml'
