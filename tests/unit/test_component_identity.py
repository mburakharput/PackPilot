"""r229 multi-app identity evidence and strict component ownership."""
import json
from pathlib import Path

import pytest

from source_intelligence import inspect_local_component_identity, inspect_component_identity
from source_manifest_readers import decode_manifest


def fixture(tmp_path):
    desktop = tmp_path / 'apps' / 'desktop'
    api = tmp_path / 'apps' / 'api'
    desktop.mkdir(parents=True)
    api.mkdir(parents=True)
    (desktop / 'package.json').write_text(json.dumps({
        'name': 'desktop', 'productName': 'Desktop Application', 'version': '1.2.3',
        'dependencies': {'electron': '^35.0.0'}, 'build': {'appId': 'com.example.desktop'},
    }), encoding='utf-8')
    (api / 'package.json').write_text(json.dumps({
        'name': 'server', 'version': '9.8.7', 'dependencies': {'express': '^5.0.0'},
    }), encoding='utf-8')
    (desktop / 'public').mkdir()
    (desktop / 'public' / 'logo.svg').write_text('<svg/>', encoding='utf-8')
    (api / 'assets').mkdir()
    (api / 'assets' / 'logo.svg').write_text('<svg/>', encoding='utf-8')
    return desktop, api


def test_component_metadata_cannot_borrow_sibling(tmp_path):
    fixture(tmp_path)
    found = inspect_local_component_identity(tmp_path, 'apps/desktop')
    assert found['identity']['name'] == 'Desktop Application'
    assert found['identity']['version'] == '1.2.3'
    assert found['identity']['app_id'] == 'com.example.desktop'
    assert found['component_root'] == 'apps/desktop'
    assert found['icon_candidate'] == 'apps/desktop/public/logo.svg'
    assert 'apps/api' not in str(found['evidence'])
    assert 'apps/api' not in str(found['capabilities']['groups'])
    assert all(v['source'].startswith('apps/desktop/') or v['source'] == 'existing-profile-reader'
               for v in found['provenance'].values())
    assert found['execution_authorized'] is False


def test_selection_changes_product(tmp_path):
    fixture(tmp_path)
    found = inspect_local_component_identity(tmp_path, 'apps/api')
    assert found['identity']['name'] == 'server'
    assert found['identity']['version'] == '9.8.7'
    assert found['icon_candidate'] == 'apps/api/assets/logo.svg'
    assert 'Desktop Application' not in str(found['evidence'])


@pytest.mark.parametrize('component', ['../apps/api', '/apps/api', 'apps/../api',
                                      'apps\\api', '', 'C:/apps/api', 'apps/./api'])
def test_unsafe_component_rejected(tmp_path, component):
    fixture(tmp_path)
    with pytest.raises(ValueError):
        inspect_local_component_identity(tmp_path, component)


def test_ambiguous_component_icons_do_not_auto_select(tmp_path):
    desktop, _ = fixture(tmp_path)
    (desktop / 'branding').mkdir()
    (desktop / 'branding' / 'brand.png').write_bytes(b'png')
    found = inspect_local_component_identity(tmp_path, 'apps/desktop')
    assert found['icon_candidate'] is None
    assert found['icon_ambiguous'] is True
    assert len(found['icon_candidates']) == 2


def test_missing_component_fails_closed(tmp_path):
    fixture(tmp_path)
    with pytest.raises(ValueError):
        inspect_local_component_identity(tmp_path, 'apps/unknown')


def test_component_reader_respects_repository_paths(tmp_path):
    fixture(tmp_path)
    paths = [p.relative_to(tmp_path).as_posix() for p in tmp_path.rglob('*') if p.is_file()]
    consulted = []
    def read(name):
        consulted.append(name)
        return decode_manifest(name.rsplit('/', 1)[-1], (tmp_path / name).read_bytes())
    found = inspect_component_identity(paths, read, 'apps/desktop')
    assert found['identity']['name'] == 'Desktop Application'
    assert all(p.startswith('apps/desktop/') for p in consulted)


def test_component_link_rejected(tmp_path):
    desktop, api = fixture(tmp_path)
    link = desktop / 'linked'
    try:
        link.symlink_to(api, target_is_directory=True)
    except (OSError, NotImplementedError):
        pytest.skip('Symlink creation not available')
    result = inspect_local_component_identity(tmp_path, 'apps/desktop')
    assert result['identity']['version'] == '1.2.3'
    with pytest.raises(ValueError):
        inspect_local_component_identity(tmp_path, 'apps/desktop/linked')


def test_zip_component_scope(tmp_path):
    import zipfile
    from source_intelligence import inspect_zip_component_identity
    fixture(tmp_path)
    archive_path = tmp_path / 'sources.zip'
    with zipfile.ZipFile(archive_path, 'w') as out:
        for path in (tmp_path / 'apps').rglob('*'):
            if path.is_file():
                out.write(path, path.relative_to(tmp_path))
    found = inspect_zip_component_identity(archive_path, 'apps/desktop')
    assert found['identity']['name'] == 'Desktop Application'
    assert found['icon_candidate'] == 'apps/desktop/public/logo.svg'
    assert 'apps/api' not in str(found['evidence'])


def test_zip_invalid_component_fails(tmp_path):
    import zipfile
    from source_intelligence import inspect_zip_component_identity
    archive = tmp_path / 'source.zip'
    with zipfile.ZipFile(archive, 'w') as out:
        out.writestr('apps/desktop/package.json', '{"name":"desktop"}')
    with pytest.raises(ValueError):
        inspect_zip_component_identity(archive, '../apps/desktop')
