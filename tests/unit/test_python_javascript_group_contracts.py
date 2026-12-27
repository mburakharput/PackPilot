"""End-to-end fixtures for all Python and JS subtechnology records."""
import json
from zipfile import ZipFile

import pytest

from source_intelligence import inspect_local_identity, inspect_zip_identity, inspect_identity
from source_intelligence_catalog import catalogue
from source_intelligence_python_coverage import REGISTRY
from source_intelligence_javascript_coverage import TECHNOLOGIES

JS_DEPS = {'Electron': 'electron', 'Electron Builder': 'electron-builder', 'Electron Forge': '@electron-forge/cli',
           'Next.js': 'next', 'React': 'react', 'Vue': 'vue', 'Angular': '@angular/core',
           'Vite': 'vite', 'Webpack': 'webpack', 'TypeScript': 'typescript'}

COMMON = {
    'assets/icon.ico': 'source icon candidate',
    'MANIFEST.in': 'include assets/icon.ico',
    'installer/setup.iss': '[Setup]\nAppName=Example Product\nAppVersion=1.2.3\nAppPublisher=Example Studio\n',
    '.github/workflows/check.yml': 'jobs:\n  checks:\n    runs-on: windows-latest\n    steps:\n      - uses: actions/checkout@v4\n      - run: python -m pytest\n      - run: npm test\n        env:\n          TOKEN: DO-NOT-REPORT\n',
    'latest.json': json.dumps({'version': '1.2.3', 'name': 'Example.exe', 'sha256': 'a' * 64, 'token': 'DO-NOT-REPORT'}),
}


def _write(tmp_path, files):
    project = tmp_path / 'source'
    project.mkdir()
    archive = tmp_path / 'source.zip'
    with ZipFile(archive, 'w') as zipped:
        for name, content in files.items():
            target = project / name
            target.parent.mkdir(exist_ok=True, parents=True)
            target.write_text(content, encoding='utf-8')
            zipped.writestr('wrapper/' + name, content)
    return inspect_local_identity(project), inspect_zip_identity(archive)


@pytest.mark.parametrize('slug', list(REGISTRY))
def test_every_python_subtechnology_has_twelve_sourced_assessments(tmp_path, slug):
    dependency = REGISTRY[slug]['dependencies'][0]
    files = dict(COMMON)
    files['pyproject.toml'] = '[project]\nname="Example Product"\nversion="1.2.3"\ndependencies=[' + json.dumps(dependency) + ']\n[tool.pytest.ini_options]\ntestpaths=["tests"]\n'
    local, zipped = _write(tmp_path, files)
    assert local['capabilities'] == zipped['capabilities']
    reports = local['capabilities']['python_subtechnology_coverage']['subtechnologies']
    record = next(item for item in reports if item['id'] == slug)
    assert len(record['groups']) == 12
    for cell in record['groups'].values():
        assert cell['reader_implemented']
        assert cell['supported_formats']
        assert cell['runtime_verified'] is False
        assert cell['specific_evidence'] or cell['project_shared_evidence'], (slug, cell)
    for group in ('quality', 'installer', 'security', 'source', 'release'):
        assert record['groups'][group]['project_shared_evidence'], (slug, group)
    assert not record['groups']['installer']['specific_evidence']
    assert 'DO-NOT-REPORT' not in str(local)


@pytest.mark.parametrize('technology', TECHNOLOGIES)
def test_every_js_subtechnology_has_twelve_sourced_assessments(tmp_path, technology):
    package = {'name': 'technical-name', 'version': '1.2.3', 'scripts': {'test': 'node --test'},
               'engines': {'node': '>=20'}, 'files': ['dist/*'],
               'repository': {'url': 'https://github.com/owner/example'}, 'private': True}
    files = dict(COMMON)
    if technology in JS_DEPS:
        package['dependencies'] = {JS_DEPS[technology]: '1'}
    if technology in ('npm', 'pnpm', 'Yarn'):
        package['packageManager'] = technology.lower() + '@9.0.0'
    if technology == 'Chrome/Edge eklentileri':
        files['manifest.json'] = '{"manifest_version":3,"name":"Extension","version":"1.2.3"}'
    files['package.json'] = json.dumps(package)
    local, zipped = _write(tmp_path, files)
    assert local['capabilities'] == zipped['capabilities']
    record = local['capabilities']['javascript_subtechnology_coverage'][technology]
    assert record['detected'], technology
    assert len(record['groups']) == 12
    for cell in record['groups'].values():
        assert cell['reader_implemented']
        assert cell['supported_formats']
        assert cell['runtime_verified'] is False
        assert cell['evidence'], (technology, cell)
    for group in ('quality', 'installer', 'security', 'source', 'release'):
        assert record['groups'][group]['evidence'], (technology, group)
    assert all(item.get('shared') for item in record['groups']['installer']['evidence'])
    assert 'DO-NOT-REPORT' not in str(local)


