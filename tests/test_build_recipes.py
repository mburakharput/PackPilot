from build_recipes import RECIPES, KINDS, inspect_recipe
from catalog import APPLICATIONS
from common_build_adapter import inspect as inspect_build
from technology_detection import detect_project
from test_recipes import describe
from common_recipe_audit import inspect_source
from unittest.mock import patch
import pytest
import json


def test_all_applications_have_reviewed_recipe_metadata():
    assert set(RECIPES) == set(APPLICATIONS.values()) == set(KINDS)


def test_inspection_is_read_only(tmp_path):
    (tmp_path / 'manifest.json').write_text('{}')
    found, missing = inspect_recipe(tmp_path, 'e-okul-yardimcisi')
    assert found == ['manifest.json'] and missing == []
    assert sorted(p.name for p in tmp_path.iterdir()) == ['manifest.json']


def test_missing_recipe_does_not_execute(tmp_path):
    found, missing = inspect_recipe(tmp_path, 'playlist-studio')
    assert not found and 'packaging/build_windows.py' in missing


def test_python_recipe_normalizes_windows_interpreter_path(tmp_path, monkeypatch):
    import os
    import test_recipes

    (tmp_path / 'main.py').write_text('print("app")')
    tests = tmp_path / 'tests'
    tests.mkdir()
    (tests / 'test_app.py').write_text('def test_app(): pass')
    monkeypatch.setattr(test_recipes.sys, 'executable', r'C:\Tools\Python314\python.exe')

    recipe = describe(tmp_path, 'custom-python-app', '1.0.0')

    assert recipe['commands'][0][0] == os.path.normcase(test_recipes.sys.executable)


def test_ogretmen_asistani_is_not_misclassified_as_python():
    assert 'Next.js' in KINDS['ogretmen-asistani']
    assert 'doğrulanmadı' in KINDS['ogretmen-asistani']


def test_teacher_profile_requires_its_existing_windows_packaging_contract(tmp_path):
    (tmp_path / 'package.json').write_text('{}')
    found, missing = inspect_recipe(tmp_path, 'ogretmen-asistani')
    assert found == ['package.json']
    assert missing == ['package-lock.json', 'desktop/build-windows.ps1',
                       'desktop/setup.iss', '.github/workflows/windows-candidate.yml']


def test_electron_is_distinguished_from_a_regular_next_project(tmp_path):
    package = {
        'dependencies': {'electron': '^38.0.0'},
        'devDependencies': {'electron-builder': '^26.0.0'},
    }
    (tmp_path / 'package.json').write_text(json.dumps(package))
    result = detect_project(tmp_path)
    assert result['primary'] == 'electron'
    assert result['engine_candidates'] == ['electron-builder']
    assert result['build_verified'] is False


def test_next_project_is_not_reported_as_electron(tmp_path):
    package = {'dependencies': {'next': '^16.0.0'}, 'scripts': {'build': 'next build'}}
    (tmp_path / 'package.json').write_text(json.dumps(package))
    result = detect_project(tmp_path)
    assert result['primary'] == 'web'
    assert 'electron' not in result['technologies']


def test_multiple_technology_signals_do_not_claim_build_verification(tmp_path):
    (tmp_path / 'pyproject.toml').write_text('[project]')
    (tmp_path / 'CMakeLists.txt').write_text('project(example)')
    result = detect_project(tmp_path)
    assert result['primary'] == 'multiple'
    assert result['technologies'] == ['cpp', 'python']
    assert result['build_verified'] is False


def test_build_audit_exposes_detection_without_enabling_unverified_profile(tmp_path):
    (tmp_path / 'package.json').write_text(json.dumps({
        'dependencies': {'next': '16'}, 'scripts': {'build': 'next build'}}))
    (tmp_path / 'package-lock.json').write_text('{}')
    (tmp_path / 'desktop').mkdir()
    (tmp_path / 'desktop' / 'setup.iss').write_text('[Setup]')
    (tmp_path / 'desktop' / 'build-windows.ps1').write_text('Write-Output build')
    (tmp_path / 'release-config.json').write_text('{}')
    result = inspect_build(tmp_path, 'ogretmen-asistani')
    assert result['technology']['primary'] == 'web'
    assert result['build_enabled'] is False
    assert result['detected_candidate_plan']['engine'] == 'npm'
    assert result['detected_candidate_plan']['release_eligible'] is False


