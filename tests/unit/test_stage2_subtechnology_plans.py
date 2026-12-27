"""Unit tests for Roadmap Phase 2 sub-technology build planning."""
from __future__ import annotations

import json
from pathlib import Path
import pytest

from packpilot_core.modules.generic_build_plan import plan_candidate


@pytest.mark.parametrize(
    ('lockfile', 'expected_engine', 'expected_first_cmd'),
    [
        ('package-lock.json', 'npm', ['npm.cmd', 'ci']),
        ('pnpm-lock.yaml', 'pnpm', ['pnpm.cmd', 'install', '--frozen-lockfile']),
        ('yarn.lock', 'Yarn', ['yarn.cmd', 'install', '--frozen-lockfile']),
        ('bun.lock', 'Bun', ['bun', 'install', '--frozen-lockfile']),
    ],
)
def test_node_lockfiles_produce_deterministic_plans(
    tmp_path: Path, lockfile: str, expected_engine: str, expected_first_cmd: list[str]
):
    src = tmp_path / 'js-app'
    src.mkdir()
    (src / 'package.json').write_text(
        json.dumps({'name': 'demo', 'scripts': {'build': 'vite build'}}),
        encoding='utf-8',
    )
    (src / lockfile).write_text('', encoding='utf-8')
    plan = plan_candidate(src, tmp_path / 'out')
    assert plan['issues'] == []
    assert plan['engine'] == expected_engine
    assert plan['output_kind'] == 'web-build-candidate'
    assert plan['steps'][0] == expected_first_cmd
    assert plan['steps'][1][-2:] == ['run', 'build']


def test_node_multiple_lockfiles_fail_closed(tmp_path: Path):
    src = tmp_path / 'js-ambiguous'
    src.mkdir()
    (src / 'package.json').write_text(
        json.dumps({'name': 'demo', 'scripts': {'build': 'tsc'}}),
        encoding='utf-8',
    )
    (src / 'package-lock.json').write_text('{}', encoding='utf-8')
    (src / 'pnpm-lock.yaml').write_text('', encoding='utf-8')
    plan = plan_candidate(src, tmp_path / 'out')
    assert plan['steps'] == []
    assert plan['output_kind'] is None
    assert plan['issues']


def test_python_briefcase_and_cx_freeze_plans(tmp_path: Path):
    briefcase_src = tmp_path / 'py-briefcase'
    briefcase_src.mkdir()
    (briefcase_src / 'pyproject.toml').write_text(
        '[project]\nname = "demo"\n[tool.briefcase]\nproject_name = "Demo"\n',
        encoding='utf-8',
    )
    plan_b = plan_candidate(briefcase_src, tmp_path / 'out-b')
    assert plan_b['issues'] == []
    assert plan_b['engine'] == 'Briefcase'
    assert plan_b['output_kind'] == 'python-briefcase-candidate'
    assert plan_b['steps'] == [['briefcase', 'build', 'windows']]

    cx_src = tmp_path / 'py-cxfreeze'
    cx_src.mkdir()
    (cx_src / 'setup.py').write_text(
        'from cx_Freeze import setup, Executable\nsetup(name="Demo", executables=[Executable("app.py")])\n',
        encoding='utf-8',
    )
    plan_c = plan_candidate(cx_src, tmp_path / 'out-c')
    assert plan_c['issues'] == []
    assert plan_c['engine'] == 'cx_Freeze'
    assert plan_c['output_kind'] == 'python-cxfreeze-candidate'
    assert plan_c['steps'] == [['python', 'setup.py', 'build_exe']]

    bare_src = tmp_path / 'py-bare'
    bare_src.mkdir()
    (bare_src / 'app.py').write_text('print("hi")\n', encoding='utf-8')
    plan_bare = plan_candidate(bare_src, tmp_path / 'out-bare')
    assert plan_bare['steps'] == []
    assert plan_bare['issues']


@pytest.mark.parametrize('filename', ['App.fsproj', 'App.vbproj'])
def test_dotnet_fsharp_and_vbnet_project_plans(tmp_path: Path, filename: str):
    src = tmp_path / f'dotnet-{filename}'
    src.mkdir()
    (src / filename).write_text(
        '<Project Sdk="Microsoft.NET.Sdk"><PropertyGroup><OutputType>Exe</OutputType>'
        '<TargetFramework>net8.0-windows</TargetFramework></PropertyGroup></Project>',
        encoding='utf-8',
    )
    plan = plan_candidate(src, tmp_path / 'out')
    assert plan['issues'] == []
    assert plan['engine'] == 'dotnet'
    assert plan['output_kind'] == 'dotnet-publish-directory-candidate'
    assert plan['steps'][0][:2] == ['dotnet', 'publish']


def test_cpp_ninja_and_qmake_plans(tmp_path: Path):
    ninja_src = tmp_path / 'cpp-ninja'
    ninja_src.mkdir()
    (ninja_src / 'main.cpp').write_text('int main() { return 0; }\n', encoding='utf-8')
    (ninja_src / 'build.ninja').write_text('rule cc\n', encoding='utf-8')
    plan_n = plan_candidate(ninja_src, tmp_path / 'out-n')
    assert plan_n['issues'] == []
    assert plan_n['engine'] == 'Ninja'
    assert plan_n['output_kind'] == 'cpp-build-directory-candidate'

    qmake_src = tmp_path / 'cpp-qmake'
    qmake_src.mkdir()
    (qmake_src / 'main.cpp').write_text('int main() { return 0; }\n', encoding='utf-8')
    (qmake_src / 'app.pro').write_text('TEMPLATE = app\nSOURCES += main.cpp\n', encoding='utf-8')
    plan_q = plan_candidate(qmake_src, tmp_path / 'out-q')
    assert plan_q['issues'] == []
    assert plan_q['engine'] == 'qmake'
    assert plan_q['output_kind'] == 'cpp-build-directory-candidate'
    assert plan_q['steps'][0][0] == 'qmake'
