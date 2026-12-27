"""All family readers use source declarations, never a known application name."""
import base64
import json
from urllib.parse import unquote
from zipfile import ZipFile

import pytest
import github_repository_preview as github
from expert_project_profile import inspect_profile
from source_intelligence import inspect_local_identity, inspect_zip_identity
from source_intelligence_python_coverage import REGISTRY
from source_intelligence_javascript_coverage import TECHNOLOGIES, DEPS


FAMILIES = [
    ('python', {'pyproject.toml': '[project]\nname="unlisted-product"\nversion="2.3.4"\ndependencies=["PySide6>=6.7"]\n', 'main.py': 'APP_NAME="Unlisted Product"\n'}),
    ('javascript', {'package.json': json.dumps({'name':'unlisted-product', 'version':'2.3.4', 'dependencies':{'react':'^19'}})}),
    ('dotnet', {'Product.csproj':'<Project Sdk="Microsoft.NET.Sdk"><PropertyGroup><Product>Unlisted Product</Product><Version>2.3.4</Version><OutputType>WinExe</OutputType></PropertyGroup></Project>'}),
    ('cpp', {'CMakeLists.txt':'cmake_minimum_required(VERSION 3.20)\nproject(UnlistedProduct VERSION 2.3.4 LANGUAGES CXX)\nadd_executable(product main.cpp)\n', 'main.cpp':'int main() { return 0; }'}),
    ('rust', {'Cargo.toml':'[package]\nname="unlisted-product"\nversion="2.3.4"\nedition="2021"\n', 'src/main.rs':'fn main() {}'}),
    ('jvm', {'pom.xml':'<project><modelVersion>4.0.0</modelVersion><groupId>org.example</groupId><artifactId>unlisted-product</artifactId><version>2.3.4</version></project>'}),
    ('go', {'go.mod':'module example.org/unlisted-product\n\ngo 1.22\n', 'main.go':'package main\nfunc main() {}'}),
    ('flutter', {'pubspec.yaml':'name: unlisted_product\nversion: 2.3.4\ndependencies:\n  flutter:\n    sdk: flutter\n', 'lib/main.dart':'void main() {}'}),
    ('apple', {'Info.plist':'<?xml version="1.0"?><plist version="1.0"><dict><key>CFBundleDisplayName</key><string>Unlisted Product</string><key>CFBundleShortVersionString</key><string>2.3.4</string></dict></plist>'}),
    ('games', {'project.godot':'config_version=5\n[application]\nconfig/name="Unlisted Product"\nconfig/version="2.3.4"\n'}),
    ('mobile', {'app/src/main/AndroidManifest.xml':'<manifest xmlns:android="http://schemas.android.com/apk/res/android" package="org.example.unlisted"><application android:label="Unlisted Product"/></manifest>'}),
    ('web', {'manifest.webmanifest':'{"name":"Unlisted Product","start_url":"/","display":"standalone"}'}),
    ('extensions', {'manifest.json':'{"manifest_version":3,"name":"Unlisted Product","version":"2.3.4"}'}),
    ('other', {'composer.json':'{"name":"example/unlisted-product","version":"2.3.4","require":{"php":"^8.2"}}'}),
]


SUBTECHNOLOGIES = [
    ('python:' + slug, {'pyproject.toml':'[project]\nname="unlisted-product"\nversion="2.3.4"\ndependencies=['
                       + json.dumps(record['dependencies'][0]) + ']\n'})
    for slug, record in REGISTRY.items()]
for technology in TECHNOLOGIES:
    package = {'name':'unlisted-product','version':'2.3.4'}
    if technology in DEPS:
        package['dependencies'] = {DEPS[technology][0]:'^1'}
    if technology in ('npm', 'pnpm', 'Yarn'):
        package['packageManager'] = technology.lower() + '@9.0.0'
    files = {'package.json':json.dumps(package)}
    if technology == 'Chrome/Edge eklentileri':
        files['manifest.json'] = '{"manifest_version":3,"name":"Unlisted Product","version":"2.3.4"}'
    SUBTECHNOLOGIES.append(('javascript:' + technology, files))


@pytest.mark.parametrize('family,files', FAMILIES + SUBTECHNOLOGIES,
                         ids=[row[0] for row in FAMILIES + SUBTECHNOLOGIES])
