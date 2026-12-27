"""End-to-end Expert/Auto/Release Center pipeline tests across all families.

Verifies detect_project -> test_recipes.describe -> plan_candidate ->
candidate_validation.preflight -> candidate_validation.verify_candidate.
"""
from __future__ import annotations

import json
from pathlib import Path
import pytest

from packpilot_core.modules.generic_build_plan import plan_candidate
from packpilot_core.modules.technology_detection import detect_project
from src.packaging.test_recipes import describe as describe_tests
from src.signing.candidate_validation import preflight, verify_candidate


def test_flutter_end_to_end_detect_test_plan_preflight(tmp_path: Path):
    src = tmp_path / 'flutter-app'
    (src / 'windows').mkdir(parents=True)
    (src / 'test').mkdir(parents=True)
    (src / 'pubspec.yaml').write_text('name: demo\n', encoding='utf-8')
    (src / 'test' / 'widget_test.dart').write_text('void main() {}\n', encoding='utf-8')

    assert detect_project(src)['primary'] == 'flutter'
    tests = describe_tests(src, 'generic-project', '1.0.0')
    assert tests['mode'] == 'flutter-tests'
    assert tests['commands'] == [['flutter', 'test']]
    plan = plan_candidate(src, tmp_path / 'out')
    assert plan['issues'] == []
    assert plan['output_kind'] == 'flutter-windows-directory-candidate'
    assert preflight(src, 'flutter')['ready'] is True


def test_kotlin_gradle_end_to_end_test_and_build_plan(tmp_path: Path):
    src = tmp_path / 'kotlin-app'
    (src / 'src' / 'test' / 'kotlin').mkdir(parents=True)
    (src / 'build.gradle.kts').write_text('plugins { kotlin("jvm") }\n', encoding='utf-8')
    (src / 'src' / 'test' / 'kotlin' / 'AppTest.kt').write_text('class AppTest\n', encoding='utf-8')

    assert detect_project(src)['primary'] == 'java'
    tests = describe_tests(src, 'generic-project', '1.0.0')
    assert tests['mode'] == 'gradle-tests'
    plan = plan_candidate(src, tmp_path / 'out')
    assert plan['issues'] == []
    assert plan['engine'] == 'Gradle'
    assert preflight(src, 'java')['ready'] is True


def test_generic_browser_extension_test_recipe(tmp_path: Path):
    src = tmp_path / 'ext-app'
    src.mkdir()
    (src / 'manifest.json').write_text(
        json.dumps({'manifest_version': 3, 'name': 'Demo', 'version': '1.0.0'}),
        encoding='utf-8',
    )
    (src / 'bg.js').write_text('console.log("ok");\n', encoding='utf-8')

    assert detect_project(src)['primary'] == 'browser-extension'
    tests = describe_tests(src, 'generic-project', '1.0.0')
    assert tests['mode'] == 'extension-checks'
    assert any(cmd[:2] == ['node', '--check'] for cmd in tests['commands'])


@pytest.mark.parametrize(
    ('lang', 'marker', 'expected_mode'),
    [
        ('php', 'composer.json', 'php-tests'),
        ('ruby', 'Gemfile', 'ruby-tests'),
        ('zig', 'build.zig', 'zig-tests'),
        ('elixir', 'mix.exs', 'elixir-tests'),
        ('haskell', 'app.cabal', 'haskell-tests'),
        ('nim', 'demo.nimble', 'nim-tests'),
    ],
)
def test_other_languages_test_recipes_and_preflight(
    tmp_path: Path, lang: str, marker: str, expected_mode: str
):
    src = tmp_path / f'e2e-{lang}'
    src.mkdir()
    (src / marker).write_text('', encoding='utf-8')

    assert detect_project(src)['primary'] == lang
    tests = describe_tests(src, 'generic-project', '1.0.0')
    assert tests['mode'] == expected_mode
    assert tests['commands']
    plan = plan_candidate(src, tmp_path / f'out-{lang}')
    assert plan['issues'] == []
    assert preflight(src, lang)['ready'] is True


@pytest.mark.parametrize(
    ('tech', 'output_kind'),
    [
        ('php', 'php-package-archive'),
        ('ruby', 'ruby-bundle-archive'),
        ('elixir', 'otp-release-archive'),
        ('lua', 'lua-rock-archive'),
        ('godot', 'game-export'),
        ('unity', 'game-export'),
    ],
)
def test_candidate_validation_accepts_non_exe_families(
    tmp_path: Path, tech: str, output_kind: str
):
    out = tmp_path / f'dist-{tech}'
    out.mkdir()
    (out / 'artifact.dat').write_bytes(b'non-empty-payload')
    report = verify_candidate(out, tech, output_kind=output_kind)
    assert report['verified'] is True
    assert report['technology'] == tech
    assert report['output_kind'] == output_kind
    assert report['file_count'] == 1


def test_preflight_accepts_pnpm_and_fsharp(tmp_path: Path):
    js = tmp_path / 'pnpm-app'
    js.mkdir()
    (js / 'package.json').write_text(json.dumps({'name': 'x', 'scripts': {'build': 'vite'}}), encoding='utf-8')
    (js / 'pnpm-lock.yaml').write_text('lockfileVersion: 9\n', encoding='utf-8')
    assert preflight(js, 'node')['ready'] is True

    fs = tmp_path / 'fsharp-app'
    fs.mkdir()
    (fs / 'App.fsproj').write_text('<Project Sdk="Microsoft.NET.Sdk"></Project>', encoding='utf-8')
    assert preflight(fs, 'dotnet')['ready'] is True
