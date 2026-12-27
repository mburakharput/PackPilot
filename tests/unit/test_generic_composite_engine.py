"""Unit tests for the technology-agnostic generic composite build planner."""
from __future__ import annotations

import json
from pathlib import Path
import pytest

from packpilot_core.modules.generic_build_plan import plan_candidate


def _add_web_frontend(root: Path, lockfile: str = 'package-lock.json', framework: str = 'vite'):
    (root / 'package.json').write_text(
        json.dumps({
            'name': 'frontend',
            'devDependencies': {framework: '^5.0.0'},
            'scripts': {'build': f'{framework} build'},
        }),
        encoding='utf-8',
    )
    (root / lockfile).write_text('', encoding='utf-8')


def test_python_plus_vite_uses_generic_composite_engine(tmp_path: Path):
    src = tmp_path / 'py-vite'
    src.mkdir()
    _add_web_frontend(src, 'pnpm-lock.yaml', 'vite')
    (src / 'app.spec').write_text('# spec\n', encoding='utf-8')

    plan = plan_candidate(src, tmp_path / 'out')
    assert plan['issues'] == []
    assert plan['composite'] is True
    assert plan['technology'] == 'python'
    assert plan['engine'] == 'PyInstaller + pnpm'
    assert plan['output_kind'] == 'python-executable-candidate'
    assert plan['steps'][0] == ['pnpm.cmd', 'install', '--frozen-lockfile']
    assert plan['steps'][1] == ['pnpm.cmd', 'run', 'build']
    assert plan['steps'][2][:3] == ['python', '-m', 'PyInstaller']


def test_dotnet_plus_react_uses_generic_composite_engine(tmp_path: Path):
    src = tmp_path / 'dotnet-react'
    src.mkdir()
    _add_web_frontend(src, 'package-lock.json', 'react')
    (src / 'App.csproj').write_text(
        '<Project Sdk="Microsoft.NET.Sdk"><PropertyGroup><OutputType>Exe</OutputType>'
        '<TargetFramework>net8.0-windows</TargetFramework></PropertyGroup></Project>',
        encoding='utf-8',
    )

    plan = plan_candidate(src, tmp_path / 'out')
    assert plan['issues'] == []
    assert plan['composite'] is True
    assert plan['technology'] == 'dotnet'
    assert plan['engine'] == 'dotnet + npm'
    assert plan['output_kind'] == 'dotnet-publish-directory-candidate'
    assert plan['steps'][0] == ['npm.cmd', 'ci']
    assert plan['steps'][-1][:2] == ['dotnet', 'publish']


def test_go_plus_vue_uses_generic_composite_engine(tmp_path: Path):
    src = tmp_path / 'go-vue'
    src.mkdir()
    _add_web_frontend(src, 'yarn.lock', 'vue')
    (src / 'go.mod').write_text('module demo\ngo 1.24\n', encoding='utf-8')

    plan = plan_candidate(src, tmp_path / 'out')
    assert plan['issues'] == []
    assert plan['composite'] is True
    assert plan['technology'] == 'go'
    assert plan['engine'] == 'Go + Yarn'
    assert plan['output_kind'] == 'go-build-directory-candidate'


def test_java_plus_vite_uses_generic_composite_engine(tmp_path: Path):
    src = tmp_path / 'java-vite'
    src.mkdir()
    _add_web_frontend(src, 'bun.lock', 'vite')
    (src / 'pom.xml').write_text('<project></project>', encoding='utf-8')

    plan = plan_candidate(src, tmp_path / 'out')
    assert plan['issues'] == []
    assert plan['composite'] is True
    assert plan['technology'] == 'java'
    assert plan['engine'] == 'Maven + Bun'
    assert plan['output_kind'] == 'java-package-candidate'


def test_cpp_plus_vite_uses_generic_composite_engine(tmp_path: Path):
    src = tmp_path / 'cpp-vite'
    src.mkdir()
    _add_web_frontend(src, 'package-lock.json', 'vite')
    (src / 'CMakeLists.txt').write_text('cmake_minimum_required(VERSION 3.20)\n', encoding='utf-8')

    plan = plan_candidate(src, tmp_path / 'out')
    assert plan['issues'] == []
    assert plan['composite'] is True
    assert plan['technology'] == 'cpp'
    assert plan['engine'] == 'CMake + npm'
    assert plan['output_kind'] == 'cpp-build-directory-candidate'


def test_rust_plus_vite_uses_generic_composite_engine(tmp_path: Path):
    src = tmp_path / 'rust-vite'
    (src / 'src').mkdir(parents=True)
    _add_web_frontend(src, 'pnpm-lock.yaml', 'vite')
    (src / 'Cargo.toml').write_text('[package]\nname = "demo"\nversion = "1.0.0"\nedition = "2021"\n', encoding='utf-8')
    (src / 'Cargo.lock').write_text('# lock\n', encoding='utf-8')
    (src / 'src' / 'main.rs').write_text('fn main() {}\n', encoding='utf-8')

    plan = plan_candidate(src, tmp_path / 'out')
    assert plan['issues'] == []
    assert plan['composite'] is True
    assert plan['technology'] == 'rust'
    assert plan['output_kind'] == 'rust-windows-payload-candidate'
    assert plan['steps'][0] == ['pnpm.cmd', 'install', '--frozen-lockfile']
    assert any(step[:2] == ['cargo', 'build'] for step in plan['steps'])


