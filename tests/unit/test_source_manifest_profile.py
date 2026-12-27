"""r59: bounded, declarative metadata for coded technology families."""
import json
from zipfile import ZipFile
from source_manifest_profile import declared_profile
from source_manifest_readers import decode_manifest
from expert_project_profile import inspect_profile
from archive_metadata import preview_archive
from tests.helpers.legacy_card_expectations import legacy_card


def inspect(files):
    content = {k: v.encode() if isinstance(v, str) else json.dumps(v).encode()
               for k, v in files.items()}
    return declared_profile(set(content), lambda path: decode_manifest(path, content[path]))


def test_python_identity_entry_pytest_and_spec():
    d = inspect({'pyproject.toml': '[project]\nname="Pilot"\nversion="1.2.3"\nauthors=[{name="Maker"}]',
                 'app.py': '', 'tests/test_app.py': '', 'pilot.spec': ''})
    assert (d['technology'], d['name'], d['version'], d['publisher']) == ('Python', 'Pilot', '1.2.3', 'Maker')
    assert d['entry'] == 'app.py'
    assert d['recipe'] == 'pilot.spec'
    assert d['test_recipe'].startswith('python -m pytest')


def test_node_electron_next_identity_and_test_candidate():
    d = inspect({'package.json': {'name': 'desktop', 'version': '3.0.1', 'author': 'Maker',
                 'main': 'desktop/main.js', 'scripts': {'dist': 'electron-builder', 'test': 'vitest'},
                 'dependencies': {'next': '*', 'electron': '*'}}, 'desktop/main.js': ''})
    assert d['technology'] == 'Next.js + Electron'
    assert d['entry'] == 'desktop/main.js'
    assert d['recipe'] == 'npm run dist'
    assert d['test_recipe'] == 'npm test'


def test_dotnet_and_ambiguous_project_detection():
    project = '<Project Sdk="Microsoft.NET.Sdk"><PropertyGroup><Version>2.0.1</Version><Company>Acme</Company><AssemblyName>Client</AssemblyName><ApplicationIcon>app.ico</ApplicationIcon></PropertyGroup></Project>'
    d = inspect({'Client.csproj': project, 'app.ico': ''})
    assert (d['technology'], d['name'], d['version'], d['publisher']) == ('.NET', 'Client', '2.0.1', 'Acme')
    assert d['entry'] == d['recipe'] == 'Client.csproj'
    other = inspect({'Client.csproj': project, 'Server.csproj': project})
    assert not other.get('entry')  # No silent arbitrary selection.


def test_java_maven_identity_and_test_candidate():
    pom = '<project><modelVersion>4.0.0</modelVersion><groupId>org.demo</groupId><artifactId>demo</artifactId><version>1.8.0</version><name>Demo Java</name></project>'
    d = inspect({'pom.xml': pom, 'src/main/java/DemoApplication.java': '',
                 'src/test/java/DemoTest.java': ''})
    assert d['technology'] == 'Java' and d['version'] == '1.8.0'
    assert d['name'] == 'Demo Java' and d['recipe'] == 'pom.xml'
    assert d['test_recipe'] == 'mvn test'


def test_cpp_and_extension_candidates():
    cpp = inspect({'CMakeLists.txt': 'project(demo)', 'src/main.cpp': '', 'CMakePresets.json': '{}'})
    assert cpp['technology'] == 'C/C++' and cpp['entry'] == 'src/main.cpp'
    ext = inspect({'manifest.json': {'manifest_version': 3, 'name': 'Browser', 'version': '1.0',
                   'background': {'service_worker': 'worker.js'}, 'icons': {'128': 'logo.png'}},
                   'worker.js': '', 'logo.png': ''})
    assert ext['technology'] == 'Chrome / Edge Eklentisi + Manifest V3' and ext['entry'] == 'worker.js'
    assert ext['icon'] == 'logo.png'


def test_local_zip_github_parity_for_dotnet(tmp_path):
    project = '<Project><PropertyGroup><Product>Test App</Product><Version>4.5.6</Version><Company>Studio</Company></PropertyGroup></Project>'
    (tmp_path / 'Demo.csproj').write_text(project)
    local = inspect_profile(str(tmp_path))
    archive = tmp_path / 'source.zip'
    with ZipFile(archive, 'w') as zipped:
        zipped.writestr('wrapped/Demo.csproj', project)
    zipped = inspect_profile(str(archive))
    remote = legacy_card('owner/demo', {'Demo.csproj'}, lambda name: project)
    for value in (local, zipped, remote):
        assert value['version'] == '4.5.6'
        assert value['entry'] == 'Demo.csproj'
        assert value['recipe'] == 'Demo.csproj'


def test_unsafe_paths_and_unknown_values_are_not_invented():
    d = inspect({'package.json': {'main': '../escape.js', 'scripts': {}}, 'escape.js': ''})
    assert not d.get('entry') and not d.get('recipe')
    assert 'test_recipe' not in d
