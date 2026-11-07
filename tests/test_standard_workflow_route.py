import json
from types import SimpleNamespace

import pytest

from playlist_standard_build import run as build_standard_candidate
from workflow import commands, STANDARD_INNO_APPS


def test_reviewed_windows_apps_use_standard_overlay_builder(tmp_path):
    for app in STANDARD_INNO_APPS:
        stages = commands(app, tmp_path, package=True)
        assert len(stages) == 4
        assert stages[-1][1][-4:] == ['--app', app, '--source', str(tmp_path.resolve())]
        assert stages[-1][1][1].endswith('playlist_standard_build.py')


def test_no_standard_overlay_in_extensions_or_unreviewed_app(tmp_path):
    for app in ('izrota', 'paranoya'):
        command = commands(app, tmp_path)[-1][1]
        assert command[1].endswith('paketleyici.py')
    stages = commands('video-rip-studio', tmp_path, package=False)
    assert len(stages) == 2


def test_version_still_checked_before_windows_build(tmp_path):
    stages = commands('rundows', tmp_path, expected_version='0.9.32')
    assert '--expected-version' in stages[1][1]
    assert '0.9.32' in stages[1][1]


def test_rundows_uses_existing_recipe_when_local_builder_has_no_overlay_support(tmp_path):
    source = tmp_path / 'rundows'
    installer = source / 'installer' / 'rundows.iss'
    builder = source / 'Windows_Kurulum_Olustur.ps1'
    installer.parent.mkdir(parents=True)
    installer.write_text('[Setup]\nAppId={{E1480BF4-3A9A-459A-A76B-9CA100A91FA2}\n'
                         'AppPublisher=mburakharput\n', encoding='utf-8')
    builder.write_text('Write-Output "existing builder"\n', encoding='utf-8')
    (source / 'release-config.json').write_text(
        json.dumps({'version': '1.2.3'}), encoding='utf-8')
    original_installer = installer.read_bytes()
    calls = []

    def runner(command, *, cwd, check):
        calls.append((command, cwd, check))
        return SimpleNamespace(returncode=0)

    result = build_standard_candidate(source, app='rundows', windows=True,
                                      runner=runner, emit=lambda _line: None)

    assert result['overlay_used'] is False
    assert result['candidate_only'] and not result['published']
    assert calls == [(['powershell.exe', '-NoProfile', '-ExecutionPolicy', 'Bypass',
                       '-File', str(builder.resolve())], str(source.resolve()), False)]
    assert installer.read_bytes() == original_installer
    assert not list(installer.parent.glob('pm-standard-*.iss'))


def test_rundows_existing_builder_failure_is_not_reported_as_success(tmp_path):
    source = tmp_path / 'rundows'
    (source / 'installer').mkdir(parents=True)
    (source / 'installer' / 'rundows.iss').write_text('[Setup]\nAppId={{x}\n', encoding='utf-8')
    (source / 'Windows_Kurulum_Olustur.ps1').write_text('Write-Output "existing builder"\n', encoding='utf-8')
    (source / 'release-config.json').write_text('{"version":"1.2.3"}', encoding='utf-8')

    with pytest.raises(RuntimeError, match='RunDows mevcut Windows derlemesi başarısız'):
        build_standard_candidate(source, app='rundows', windows=True,
                                 runner=lambda *_args, **_kwargs: SimpleNamespace(returncode=7),
                                 emit=lambda _line: None)