def test_rust_electron_preserves_capabilities_under_composite_contract(tmp_path: Path):
    src = tmp_path / 'rust-electron'
    (src / 'src').mkdir(parents=True)
    (src / 'Cargo.toml').write_text('[package]\nname = "demo"\nversion = "1.0.0"\nedition = "2021"\n', encoding='utf-8')
    (src / 'Cargo.lock').write_text('# lock\n', encoding='utf-8')
    (src / 'src' / 'main.rs').write_text('fn main() {}\n', encoding='utf-8')
    (src / 'packpilot-package.json').write_text(json.dumps({'rust': {'artifact': 'electron'}}), encoding='utf-8')
    (src / 'package-lock.json').write_text('{}', encoding='utf-8')
    (src / 'package.json').write_text(
        json.dumps({
            'name': 'demo',
            'version': '1.0.0',
            'devDependencies': {'electron': '^30.0.0', 'electron-builder': '^24.0.0'},
            'scripts': {'build': 'electron-builder'},
            'build': {'extraResources': [{'from': 'build/packpilot-rust', 'to': 'rust-native'}]},
        }),
        encoding='utf-8',
    )

    plan = plan_candidate(src, tmp_path / 'out')
    assert plan['issues'] == []
    assert plan['composite'] is True
    assert plan['components'] == ['Cargo', 'electron-builder']
    assert plan['rust_electron'] == {'native': 'demo.exe', 'kind': 'exe', 'version': '1.0.0'}
    assert plan['extra_tools'] == ['rustc']
    assert any(step[:2] == ['cargo', 'build'] for step in plan['steps'])


def test_competing_hosts_still_fail_closed(tmp_path: Path):
    src = tmp_path / 'go-and-dotnet'
    src.mkdir()
    (src / 'go.mod').write_text('module demo\ngo 1.24\n', encoding='utf-8')
    (src / 'App.csproj').write_text(
        '<Project Sdk="Microsoft.NET.Sdk"><PropertyGroup><OutputType>Exe</OutputType>'
        '<TargetFramework>net8.0-windows</TargetFramework></PropertyGroup></Project>',
        encoding='utf-8',
    )

    plan = plan_candidate(src, tmp_path / 'out')
    assert plan['steps'] == []
    assert plan['selection_required'] is True
    assert plan['issues']


def test_split_folder_frontend_and_backend_composites(tmp_path: Path):
    # 1. frontend (pnpm/Vite) + backend (Go)
    proj1 = tmp_path / 'fullstack-go'
    (proj1 / 'frontend').mkdir(parents=True)
    (proj1 / 'backend').mkdir(parents=True)
    _add_web_frontend(proj1 / 'frontend', 'pnpm-lock.yaml', 'vite')
    (proj1 / 'backend' / 'go.mod').write_text('module api\ngo 1.24\n', encoding='utf-8')

    p1 = plan_candidate(proj1, tmp_path / 'out-1')
    assert p1['issues'] == []
    assert p1['composite'] is True
    assert p1['technology'] == 'go'
    assert p1['frontend_dir'] == 'frontend'
    assert p1['backend_dir'] == 'backend'
    assert p1['steps'][0] == ['pnpm.cmd', '--dir', 'frontend', 'install', '--frozen-lockfile']
    assert p1['steps'][1] == ['pnpm.cmd', '--dir', 'frontend', 'run', 'build']
    assert p1['steps'][2][:2] == ['go', 'build']

    # 2. apps/web (npm/React) + apps/api (.NET)
    proj2 = tmp_path / 'monorepo-dotnet'
    (proj2 / 'apps' / 'web').mkdir(parents=True)
    (proj2 / 'apps' / 'api').mkdir(parents=True)
    _add_web_frontend(proj2 / 'apps' / 'web', 'package-lock.json', 'react')
    (proj2 / 'apps' / 'api' / 'Api.csproj').write_text(
        '<Project Sdk="Microsoft.NET.Sdk"><PropertyGroup><OutputType>Exe</OutputType>'
        '<TargetFramework>net8.0-windows</TargetFramework></PropertyGroup></Project>',
        encoding='utf-8',
    )

    p2 = plan_candidate(proj2, tmp_path / 'out-2')
    assert p2['issues'] == []
    assert p2['composite'] is True
    assert p2['technology'] == 'dotnet'
    assert p2['frontend_dir'] == 'apps/web'
    assert p2['backend_dir'] == 'apps/api'
    assert p2['steps'][0] == ['npm.cmd', '--prefix', 'apps/web', 'ci']

    # 3. client (Yarn/Vue) + server (PHP)
    proj3 = tmp_path / 'fullstack-php'
    (proj3 / 'client').mkdir(parents=True)
    (proj3 / 'server').mkdir(parents=True)
    _add_web_frontend(proj3 / 'client', 'yarn.lock', 'vue')
    (proj3 / 'server' / 'composer.json').write_text('{}', encoding='utf-8')

    p3 = plan_candidate(proj3, tmp_path / 'out-3')
    assert p3['issues'] == []
    assert p3['composite'] is True
    assert p3['technology'] == 'php'
    assert p3['output_kind'] == 'php-package-archive'
    assert p3['steps'][0] == ['yarn.cmd', '--cwd', 'client', 'install', '--frozen-lockfile']


def test_split_folder_multiple_backends_fail_closed(tmp_path: Path):
    proj = tmp_path / 'ambiguous-split'
    (proj / 'frontend').mkdir(parents=True)
    (proj / 'backend').mkdir(parents=True)
    (proj / 'api').mkdir(parents=True)
    _add_web_frontend(proj / 'frontend', 'package-lock.json', 'vite')
    (proj / 'backend' / 'go.mod').write_text('module a\ngo 1.24\n', encoding='utf-8')
    (proj / 'api' / 'composer.json').write_text('{}', encoding='utf-8')

    plan = plan_candidate(proj, tmp_path / 'out')
    assert plan['steps'] == []
    assert plan['selection_required'] is True
    assert plan['issues']
