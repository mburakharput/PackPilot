import json

import pytest

from generic_build_plan import plan_candidate, check_plan_tools
from tool_check import check_tools


def java_project(root, **overrides):
    settings = {'source_dir': 'src', 'main_jar': 'App.jar', 'main_class': 'demo.App', **overrides}
    (root / 'pilotage-package.json').write_text(json.dumps({'java': settings}))
    (root / 'src').mkdir()
    (root / 'src' / 'App.java').write_text('package demo; public class App {}')


def test_plain_jdk_plan_uses_installed_javac_and_jar(tmp_path):
    java_project(tmp_path)
    plan = plan_candidate(tmp_path, tmp_path / 'work')
    assert plan['engine'] == 'JDK'
    assert plan['output_kind'] == 'java-package-candidate'
    assert [step[0] for step in plan['steps']] == ['javac', 'jar']
    assert not plan['issues'] and not plan['release_eligible']


def test_java_source_cannot_escape_project(tmp_path):
    java_project(tmp_path, source_dir='../outside')
    plan = plan_candidate(tmp_path, tmp_path / 'work')
    assert plan['issues'] and not plan['steps']


def test_java_requires_explicit_main_class(tmp_path):
    java_project(tmp_path, main_class=None)
    assert plan_candidate(tmp_path, tmp_path / 'work')['issues']


def test_jdk_and_maven_are_not_silently_mixed(tmp_path):
    java_project(tmp_path)
    (tmp_path / 'pom.xml').write_text('<project/>')
    plan = plan_candidate(tmp_path, tmp_path / 'work')
    assert plan['issues'] and not plan['steps']


def test_visual_studio_bundled_tools_are_discovered_without_path(tmp_path):
    installation = tmp_path / 'Microsoft Visual Studio/2022/BuildTools'
    cmake = installation / 'Common7/IDE/CommonExtensions/Microsoft/CMake/CMake/bin/cmake.exe'
    compiler = installation / 'VC/Tools/MSVC/14.44/bin/Hostx64/x64/cl.exe'
    for file in (cmake, compiler):
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_bytes(b'tool placeholder')
    result = check_tools(which=lambda _: None, env={'ProgramFiles(x86)': str(tmp_path)})
    assert result['cmake']['path'] == str(cmake)
    assert result['cxx']['path'] == str(compiler)


def test_plan_tool_check_uses_discovered_cmake(monkeypatch):
    monkeypatch.setattr('generic_build_plan.shutil.which', lambda _: None)
    monkeypatch.setattr('tool_check.check_tools', lambda: {'cmake': {'path': 'C:/VS/cmake.exe'}})
    result = check_plan_tools({'steps': [['cmake', '--version']], 'issues': []})
    assert result['ready']
    assert result['found'][0]['path'] == 'C:/VS/cmake.exe'


@pytest.mark.parametrize('technology,engine', [('dotnet', 'dotnet'), ('cpp', 'CMake'), ('java', 'JDK')])
def test_real_example_sources_have_complete_build_recipes(tmp_path, technology, engine):
    from tools.run_adapter_samples_133 import sample
    from packaging_contract import identity
    source = tmp_path / technology
    name = sample(source, technology)
    plan = plan_candidate(source, tmp_path / 'work')
    assert plan['engine'] == engine and not plan['issues']
    metadata = identity(source, name, '1.3.3')
    assert metadata['publisher'] == 'mburakharput'
    assert metadata['license_sha256']
    assert metadata['app_id'].endswith(technology)


def test_framework_dependency_is_recorded_in_runtime_evidence(tmp_path):
    from runtime_payload_adapters import verify_runtime_payload
    (tmp_path / 'App.exe').write_bytes(b'placeholder')
    (tmp_path / 'App.dll').write_bytes(b'placeholder')
    (tmp_path / 'App.deps.json').write_text('{}')
    framework = {'name': 'Microsoft.NETCore.App', 'version': '10.0.0'}
    (tmp_path / 'App.runtimeconfig.json').write_text(json.dumps({'runtimeOptions': {'framework': framework}}))
    assert verify_runtime_payload(tmp_path, 'dotnet')['required_frameworks'] == [framework]
