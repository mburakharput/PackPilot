"""Shared, non-executing metadata contract for source folder and archive."""
import io
import json
from zipfile import ZipFile

import pytest

from source_manifest_profile import declared_profile
from source_manifest_readers import decode_manifest
from archive_metadata import preview_archive
from package_form_metadata import preview_fields
from expert_project_profile import inspect_profile, merge_edits
from source_package_adapter import supported_customization_adapter


SAMPLES = [
    ({'Cargo.toml': '[package]\nname="atlas"\nversion="1.2.3"\nauthors=["Studio"]\n',
      'src/main.rs': 'fn main() {}', 'tests/example.rs': ''},
     'Rust', 'atlas', '1.2.3', 'Cargo.toml'),
    ({'go.mod': 'module example.com/apps/atlas\ngo 1.24\n', 'main.go': 'package main', 'check_test.go': 'package main'},
     'Go', '', '', 'go.mod'),
    ({'pubspec.yaml': 'name: atlas\nversion: 2.3.4+5\n', 'lib/main.dart': 'void main(){}',
      'test/unit_test.dart': ''}, 'Flutter / Dart', 'atlas', '2.3.4+5', 'pubspec.yaml'),
    ({'build.gradle.kts': 'plugins { java }\nversion = "4.5.6"\n',
      'src/test/java/ATest.java': ''}, 'Java', '', '4.5.6', 'build.gradle.kts'),
    ({'Demo.csproj': '<Project><PropertyGroup><AssemblyName>Atlas</AssemblyName></PropertyGroup></Project>',
      'Directory.Build.props': '<Project><PropertyGroup><Version>3.4.5</Version></PropertyGroup></Project>'},
     '.NET', 'Atlas', '3.4.5', 'Demo.csproj'),
    ({'pyproject.toml': '[project]\nname="atlas"\nversion="1.2.3"\n', 'app.py': 'print(1)'},
     'Python', 'atlas', '1.2.3', ''),
    ({'package.json': json.dumps({'name': 'atlas', 'version': '2.3.4', 'scripts': {'build': 'vite build'}})},
     'Node.js', 'atlas', '2.3.4', 'npm run build'),
    ({'pom.xml': '<project><artifactId>atlas</artifactId><version>5.6.7</version></project>'},
     'Java', 'atlas', '5.6.7', 'pom.xml'),
    ({'CMakeLists.txt': 'project(atlas VERSION 1.2.3)'},
     'C/C++', 'atlas', '1.2.3', 'CMakeLists.txt'),
    ({'requirements.txt': '', 'build-windows.ps1': 'param()',
      'windows-build.json': '{"schema":1,"application":"Atlas","executable":"Atlas.exe"}',
      'release-config.json': '{"version":"2026.10.28.2"}',
      'packaging/Atlas.spec': "root = Path(SPECPATH).parent\na = Analysis([str(root / 'app' / 'start.py')])",
      'app/start.py': '',
      'packaging/setup.iss': '[Setup]\nAppName=Atlas\nAppPublisher=Studio\n'},
     'Python', 'Atlas', '2026.10.28.2', ''),
]


@pytest.mark.parametrize('files,technology,name,version,recipe', SAMPLES)
def test_same_metadata_for_folder_archive_and_shared_reader(tmp_path, files, technology, name, version, recipe):
    source = tmp_path/'source'; source.mkdir()
    for filename, content in files.items():
        target = source/filename; target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(content, encoding='utf-8')
    pure = declared_profile(set(files), lambda n: decode_manifest(n, files[n].encode()))
    zip_path = tmp_path/'source.zip'
    with ZipFile(zip_path, 'w') as z:
        for filename, content in files.items():
            z.writestr('wrapped/' + filename, content)
    for profile in (pure, preview_fields(str(source)), preview_archive(zip_path), inspect_profile(str(source)), inspect_profile(str(zip_path))):
        assert profile.get('version', '') == version, (profile, version)
        assert profile.get('name', '') == name, (profile, name)
        expected_recipe = recipe
        if ('windows-build.json' in files and
                profile.get('_discovered_build_plan', '').startswith('PackPilot Setup · ')):
            expected_recipe = 'build-windows.ps1'
        assert profile.get('recipe', '') == expected_recipe, (profile, expected_recipe)
        assert profile.get('technology', profile.get('engine', '')) == technology, profile
        if 'windows-build.json' in files:
            assert profile['entry'] == 'app/start.py'
            assert profile['publisher'] == 'Studio'


def test_unknown_version_and_new_source_do_not_inherit_previous_release():
    source = {'name': 'New', 'version': '', 'technology': 'Go'}
    merged = merge_edits(source, {'name': 'Edited', 'version': '9.9.9'})
    assert merged['version'] == '9.9.9'  # UI deliberately filters version from edits before passing.
    actual = merge_edits(source, {key: value for key, value in {'name': 'Edited', 'version': '9.9.9'}.items() if key != 'version'})
    assert actual['version'] == ''
    assert supported_customization_adapter({'technology': 'Rust', 'recipe': 'Cargo.toml'}) == 'none'
    assert supported_customization_adapter({'technology': 'Electron', 'recipe': 'npm run dist'}) == 'inno'
    assert supported_customization_adapter({
        '_composite': True, 'recipe': 'installer/build-windows.ps1',
        '_discovered_build_plan': 'Windows Setup · installer/build-windows.ps1 + installer/Demo.iss',
    }) == 'inno'


def test_native_installer_options_follow_windows_output_capability():
    for technology in ('Python', '.NET', 'C/C++', 'Electron', 'Next.js + Electron'):
        assert supported_customization_adapter({'technology': technology}) == 'inno'
    for technology in ('Node.js', 'Next.js', 'Web', 'Tarayıcı eklentisi', 'Java'):
        assert supported_customization_adapter({'technology': technology}) == 'none'
    files = {'pom.xml': '<project><artifactId>app</artifactId></project>',
             'packpilot-package.json': '{"java":{"main_jar":"App.jar"}}'}
    profile = declared_profile(files, lambda name: decode_manifest(name, files[name].encode()))
    assert supported_customization_adapter(profile) == 'inno'


def test_msbuild_dynamic_version_is_not_invented():
    files = {'Demo.csproj': '<Project><PropertyGroup><Version>$(ReleaseVersion)</Version></PropertyGroup></Project>'}
    profile = declared_profile(files, lambda n: decode_manifest(n, files[n].encode()))
    assert not profile.get('version')


def test_ambiguous_dotnet_projects_not_arbitrarily_selected():
    files = {'A.csproj': '<Project/>', 'B.csproj': '<Project/>'}
    profile = declared_profile(files, lambda n: decode_manifest(n, files[n].encode()))
    assert profile['technology'] == '.NET'
    assert 'entry' not in profile and 'recipe' not in profile
