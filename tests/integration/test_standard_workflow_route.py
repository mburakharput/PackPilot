import json
from types import SimpleNamespace

import pytest

from playlist_standard_build import run as build_standard_candidate
from workflow import commands, STANDARD_INNO_APPS


def test_registered_windows_projects_never_use_retired_overlay_route(tmp_path, monkeypatch):
    """A registry-owned project must use the technology-based managed build path."""
    from project_registry import save_project
    registry = tmp_path / 'projects.json'
    save_project(registry, {'id': 'fixture-windows', 'name': 'Fixture Windows',
                            'repository': 'owner/fixture-windows', 'kind': 'windows'})
    monkeypatch.setattr('workflow.registry_path', lambda: registry)
    with pytest.raises(ValueError, match='genel teknoloji tabanlı'):
        commands('fixture-windows', tmp_path, expected_version='1.2.3')


def test_unregistered_legacy_app_cannot_run_by_name(tmp_path):
    for app in ('izrota', 'paranoya', 'rundows', 'video-rip-studio'):
        with pytest.raises(ValueError, match='Bilinmeyen uygulama'):
            commands(app, tmp_path, package=False)


def test_version_guard_is_enforced_by_current_build_plan(tmp_path):
    from windows_build import plan
    (tmp_path / 'packaging').mkdir()
    (tmp_path / 'packaging' / 'build_windows.py').write_text('pass')
    (tmp_path / 'tests').mkdir()
    (tmp_path / 'release-config.json').write_text('{"version":"1.2.3"}')
    import windows_build
    original = windows_build.sys.platform
    try:
        windows_build.sys.platform = 'win32'
        with pytest.raises(ValueError, match='Sürüm uyuşmazlığı'):
            plan(tmp_path, 'mediasist', '9.9.9')
    finally:
        windows_build.sys.platform = original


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
