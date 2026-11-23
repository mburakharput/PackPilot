import hashlib
import json
import sys
import zipfile
from pathlib import Path

import pytest
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from paketleyici import izrota, izrota_files, safe_file, rundows


def fixture(tmp_path):
    names = ['background.js','popup.css','popup.js','ui.js','assistant.js','page-bridge.js','finder-core.js','finder.js','finder-background.js','catalog-links.js']
    for name in names:
        (tmp_path / name).write_text('// ok', encoding='utf-8')
    (tmp_path / 'popup.html').write_text('<span class="version">2.3.6</span>', encoding='utf-8')
    (tmp_path / 'icons').mkdir()
    (tmp_path / 'icons/icon16.png').write_bytes(b'PNG')
    manifest = {'manifest_version':3,'version':'2.3.6','icons':{'16':'icons/icon16.png'},'action':{'default_popup':'popup.html','default_icon':{'16':'icons/icon16.png'}},'background':{'service_worker':'background.js'},'content_scripts':[{'js':['finder.js']} ]}
    (tmp_path / 'manifest.json').write_text(json.dumps(manifest), encoding='utf-8')
    return tmp_path


def test_validate_and_build(tmp_path):
    source = fixture(tmp_path)
    version, files = izrota_files(source, '2.3.6')
    assert version == '2.3.6' and 'finder-background.js' in files
    target = izrota(source, True, '2.3.6')
    with zipfile.ZipFile(target) as archive:
        assert archive.testzip() is None
        assert set(archive.namelist()) == set(files)
    assert hashlib.sha256(target.read_bytes()).hexdigest() in (source/'dist/SHA256SUMS-TEST.txt').read_text()


def test_wrong_version(tmp_path):
    with pytest.raises(ValueError, match='Sürüm uyuşmuyor'):
        izrota_files(fixture(tmp_path), '2.3.7')


def test_missing_required_file(tmp_path):
    source = fixture(tmp_path)
    (source/'finder.js').unlink()
    with pytest.raises(ValueError, match='Eksik'):
        izrota_files(source)


def test_path_traversal(tmp_path):
    with pytest.raises(ValueError, match='Güvensiz'):
        safe_file(tmp_path, '../secret')


def test_no_package_during_validation(tmp_path):
    source = fixture(tmp_path)
    assert izrota(source) is None
    assert not (source/'dist').exists()


def test_failure_preserves_existing_package(tmp_path):
    source = fixture(tmp_path)
    dist = source/'dist'
    dist.mkdir()
    target = dist/'Izrota-2.3.6-Chrome-Edge-TEST.zip'
    target.write_bytes(b'previous')
    (source/'finder.js').unlink()
    with pytest.raises(ValueError):
        izrota(source, True)
    assert target.read_bytes() == b'previous'


def test_rundows_validate(tmp_path):
    (tmp_path/'installer').mkdir()
    (tmp_path/'tests').mkdir()
    for name in ['Windows_Kurulum_Olustur.ps1','installer/rundows.iss','requirements.txt','main.py']:
        (tmp_path/name).write_text('test')
    (tmp_path/'release-config.json').write_text('{"version":"0.9.28"}')
    assert rundows(tmp_path, False, '0.9.28') is None

from paketleyici import source_check, OTHER_APPS

@pytest.mark.parametrize('app', sorted(OTHER_APPS))
def test_other_apps_block_unverified_build(tmp_path, app):
    (tmp_path / '.git').mkdir()
    with pytest.raises(ValueError, match='doğrulanmış'):
        source_check(tmp_path, app, package=True)

@pytest.mark.parametrize('app', sorted(OTHER_APPS))
def test_other_apps_require_git(tmp_path, app):
    with pytest.raises(ValueError, match='Git çalışma'):
        source_check(tmp_path, app)

def test_built_in_application_ui_catalog_is_retired():
    from catalog import CATEGORIES, APPLICATIONS, VERIFIED_BUILD
    assert APPLICATIONS == {} and VERIFIED_BUILD == set()
    assert all(not applications for applications in CATEGORIES.values())
    # Historical project-specific inspection metadata does not grant
    # registration, build, signing or publishing permission.
    from build_recipes import RECIPES
    assert {'rundows', 'izrota', 'ogretmen-asistani'} <= set(RECIPES)


def test_category_registry_comes_from_saved_user_projects():
    from project_registry import save_project, load
    from tempfile import TemporaryDirectory
    with TemporaryDirectory() as temporary:
        db = Path(temporary) / 'registry.json'
        save_project(db, {'id':'example-extension', 'name':'Example Extension',
                          'repository':'owner/example-extension', 'kind':'extension'})
        rows = load(db)
        assert [(p['name'], p['kind']) for p in rows] == [('Example Extension','extension')]


def test_cli_accepts_all_apps(tmp_path):
    from paketleyici import OTHER_APPS
    expected = {'playlist-studio', 'kanalizasyon', 'mizansen'}
    from windows_build import SUPPORTED
    assert expected <= SUPPORTED