def test_detects_dotnet_project_file(tmp_path):
    (tmp_path / 'App.csproj').write_text('<Project Sdk="Microsoft.NET.Sdk" />')
    result = detect_project(tmp_path)
    assert result['primary'] == 'dotnet'
    assert 'App.csproj' in result['evidence']


def test_dotnet_recipe_requires_one_test_project_and_uses_dotnet_test(tmp_path):
    (tmp_path / 'App.csproj').write_text('<Project Sdk="Microsoft.NET.Sdk" />')
    tests = tmp_path / 'App.Tests'
    tests.mkdir()
    test_project = tests / 'App.Tests.csproj'
    test_project.write_text('<Project Sdk="Microsoft.NET.Test.Sdk" />')
    (tests / 'SampleTests.cs').write_text('class SampleTests {}')
    recipe = describe(tmp_path, 'new-dotnet-app', '1.0.0')
    assert recipe['mode'] == 'dotnet-tests'
    assert recipe['commands'] == [[
        'dotnet', 'test', str(test_project), '--configuration', 'Release', '--verbosity', 'minimal']]


def test_dotnet_recipe_blocks_missing_or_ambiguous_test_projects(tmp_path):
    (tmp_path / 'App.csproj').write_text('<Project Sdk="Microsoft.NET.Sdk" />')
    with pytest.raises(ValueError, match='test projesi gerekli'):
        describe(tmp_path, 'new-dotnet-app', '1.0.0')
    tests = tmp_path / 'Tests'
    tests.mkdir()
    (tests / 'One.Tests.csproj').write_text('<Project Sdk="Microsoft.NET.Test.Sdk" />')
    (tests / 'Two.Tests.csproj').write_text('<Project Sdk="Microsoft.NET.Test.Sdk" />')
    with pytest.raises(ValueError, match='test projesi gerekli'):
        describe(tmp_path, 'new-dotnet-app', '1.0.0')


def test_detects_maven_and_gradle_java_projects(tmp_path):
    (tmp_path / 'pom.xml').write_text('<project></project>')
    result = detect_project(tmp_path)
    assert result['primary'] == 'java'
    assert 'Maven' in result['engine_candidates']

    java_test = tmp_path / 'src' / 'test' / 'java' / 'ExampleTest.java'
    java_test.parent.mkdir(parents=True)
    java_test.write_text('class ExampleTest {}')
    recipe = describe(tmp_path, 'new-java-app', '1.0.0')
    assert recipe['mode'] == 'maven-tests'
    assert recipe['commands'] == [[
        'mvn.cmd' if __import__('os').name == 'nt' else 'mvn', '-B', 'test']]

    (tmp_path / 'pom.xml').unlink()
    (tmp_path / 'src' / 'test' / 'java' / 'ExampleTest.java').unlink()
    (tmp_path / 'build.gradle.kts').write_text('plugins {}')
    result = detect_project(tmp_path)
    assert result['primary'] == 'java'
    assert 'Gradle' in result['engine_candidates']


def test_cmake_tests_require_one_explicit_matching_preset_set(tmp_path):
    (tmp_path / 'CMakeLists.txt').write_text('project(sample)')
    presets = {
        'version': 6,
        'configurePresets': [{'name': 'ci'}],
        'buildPresets': [{'name': 'ci-build', 'configurePreset': 'ci'}],
        'testPresets': [{'name': 'ci-test', 'configurePreset': 'ci'}],
    }
    (tmp_path / 'CMakePresets.json').write_text(json.dumps(presets))
    recipe = describe(tmp_path, 'new-cpp-app', '1.0.0')
    assert recipe['mode'] == 'cmake-presets'
    assert recipe['commands'] == [
        ['cmake', '--preset', 'ci'],
        ['cmake', '--build', '--preset', 'ci-build'],
        ['ctest', '--preset', 'ci-test'],
    ]