def test_nested_python_components_cannot_borrow_each_others_installer():
    files = {'desktop/requirements.txt': 'PySide6==6.8',
             'desktop/setup.iss': '[Setup]\nAppName=Desktop',
             'api/requirements.txt': 'FastAPI==0.100',
             'api/pyproject.toml': {'project': {'name': 'API', 'dependencies': ['fastapi']}},
             'api/latest.json': {'version': '2.3.4', 'name': 'API.zip'}}
    data = catalogue(files, files.__getitem__)['python_subtechnology_coverage']['subtechnologies']
    qt = next(item for item in data if item['id'] == 'pyside6')
    api = next(item for item in data if item['id'] == 'fastapi')
    assert qt['groups']['installer']['project_shared_evidence']
    assert not api['groups']['installer']['project_shared_evidence']
    assert not qt['groups']['release']['project_shared_evidence']
    assert api['groups']['release']['project_shared_evidence']


def test_flet_explicit_product_metadata(tmp_path):
    files = {'pyproject.toml': '[project]\nname="technical"\nversion="1.2.3"\ndependencies=["flet"]\n[tool.flet]\nproduct="Example Product"\ncompany="Studio"\nbuild_number=4\n[tool.flet.app]\npath="src"\nmodule="main"'}
    local, zipped = _write(tmp_path, files)
    assert local['identity']['name'] == zipped['identity']['name'] == 'Example Product'
    assert local['identity']['publisher'] == 'Studio'
    record = next(item for item in local['capabilities']['python_subtechnology_coverage']['subtechnologies'] if item['id'] == 'flet')
    assert record['groups']['build']['specific_evidence']
    assert record['groups']['structure']['specific_evidence']


def test_briefcase_inherited_identity_icon_and_dependencies(tmp_path):
    files = {'pyproject.toml': '[tool.briefcase]\nversion="2.3.4"\nauthor="Studio"\n[tool.briefcase.app.sample]\nformal_name="Example Product"\nicon="assets/icon"\nsources=["src"]\nrequires=["PySide6>=6"]\n[tool.briefcase.app.sample.windows]\n',
             'assets/icon.ico': ''}
    local, zipped = _write(tmp_path, files)
    assert local['identity']['name'] == zipped['identity']['name'] == 'Example Product'
    assert local['identity']['version'] == '2.3.4'
    record = next(item for item in local['capabilities']['python_subtechnology_coverage']['subtechnologies'] if item['id'] == 'briefcase')
    assert record['groups']['visuals']['specific_evidence'][0]['value'] == 'assets/icon.ico'
    assert any(item['value'] == 'PySide6>=6' for item in record['groups']['dependencies']['specific_evidence'])


def test_distinct_qt_components_keep_resource_ownership():
    files = {'one/requirements.txt': 'PySide6', 'two/requirements.txt': 'PyQt6',
             'one/form.ui': '<ui><class>One</class><widget class="QWidget" name="main"/></ui>',
             'two/form.ui': '<ui><class>Two</class><widget class="QWidget" name="main"/></ui>'}
    report = catalogue(files, files.__getitem__)['python_subtechnology_coverage']
    for record in report['subtechnologies']:
        expected = 'one/form.ui' if record['id'] == 'pyside6' else 'two/form.ui'
        classes = [item for item in record['groups']['architecture']['specific_evidence'] if item['field'] == 'qt_ui_class']
        assert [item['source'] for item in classes] == [expected]