def test_all_families_have_equivalent_folder_zip_github_evidence(tmp_path, monkeypatch, family, files):
    root = tmp_path / 'source'
    root.mkdir()
    archive = tmp_path / 'source.zip'
    with ZipFile(archive, 'w') as zipped:
        for name, body in files.items():
            path = root / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(body, encoding='utf-8')
            zipped.writestr(name, body)
    sha = 'a' * 40
    requests = []
    def api(endpoint, **kwargs):
        requests.append(endpoint)
        if endpoint == 'repos/example/unlisted-product':
            return {'full_name':'example/unlisted-product', 'default_branch':'main'}
        if endpoint == 'repos/example/unlisted-product/commits/main':
            return {'sha':sha}
        if endpoint == 'repos/example/unlisted-product/git/trees/' + sha + '?recursive=1':
            return {'truncated':False, 'tree':[{'path':name,'type':'blob','mode':'100644'} for name in files]}
        prefix = 'repos/example/unlisted-product/contents/'
        if endpoint.startswith(prefix) and endpoint.endswith('?ref=' + sha):
            name = unquote(endpoint[len(prefix):].split('?ref=')[0])
            return {'type':'file','encoding':'base64','content':base64.b64encode(files[name].encode()).decode()}
        if endpoint.endswith('/releases/latest'):
            return {}
        raise AssertionError(endpoint)
    monkeypatch.setattr(github, '_api', api)
    local = inspect_local_identity(root)
    zipped = inspect_zip_identity(archive)
    remote_profile = inspect_profile('example/unlisted-product', mode='github')
    remote = remote_profile['_source_intelligence']
    assert family.split(':')[0] in local['capabilities']['routing']['detected_families']
    for other in (zipped, remote):
        assert other['identity'] == local['identity']
        assert other['technology'] == local['technology']
        # The initial GitHub card deliberately reads only identity manifests;
        # deep 12-group evidence is loaded by the later preparation stage.
        if other is zipped:
            assert other['capabilities']['groups'] == local['capabilities']['groups']
        else:
            assert set(other['capabilities']['groups']) == set(local['capabilities']['groups'])
        assert other['execution_authorized'] is False
    if ':' in family:
        kind, technology = family.split(':', 1)
        key = kind + '_subtechnology_coverage'
        if kind == 'python':
            assert any(record['id'] == technology for record in remote['capabilities'][key]['subtechnologies'])
            if technology not in ('pyinstaller', 'nuitka', 'cx_freeze', 'briefcase'):
                assert REGISTRY[technology]['label'] in remote_profile['technology']
        else:
            assert remote['capabilities'][key][technology]['detected']
    assert remote_profile['technology'] == inspect_profile(root)['technology'] == inspect_profile(archive)['technology']
    assert all('?ref=' + sha in endpoint for endpoint in requests if '/contents/' in endpoint)


def test_conflicting_qt_bindings_are_not_arbitrarily_selected(tmp_path):
    (tmp_path / 'pyproject.toml').write_text('[project]\nname="unlisted"\ndependencies=["PySide6", "PyQt6"]\n')
    snapshot = inspect_local_identity(tmp_path)
    assert snapshot['technology'] == 'Python + PyQt6 + PySide6'
    values = {claim['value'] for claim in snapshot['capabilities']['groups']['architecture']}
    assert {'PySide6 / Qt','PyQt6 / Qt'} <= values


def test_shared_information_displays_framework_and_packaging_tool(tmp_path):
    from source_evidence_contract import evidence_contract
    from source_intelligence_summary import shared_group_details
    (tmp_path / 'pyproject.toml').write_text('[project]\nname="unlisted"\ndependencies=["Flet", "PyInstaller"]\n')
    (tmp_path / 'product.spec').write_text('a = Analysis(["main.py"])\n')
    (tmp_path / 'main.py').write_text('APP_NAME="Unlisted Product"\n')
    snapshot = inspect_local_identity(tmp_path)
    details = shared_group_details(evidence_contract(snapshot))
    assert snapshot['technology'] == 'Python + Flet'
    assert 'Flet' in details and ('pyinstaller' in details.lower())
