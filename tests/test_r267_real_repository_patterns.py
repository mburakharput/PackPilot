"""Real repository-style declarative release and authored icon fixtures."""
import json
from pathlib import Path
from zipfile import ZipFile

from expert_project_profile import inspect_profile
from source_profile_core import card_manifest_priority, identity_backfill_candidates
from tests.test_r255_unified_card_adapters import _github


def test_release_config_is_scheduled_before_irrelevant_packages(tmp_path, monkeypatch):
    files = {'release-config.json': json.dumps({'version': '4.3.4', 'asset_prefix': 'PlaylistStudio'}),
             'package.json': json.dumps({'name': 'playlist-studio'})}
    files.update({f'packages/unrelated{i:03}/package.json': json.dumps({'name': 'unused'})
                  for i in range(48)})
    assert 'release-config.json' in card_manifest_priority(files)[:12]
    _github(monkeypatch, files)
    root = tmp_path / 'src'; root.mkdir()
    zipfile = tmp_path / 'src.zip'
    with ZipFile(zipfile, 'w') as archive:
        for path, contents in files.items():
            target = root / path
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(contents)
            archive.writestr(path, contents)
    local = inspect_profile(str(root))
    zipped = inspect_profile(str(zipfile))
    remote = inspect_profile('test/product', mode='github')
    assert local['version'] == zipped['version'] == remote['version'] == '4.3.4'


def test_source_svg_fallback_for_generated_windows_ico(tmp_path, monkeypatch):
    # Version metadata exists but build/rundows.ico is generated and absent in git.
    files = {'release-config.json': json.dumps({'version': '0.9.31', 'asset_prefix': 'RunDows'}),
             'assets/rundows.svg': '<svg xmlns="http://www.w3.org/2000/svg"/>',
             'installer/rundows.iss': '[Setup]\nAppName=RunDows\nAppVersion=0.9.31\nSetupIconFile=..\\build\\rundows.ico\n'}
    _github(monkeypatch, files)
    root = tmp_path / 'src'; root.mkdir()
    for path, contents in files.items():
        target = root / path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(contents)
    local = inspect_profile(str(root))
    remote = inspect_profile('test/product', mode='github')
    assert Path(local['icon']).as_posix().endswith('assets/rundows.svg') or Path(local['icon']).parts[-2:] == ('assets', 'rundows.svg')
    assert remote['icon'] == 'assets/rundows.svg'
    assert remote['version'] == '0.9.31'


def test_installer_is_eligible_for_missing_version_backfill():
    candidates = identity_backfill_candidates({'pyproject.toml', 'installer/setup.iss'},
                                              already={'pyproject.toml'}, missing={'version'})
    assert 'installer/setup.iss' in candidates


def test_electron_without_desktop_artwork_does_not_steal_web_favicon(monkeypatch):
    files = {'package.json': json.dumps({'name':'web', 'version':'2.0.0',
                                        'dependencies': {'next':'15'}}),
             'app/favicon.ico': '\x00',
             'desktop/electron-builder.yml': ('appId: tr.ogretmenasistani.desktop\n'
                                              'productName: OgretmenAsistani\n'
                                              'directories:\n  app: desktop/electron\n'),
             'desktop/electron/package.json': json.dumps({'name': 'ogretmen-asistani-desktop',
                                                          'version': '1.0.1', 'main':'main.cjs'}),
             'desktop/electron/main.cjs': ''}
    _github(monkeypatch, files)
    remote = inspect_profile('test/product', mode='github')
    assert remote['version'] == '1.0.1'
    assert remote['app_id'] == 'tr.ogretmenasistani.desktop'
    assert remote['icon'] == ''


def test_release_config_versions_for_three_real_repository_patterns(monkeypatch):
    for expected in ('2026.11.02.1', '2026.10.28.1', '4.3.4'):
        files = {'release-config.json': json.dumps({'version': expected,
                                                   'asset_prefix': 'SampleProduct'})}
        _github(monkeypatch, files)
        result = inspect_profile('test/product', mode='github')
        assert result['version'] == expected
