"""Static Qt/PyInstaller discovery, safe and evidence-scoped."""
from pathlib import Path
from zipfile import ZipFile

from source_intelligence_catalog import catalogue
from source_intelligence import inspect_local_identity, inspect_zip_identity


def _evidence(doc, group, field):
    return [row for row in doc['groups'][group] if row['field'] == field]


def test_qt_form_resource_and_spec_are_static_evidence():
    docs = {
        'pyproject.toml': {'project': {'name': 'Özgün Qt', 'dependencies': ['PySide6>=6.8', 'pyinstaller']}},
        'ui/main.ui': '<ui version="4.0"><class>MainView</class><widget class="QMainWindow" name="MainView"><property name="windowTitle"><string>Özgün Uygulama</string></property></widget></ui>',
        'ui/icons.qrc': '<RCC><qresource prefix="/app"><file alias="icon.png">../assets/app.ico</file></qresource></RCC>',
        'assets/app.ico': 'binary',
        'build/app.spec': "a = Analysis([])\nexe = EXE(a, name='ÖzgünApp', icon='../assets/app.ico')\n",
    }
    # Parent-directory resources are intentionally not accepted by safe static matching.
    result = catalogue(docs, docs.__getitem__)
    assert _evidence(result, 'architecture', 'qt_ui_class')[0]['value'] == 'MainView'
    assert _evidence(result, 'architecture', 'qt_window_title')[0]['value'] == 'Özgün Uygulama'
    assert _evidence(result, 'build', 'pyinstaller_exe_name')[0]['value'] == 'ÖzgünApp'
    assert not _evidence(result, 'visuals', 'pyinstaller_icon')
    assert not _evidence(result, 'visuals', 'qt_resource_asset')
    assert not result['execution_authorized']


def test_qrc_explicit_icon_and_pyinstaller_literal_icon():
    docs = {
        'requirements.txt': 'PyQt6>=6.7\nPyInstaller>=6',
        'qt_assets.qrc': '<RCC><qresource prefix="/icons"><file alias="app.ico">assets/app.ico</file></qresource></RCC>',
        'assets/app.ico': 'binary',
        'app.spec': "EXE(name='Desktop', icon='assets/app.ico')",
    }
    result = catalogue(docs, docs.__getitem__)
    assert _evidence(result, 'visuals', 'qt_resource_asset')[0]['value'] == 'assets/app.ico'
    assert _evidence(result, 'visuals', 'pyinstaller_icon')[0]['value'] == 'assets/app.ico'
    assert _evidence(result, 'build', 'pyinstaller_exe_name')[0]['value'] == 'Desktop'


def test_expressions_and_malicious_xml_never_run_or_become_declared():
    docs = {
        'requirements.txt': 'PySide6\npyinstaller\n',
        'a.spec': "EXE(name=__import__('os').system('echo BAD'), icon='../../secret.ico')",
        'bad.qrc': '<!DOCTYPE RCC [<!ENTITY x SYSTEM "file:///etc/passwd">]><RCC>&x;</RCC>',
        'unsafe.ui': '<!DOCTYPE ui [<!ENTITY x "bad">]><ui><class>&x;</class></ui>',
    }
    result = catalogue(docs, docs.__getitem__)
    assert not _evidence(result, 'build', 'pyinstaller_exe_name')
    assert not _evidence(result, 'visuals', 'pyinstaller_icon')
    assert not _evidence(result, 'architecture', 'qt_ui_class')
    assert not _evidence(result, 'architecture', 'qt_resource_manifest')


def test_local_and_zip_share_qt_observations(tmp_path):
    docs = {
        'requirements.txt': 'PySide6\npyinstaller\n',
        'forms/window.ui': '<ui><class>Window</class><widget class="QDialog"/></ui>',
        'ui.qrc': '<RCC><qresource><file>assets/icon.ico</file></qresource></RCC>',
        'assets/icon.ico': 'not interpreted',
        'app.spec': "EXE(name='Hello', icon='assets/icon.ico')",
    }
    for name, content in docs.items():
        item = tmp_path / name
        item.parent.mkdir(parents=True, exist_ok=True)
        item.write_text(content, encoding='utf-8')
    local = inspect_local_identity(tmp_path)
    archive = tmp_path.parent / 'source-qt-test.zip'
    with ZipFile(archive, 'w') as z:
        for name, content in docs.items():
            z.writestr(name, content)
    zipped = inspect_zip_identity(archive)
    for group in ('architecture', 'visuals', 'build'):
        def qt_only(profile):
            return [x for x in profile['capabilities']['groups'][group] if x['rule'].startswith(('qt.', 'pyinstaller.spec.EXE'))]
        assert qt_only(local) == qt_only(zipped)
    assert local['identity'].get('name') == zipped['identity'].get('name')


def test_qt_evidence_assigned_to_unique_binding_and_spec_to_packager():
    docs = {
        'requirements.txt': 'PySide6>=6\npyinstaller>=6',
        'form.ui': '<ui><class>Shell</class><widget class="QMainWindow"/></ui>',
        'icons.qrc': '<RCC><qresource><file>app.ico</file></qresource></RCC>',
        'app.ico': 'binary',
        'app.spec': "EXE(name='Product',icon='app.ico')",
    }
    caps = catalogue(docs, docs.__getitem__)['python_subtechnology_coverage']
    qt = next(t for t in caps['subtechnologies'] if t['id'] == 'pyside6')
    pi = next(t for t in caps['subtechnologies'] if t['id'] == 'pyinstaller')
    assert any(e['field'] == 'qt_ui_class' for e in qt['groups']['architecture']['specific_evidence'])
    assert any(e['field'] == 'qt_resource_asset' for e in qt['groups']['visuals']['specific_evidence'])
    assert any(e['field'] == 'pyinstaller_exe_name' for e in pi['groups']['build']['specific_evidence'])
    assert any(e['field'] == 'pyinstaller_icon' for e in pi['groups']['visuals']['specific_evidence'])
    assert qt['all_groups_verified'] is False


def test_mixed_qt_bindings_not_falsely_attributed():
    docs = {
        'requirements.txt': 'PySide6\nPyQt6\npyinstaller',
        'window.ui': '<ui><class>Window</class></ui>',
    }
    caps = catalogue(docs, docs.__getitem__)['python_subtechnology_coverage']
    for slug in ('pyside6', 'pyqt6'):
        qt = next(t for t in caps['subtechnologies'] if t['id'] == slug)
        assert not any(e.get('field') == 'qt_ui_class' for e in qt['groups']['architecture']['specific_evidence'])