@pytest.mark.parametrize('dependency, source, expected_rule', [
    ('tkinter', 'import tkinter\nroot = tkinter.Tk()\nroot.title("Window")', 'tkinter.ast.title'),
    ('customtkinter', 'import customtkinter\nroot = customtkinter.CTk()\nroot.title("Window")', 'customtkinter.ast.title'),
    ('fastapi', 'from fastapi import FastAPI\napp = FastAPI(title="Product", version="2.3.4")', 'fastapi.ast.argument'),
    ('flask', 'from flask import Flask\napp=Flask(__name__)\napp.config.from_mapping(DEBUG=False)', 'flask.ast.security_switch'),
    ('nuitka', '# nuitka-project: --onefile\nraise RuntimeError("never run")', 'nuitka.project-comment'),
])
def test_real_folder_and_zip_reach_static_python_source_readers(tmp_path, dependency, source, expected_rule):
    files = {'pyproject.toml': '[project]\nname="Example"\ndependencies=[' + json.dumps(dependency) + ']',
             'main.py': source}
    local, zipped = _write(tmp_path, files)
    assert local['capabilities'] == zipped['capabilities']
    assert any(rule == expected_rule for rule in local['capabilities']['rules']), local['capabilities']['rules']


def test_nested_python_manifests_and_qml_reach_real_adapters(tmp_path):
    files = {'desktop/pyproject.toml': '[project]\nname="Desktop"\ndependencies=["PySide6"]',
             'desktop/Main.qml': 'import QtQuick 2.15\nWindow {}',
             'desktop/test.pro': 'QT += core gui\nTARGET = Sample',
             'api/pyproject.toml': '[project]\nname="API"\ndependencies=["FastAPI"]'}
    local, zipped = _write(tmp_path, files)
    assert local['capabilities'] == zipped['capabilities']
    report = local['capabilities']['python_subtechnology_coverage']['subtechnologies']
    qt = next(item for item in report if item['id'] == 'pyside6')
    api = next(item for item in report if item['id'] == 'fastapi')
    assert any(item['source'] == 'desktop/Main.qml' for item in qt['groups']['dependencies']['specific_evidence'])
    assert not any(item['source'].startswith('desktop/') for item in api['groups']['build']['specific_evidence'])


def test_node_exports_links_and_publish_config_do_not_reveal_credentials():
    files = {'package.json': {'name': 'Example', 'repository': {'url': 'git+https://github.com/owner/example'},
                              'exports': {'.': {'import': './index.js', 'require': './index.cjs'}},
                              'publishConfig': {'registry': 'https://SECRET@private/index', '_authToken': 'SECRET'},
                              'private': False}}
    result = catalogue(files, files.__getitem__)
    assert 'SECRET' not in str(result)
    assert any(item['value'] == 'https://github.com/owner/example' for item in result['groups']['source'])
    assert {item['value'] for item in result['groups']['architecture'] if item['field'] == 'export_entry'} == {'./index.js', './index.cjs'}


def test_private_dependency_locations_never_enter_family_reports():
    files = {'pyproject.toml': {'project': {'name': 'Example', 'dependencies': [
        'flet', 'private @ https://SECRET@private/repository']}},
        'package.json': {'dependencies': {'electron': 'git+https://SECRET@private/repository'}}}
    report = catalogue(files, files.__getitem__)
    assert 'SECRET' not in str(report)
    assert any(item['value'] == 'electron@[external declaration]' for item in report['groups']['dependencies'])


@pytest.mark.parametrize('name, content, field, value', [
    ('installer/setup.nsi', 'Name "Example"\nOutFile "release/Example.exe"', 'nsis_outfile', 'release/Example.exe'),
    ('installer/setup.wxs', '<Wix xmlns="http://wixtoolset.org/schemas/v4/wxs"><Package Name="Example" Version="1.2.3" Manufacturer="Studio"/></Wix>',
     'wix_name', 'Example'),
])
def test_project_installer_literal_readers_preserve_project_scope(tmp_path, name, content, field, value):
    files = {'package.json': '{"name":"Example"}', name: content}
    local, zipped = _write(tmp_path, files)
    assert local['capabilities'] == zipped['capabilities']
    cells = local['capabilities']['javascript_subtechnology_coverage']['Node.js']['groups']
    claim = next(item for item in cells['installer']['evidence'] if item['field'] == field)
    assert claim['value'] == value
    assert claim['shared'] is True


@pytest.mark.parametrize('name, content', [
    ('setup.nsi', 'OutFile "https://SECRET@private/Example.exe"'),
    ('setup.wxs', '<!DOCTYPE Wix [<!ENTITY x "SECRET">]><Wix><Package Name="&x;"/></Wix>'),
])
def test_installer_secret_expressions_are_not_reported(name, content):
    files = {'package.json': {'name': 'Example'}, name: content}
    report = catalogue(files, files.__getitem__)
    assert 'SECRET' not in str(report)
