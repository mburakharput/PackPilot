"""Unit tests for Roadmap Phase 4 (mobile/Apple/game) and Phase 5 (other languages)."""
from __future__ import annotations

from pathlib import Path
import pytest

from packpilot_core.adapters.other_languages import (
    OTHER_LANGUAGE_SPECS,
    plan_other_language,
)
from packpilot_core.adapters.platform_and_game import (
    PLATFORM_ADAPTER_SPECS,
    can_run_on_host,
    inspect_platform_target,
)


def test_host_compatibility_blocks_apple_builds_on_windows():
    assert can_run_on_host('ios', host_platform='win32') is False
    assert can_run_on_host('macos', host_platform='win32') is False
    assert can_run_on_host('ios', host_platform='darwin') is True
    assert can_run_on_host('macos', host_platform='darwin') is True
    assert can_run_on_host('android', host_platform='win32') is True
    assert set(PLATFORM_ADAPTER_SPECS) == {
        'android', 'ios', 'macos', 'unity', 'godot', 'unreal', 'gamemaker'
    }


def test_inspect_android_and_ios_and_games(tmp_path: Path):
    android = tmp_path / 'android-app'
    (android / 'app' / 'src' / 'main').mkdir(parents=True)
    (android / 'app' / 'src' / 'main' / 'AndroidManifest.xml').write_text('<manifest/>', encoding='utf-8')
    res_a = inspect_platform_target(android, host_platform='win32')
    assert res_a['detected'] is True
    assert res_a['targets'][0]['target_id'] == 'android'
    assert res_a['targets'][0]['host_compatible'] is True
    assert res_a['targets'][0]['requires_windows_setup'] is False
    assert res_a['targets'][0]['execution_authorized'] is False

    ios = tmp_path / 'ios-app'
    ios.mkdir()
    (ios / 'App.xcodeproj').mkdir()
    (ios / 'Info.plist').write_text('<plist>iOS</plist>', encoding='utf-8')
    res_i = inspect_platform_target(ios, host_platform='win32')
    assert res_i['targets'][0]['target_id'] == 'ios'
    assert res_i['targets'][0]['host_compatible'] is False

    unity = tmp_path / 'unity-game'
    (unity / 'ProjectSettings').mkdir(parents=True)
    (unity / 'ProjectSettings' / 'ProjectVersion.txt').write_text('m_EditorVersion: 6000.0', encoding='utf-8')
    assert inspect_platform_target(unity)['targets'][0]['target_id'] == 'unity'

    godot = tmp_path / 'godot-game'
    godot.mkdir()
    (godot / 'project.godot').write_text('[application]\n', encoding='utf-8')
    assert inspect_platform_target(godot)['targets'][0]['target_id'] == 'godot'

    unreal = tmp_path / 'unreal-game'
    unreal.mkdir()
    (unreal / 'Demo.uproject').write_text('{}', encoding='utf-8')
    assert inspect_platform_target(unreal)['targets'][0]['target_id'] == 'unreal'

    gm = tmp_path / 'gm-game'
    gm.mkdir()
    (gm / 'Demo.yyp').write_text('{}', encoding='utf-8')
    assert inspect_platform_target(gm)['targets'][0]['target_id'] == 'gamemaker'


@pytest.mark.parametrize(
    ('lang', 'marker', 'expected_inno'),
    [
        ('php', 'composer.json', False),
        ('ruby', 'Gemfile', False),
        ('zig', 'build.zig', True),
        ('elixir', 'mix.exs', False),
        ('delphi', 'App.dproj', True),
        ('lazarus', 'App.lpi', True),
        ('haskell', 'app.cabal', True),
        ('lua', 'demo-1.0-1.rockspec', False),
        ('nim', 'demo.nimble', True),
    ],
)
def test_all_nine_other_languages_plan_cleanly(
    tmp_path: Path, lang: str, marker: str, expected_inno: bool
):
    src = tmp_path / f'lang-{lang}'
    src.mkdir()
    (src / marker).write_text('', encoding='utf-8')
    plan = plan_other_language(src)
    assert plan['issues'] == []
    assert plan['language'] == lang
    assert plan['inno_setup_eligible'] is expected_inno
    assert plan['candidate_only'] is True
    assert plan['release_eligible'] is False
    assert plan['steps']


def test_other_languages_multi_marker_fails_closed(tmp_path: Path):
    src = tmp_path / 'mixed'
    src.mkdir()
    (src / 'composer.json').write_text('{}', encoding='utf-8')
    (src / 'Gemfile').write_text('', encoding='utf-8')
    plan = plan_other_language(src)
    assert plan['language'] == 'multiple'
    assert plan['selection_required'] is True
    assert plan['steps'] == []
    assert set(plan['candidates']) == {'php', 'ruby'}
    assert set(OTHER_LANGUAGE_SPECS) == {
        'php', 'ruby', 'zig', 'elixir', 'delphi', 'lazarus', 'haskell', 'lua', 'nim'
    }