def test_java_recipe_rejects_missing_or_ambiguous_test_motors(tmp_path):
    (tmp_path / 'pom.xml').write_text('<project></project>')
    with pytest.raises(ValueError, match='test kaynağı bulunamadı'):
        describe(tmp_path, 'new-java-app', '1.0.0')
    (tmp_path / 'build.gradle').write_text('plugins {}')
    with pytest.raises(ValueError, match='birlikte bulundu'):
        describe(tmp_path, 'new-java-app', '1.0.0')


def test_detects_browser_extension_and_pyinstaller_recipe(tmp_path):
    (tmp_path / 'manifest.json').write_text(json.dumps({'manifest_version': 3}))
    result = detect_project(tmp_path)
    assert result['primary'] == 'browser-extension'

    (tmp_path / 'manifest.json').unlink()
    (tmp_path / 'app.spec').write_text("# PyInstaller recipe")
    result = detect_project(tmp_path)
    assert result['primary'] == 'python'
    assert 'PyInstaller' in result['engine_candidates']


def test_nested_electron_app_is_detected_beside_nextjs_web_project(tmp_path):
    (tmp_path / 'package.json').write_text(json.dumps({'dependencies': {'next': '16'}}))
    desktop = tmp_path / 'desktop'
    electron = desktop / 'electron'
    electron.mkdir(parents=True)
    (electron / 'package.json').write_text(json.dumps({'name': 'desktop-shell'}))
    (desktop / 'electron-builder.yml').write_text('appId: com.example.app')
    result = detect_project(tmp_path)
    assert result['primary'] == 'web'
    assert result['technologies'] == ['electron', 'node', 'web']
    assert result['root_technologies'] == ['node', 'web']
    assert result['additional_technologies'] == ['electron']
    assert 'electron-builder' in result['engine_candidates']
    assert 'package-scripts' in result['engine_candidates']
    assert 'desktop/electron/package.json' in result['evidence']


def test_detection_reports_existing_build_and_installer_entrypoints(tmp_path):
    (tmp_path / 'desktop').mkdir()
    (tmp_path / 'desktop' / 'build-windows.ps1').write_text('npm run build')
    (tmp_path / 'desktop' / 'setup.iss').write_text('[Setup]')
    result = detect_project(tmp_path)
    # A sole desktop/ wrapper is intentionally unwrapped to its project root.
    # Both recipes must still be discoverable from the same resolved root.
    from project_roots import resolve_project_root
    assert resolve_project_root(tmp_path) == tmp_path / 'desktop'
    assert result['build_entrypoints'] == ['build-windows.ps1']
    assert result['installer_recipes'] == ['setup.iss']
    assert 'Inno Setup' in result['engine_candidates']


def test_rundows_profile_preserves_its_packaging_and_update_contract(tmp_path):
    (tmp_path / 'Windows_Kurulum_Olustur.ps1').write_text('build')
    (tmp_path / 'installer').mkdir()
    (tmp_path / 'installer' / 'rundows.iss').write_text('[Setup]')
    (tmp_path / 'main.py').write_text("APP_VERSION = '0.9.31'\n")
    (tmp_path / 'release-config.json').write_text(json.dumps({'version': '0.9.31'}))
    result = inspect_build(tmp_path, 'rundows')
    profile = result['profile']
    assert profile['engine'] == 'PowerShell + PyInstaller + Inno Setup'
    assert profile['update_contract'] == 'Ed25519 signed update manifest'
    assert profile['entrypoint_present'] and profile['installer_present']
    assert profile['build_route_authorized'] is True
    assert profile['release_enabled'] is False
    assert 'sürüm kaynaklarından' not in ' '.join(profile['problems'])


def test_teacher_profile_does_not_authorize_unverified_release(tmp_path):
    profile = inspect_build(tmp_path, 'ogretmen-asistani')['profile']
    assert profile['engine'] == 'Next.js standalone + PowerShell + Inno Setup'
    assert profile['alternate_candidate'].startswith('Electron Builder NSIS')
    assert not profile['build_route_authorized']
    assert not profile['release_enabled']


