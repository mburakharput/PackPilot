"""End-to-end Expert/Auto mode pipeline wiring tests for newly integrated families."""
from __future__ import annotations

from pathlib import Path
import pytest

from packpilot_core.modules.generic_build_plan import plan_candidate
from packpilot_core.modules.technology_detection import detect_project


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
def test_other_languages_wired_through_detect_and_plan_candidate(
    tmp_path: Path, lang: str, marker: str, expected_inno: bool
):
    src = tmp_path / f'wired-{lang}'
    src.mkdir()
    (src / marker).write_text('', encoding='utf-8')
    detected = detect_project(src)
    assert detected['primary'] == lang
    assert lang in detected['root_technologies']
    plan = plan_candidate(src, tmp_path / f'out-{lang}')
    assert plan['issues'] == []
    assert plan['technology'] == lang
    assert plan['inno_setup_eligible'] is expected_inno
    assert plan['candidate_only'] is True
    assert plan['release_eligible'] is False
    assert plan['steps']


@pytest.mark.parametrize(
    ('engine_id', 'rel_marker'),
    [
        ('unity', 'ProjectSettings/ProjectVersion.txt'),
        ('godot', 'project.godot'),
        ('unreal', 'Demo.uproject'),
        ('gamemaker', 'Demo.yyp'),
    ],
)
def test_game_engines_detected_as_primary(tmp_path: Path, engine_id: str, rel_marker: str):
    src = tmp_path / f'game-{engine_id}'
    marker_path = src / rel_marker
    marker_path.parent.mkdir(parents=True, exist_ok=True)
    marker_path.write_text('ok', encoding='utf-8')
    detected = detect_project(src)
    assert detected['primary'] == engine_id
    assert engine_id in detected['root_technologies']
    plan = plan_candidate(src, tmp_path / f'out-{engine_id}')
    assert plan['issues'] == []
    assert plan['technology'] == engine_id
    assert plan['output_kind'] == 'game-export'
    assert plan['inno_setup_eligible'] is False
    assert plan['steps']


def test_primary_toolchains_take_precedence_over_other_language_markers(tmp_path: Path):
    src = tmp_path / 'python-with-gemfile'
    src.mkdir()
    (src / 'pyproject.toml').write_text('[project]\nname = "demo"\n', encoding='utf-8')
    (src / 'Gemfile').write_text('', encoding='utf-8')
    assert detect_project(src)['primary'] == 'python'
