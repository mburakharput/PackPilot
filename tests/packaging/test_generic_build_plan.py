import json
from pathlib import Path

import pytest

from generic_build_plan import plan_candidate


def test_python_spec_yields_isolated_pyinstaller_candidate(tmp_path):
    (tmp_path / 'pyproject.toml').write_text('[project]')
    (tmp_path / 'app.spec').write_text('')
    result = plan_candidate(tmp_path, tmp_path / 'output')
    assert result['engine'] == 'PyInstaller'
    assert result['steps'][0][:5] == ['python', '-m', 'PyInstaller', '--noconfirm', '--clean']
    assert result['candidate_only'] and not result['release_eligible']


def test_node_app_uses_locked_npm_build(tmp_path):
    (tmp_path / 'package.json').write_text(json.dumps({'scripts': {'build': 'next build'}}))
    (tmp_path / 'package-lock.json').write_text('{}')
    result = plan_candidate(tmp_path, tmp_path / 'out')
    assert result['engine'] == 'npm'
    assert result['steps'] == [['npm.cmd', 'ci'], ['npm.cmd', 'run', 'build']]
    assert result['output_kind'] == 'web-build-candidate'
    assert not result['release_eligible']


def test_electron_uses_existing_builder_and_never_publish_flag(tmp_path):
    (tmp_path / 'package.json').write_text(json.dumps({
        'dependencies': {'electron': '^38'},
        'devDependencies': {'electron-builder': '^26'},
        'scripts': {'build': 'electron-builder'},
    }))
    (tmp_path / 'package-lock.json').write_text('{}')
    result = plan_candidate(tmp_path, tmp_path / 'out')
    assert result['engine'] == 'electron-builder'
    assert result['steps'][-1][-2:] == ['--publish', 'never']
    assert not result['release_eligible']


def test_dotnet_publishes_to_managed_candidate_directory(tmp_path):
    project = tmp_path / 'App.csproj'
    project.write_text('<Project Sdk="Microsoft.NET.Sdk" />')
    result = plan_candidate(tmp_path, tmp_path / 'managed' / 'output')
    assert result['engine'] == 'dotnet'
    assert result['steps'] == [[
        'dotnet', 'publish', str(project), '--configuration', 'Release',
        '--output', str(tmp_path / 'managed' / 'output' / 'publish')]]
    assert result['output_kind'] == 'dotnet-publish-directory-candidate'
    assert not result['release_eligible']


def test_maven_and_gradle_have_distinct_candidate_plans(tmp_path):
    (tmp_path / 'pom.xml').write_text('<project/>')
    assert plan_candidate(tmp_path, tmp_path / 'out')['engine'] == 'Maven'
    (tmp_path / 'pom.xml').unlink()
    (tmp_path / 'build.gradle.kts').write_text('plugins {}')
    plan = plan_candidate(tmp_path, tmp_path / 'out')
    assert plan['engine'] == 'Gradle'
    assert plan['steps'][0][-1] == 'build'


def test_cmake_configure_and_build_candidate_are_generated(tmp_path):
    (tmp_path / 'CMakeLists.txt').write_text('project(example)')
    plan = plan_candidate(tmp_path, tmp_path / 'out')
    assert plan['engine'] == 'CMake'
    assert plan['steps'][0][:2] == ['cmake', '-S']
    assert plan['steps'][1][:2] == ['cmake', '--build']
    assert not plan['release_eligible']


def test_ambiguous_mixed_root_is_not_auto_planned(tmp_path):
    (tmp_path / 'pyproject.toml').write_text('[project]')
    (tmp_path / 'CMakeLists.txt').write_text('project(example)')
    plan = plan_candidate(tmp_path, tmp_path / 'out')
    assert plan['technology'] == 'multiple'
    assert not plan['steps']
    assert not plan['release_eligible']


def test_missing_lock_or_multiple_python_specs_fail_closed(tmp_path):
    (tmp_path / 'package.json').write_text(json.dumps({'scripts': {'build': 'next build'}}))
    assert plan_candidate(tmp_path, tmp_path / 'out')['issues']
    (tmp_path / 'package.json').unlink()
    (tmp_path / 'pyproject.toml').write_text('[project]')
    (tmp_path / 'one.spec').write_text('')
    (tmp_path / 'two.spec').write_text('')
    assert plan_candidate(tmp_path, tmp_path / 'out')['issues']


def test_dotnet_application_selection_excludes_declared_test_project(tmp_path):
    from source_candidates import discover_candidates

    app = tmp_path / 'Desktop.csproj'
    app.write_text('<Project><PropertyGroup><UseWPF>true</UseWPF></PropertyGroup></Project>')
    tests = tmp_path / 'Quality.csproj'
    tests.write_text('<Project><PropertyGroup><IsTestProject>true</IsTestProject></PropertyGroup></Project>')
    assert discover_candidates(tmp_path)['dotnet_projects'] == ['Desktop.csproj']
    plan = plan_candidate(tmp_path, tmp_path / 'out')
    assert plan['recipe_candidates'] == ['Desktop.csproj']
    assert plan['steps'][0][2] == str(app)
    assert not plan_candidate(tmp_path, tmp_path / 'out', selected_recipe=tests.name)['steps']


@pytest.mark.parametrize('extra_lock, manager', [('pnpm-lock.yaml', 'npm'), ('', 'yarn@4.0.0')])
def test_electron_refuses_conflicting_package_manager_before_build(tmp_path, extra_lock, manager):
    (tmp_path / 'package.json').write_text(json.dumps({
        'packageManager': manager, 'dependencies': {'electron': '^38'},
        'devDependencies': {'electron-builder': '^26'}, 'scripts': {'build': 'electron-builder'},
    }))
    (tmp_path / 'package-lock.json').write_text('{}')
    if extra_lock:
        (tmp_path / extra_lock).write_text('')
    plan = plan_candidate(tmp_path, tmp_path / 'out')
    assert not plan['steps'] and any('lockfile' in issue or 'package-lock.json' in issue for issue in plan['issues'])


def test_forge_selects_windows_without_downloading_cli(tmp_path):
    (tmp_path / 'package.json').write_text(json.dumps({
        'dependencies': {'electron': '^38'},
        'devDependencies': {'@electron-forge/cli': '^7'}, 'scripts': {'make': 'electron-forge make'},
    }))
    (tmp_path / 'package-lock.json').write_text('{}')
    assert plan_candidate(tmp_path, tmp_path / 'out')['steps'][-1] == [
        'npx.cmd', '--no-install', 'electron-forge', 'make', '--platform', 'win32']


@pytest.mark.parametrize('framework', ['net10.0', 'net10.0-windows;net10.0'])
def test_dotnet_requires_an_unambiguous_windows_desktop_target(tmp_path, framework):
    (tmp_path / 'Desktop.csproj').write_text(
        '<Project><PropertyGroup><UseWindowsForms>true</UseWindowsForms>'
        f'<TargetFrameworks>{framework}</TargetFrameworks></PropertyGroup></Project>')
    plan = plan_candidate(tmp_path, tmp_path / 'out')
    assert not plan['steps']
    assert 'Windows' in plan['issues'][0]