def test_profile_reads_app_id_and_declared_versions_without_inventing_them(tmp_path):
    (tmp_path / 'installer').mkdir()
    (tmp_path / 'installer' / 'rundows.iss').write_text(
        '[Setup]\nAppId={{10A435BD-555D-47AF-96A2-4557829C0131}\nAppName=RunDows\nAppVersion=0.9.31\n')
    (tmp_path / 'release-config.json').write_text(json.dumps({
        'version': '0.9.31', 'repository': 'mburakharput/uygulama-guncellemeleri',
        'asset_prefix': 'RunDows', 'tag_prefix': 'RunDows-v', 'signing_public_key': 'a' * 64,
    }))
    observed = inspect_build(tmp_path, 'rundows')['profile']['observed_identity']
    assert observed['application_id'] == '10A435BD-555D-47AF-96A2-4557829C0131'
    assert observed['installer_version'] == '0.9.31'
    assert observed['release_config_version'] == '0.9.31'
    assert observed['trusted_update_key_present'] is True
    assert observed['source_version'] is None


def test_teacher_inno_preprocessor_version_is_read_from_define_before_reference(tmp_path):
    from application_profiles import inspect_profile
    (tmp_path / 'desktop').mkdir()
    (tmp_path / 'desktop' / 'build-windows.ps1').write_text('$version = "1.0.1"', encoding='utf-8')
    (tmp_path / 'desktop' / 'setup.iss').write_text(
        '#ifndef AppVersion\n#define AppVersion "1.0.1"\n#endif\n'
        '[Setup]\nAppVersion={#AppVersion}\nAppName={#AppName}\n', encoding='utf-8')
    profile = inspect_profile('ogretmen-asistani', tmp_path)
    assert profile['observed_identity']['installer_version'] == '1.0.1'
    assert profile['declared_versions']['desktop/setup.iss'] == '1.0.1'


def test_version_disagreement_is_reported_as_a_profile_blocker(tmp_path):
    (tmp_path / 'Windows_Kurulum_Olustur.ps1').write_text('version = release-config.json')
    (tmp_path / 'main.py').write_text("APP_VERSION = '0.9.31'\n")
    (tmp_path / 'installer').mkdir()
    (tmp_path / 'installer' / 'rundows.iss').write_text('[Setup]\nAppVersion=0.9.31\n')
    (tmp_path / 'release-config.json').write_text(json.dumps({'version': '0.9.32'}))
    profile = inspect_build(tmp_path, 'rundows')['profile']
    assert 'Uygulama, derleme ve kurulum sürümleri uyuşmuyor' in profile['problems']


def test_registered_app_without_explicit_profile_gets_non_authorizing_fallback(tmp_path):
    profile = inspect_build(tmp_path, 'mediasist')['profile']
    assert profile['known_profile'] is True
    assert profile['build_entrypoint'] == RECIPES['mediasist'][0]
    assert profile['build_route_authorized'] is False
    assert profile['release_enabled'] is False


def test_unregistered_project_does_not_get_an_invented_profile(tmp_path):
    from application_profiles import inspect_profile
    profile = inspect_profile('unknown-custom-app', tmp_path)
    assert profile['known_profile'] is False
    assert not profile['release_enabled']
    assert profile['problems'] == ['Uygulamaya özel doğrulanmış paketleme profili yok']


def test_new_registered_project_uses_generic_detection_and_test_recipe(tmp_path):
    project = {'id': 'new-node-app', 'name': 'New Node App',
               'repository': 'owner/new-node-app', 'kind': 'windows', 'enabled': True}
    (tmp_path / 'package.json').write_text(json.dumps({
        'name': 'new-node-app', 'scripts': {'build': 'vite build', 'test': 'vitest run'},
        'dependencies': {'vite': '6'},
    }))
    (tmp_path / 'package-lock.json').write_text('{}')
    test_directory = tmp_path / 'tests'
    test_directory.mkdir()
    (test_directory / 'sample.test.js').write_text('test("sample",()=>{});')
    with patch('github_sync.repositories', return_value={'new-node-app': 'owner/new-node-app'}), \
            patch('project_registry.load', return_value=[project]):
        result = inspect_source(tmp_path, 'new-node-app', '1.0.0')
    assert result['technology']['primary'] == 'web'
    assert result['test_available'] is True
    assert result['build_enabled'] is False
    assert result['ready_for_build'] is False
    assert result['profile']['release_enabled'] is False
