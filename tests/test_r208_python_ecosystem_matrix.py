"""r208: every Python subtechnology gets twelve scoped assessments.

Claims are about evidence and reader coverage, not universal parsing support.
"""
from source_intelligence_catalog import catalogue
from source_intelligence_python_coverage import GROUPS, REGISTRY


def _catalogue(data):
    return catalogue(data, data.__getitem__)


def _component(data, slug):
    cov = _catalogue(data)['python_subtechnology_coverage']
    return next(row for row in cov['subtechnologies'] if row['id'] == slug)


def test_all_registered_python_subtechnologies_have_12_group_assessment():
    for slug, entry in REGISTRY.items():
        if slug == 'tkinter':
            data = {'main.py': 'import tkinter\nroot=tkinter.Tk()'}
        elif slug == 'pyinstaller':
            data = {'main.spec': '# not evaluated', 'pyproject.toml': {'project': {'name': 'Demo'}}}
        elif slug == 'briefcase':
            data = {'pyproject.toml': {'project': {'dependencies': ['briefcase']}}}
        else:
            data = {'requirements.txt': entry['dependencies'][0] if entry.get('dependencies') else ''}
        result = _catalogue(data)
        row = next((r for r in result['python_subtechnology_coverage']['subtechnologies'] if r['id'] == slug), None)
        assert row is not None, slug
        assert set(row['groups']) == set(GROUPS), slug
        assert row['groups_assessed'] == 12
        assert row['all_groups_verified'] is False
        for group in GROUPS:
            assert row['groups'][group]['applicability'] == 'undetermined'
            assert row['groups'][group]['reader_support'] in ('partial', 'shared_only', 'not_implemented')
        assert result['execution_authorized'] is False


def test_buildozer_only_detects_kivy_without_requirements():
    data = {'buildozer.spec': '[app]\ntitle = Kişisel Günlük\npackage.name = gunluk\nversion = 1.2.3\n'}
    assert 'python' in _catalogue(data)['routing']['detected_families']
    row = _component(data, 'kivy')
    assert row['detection_level'] == 'candidate'
    assert any(x['field'] == 'kivy_buildozer_title' for x in row['groups']['architecture']['specific_evidence'])
    assert row['groups']['installer']['reader_support'] == 'partial'


def test_kivy_buildozer_scoped_manifest_and_icon():
    data = {'requirements.txt': 'kivy==2.3', 'app/buildozer.spec':
            '[app]\ntitle = Özel Çizim\nversion = 2.1\nicon.filename = app.ico\n'
            'requirements = python3,kivy,pillow==11.0\nandroid.api = 35\n'
            'android.permissions = INTERNET\n', 'app/app.ico': 'binary-not-read'}
    c = _component(data, 'kivy')
    assert any(x['value'] == 'app/app.ico' for x in c['groups']['visuals']['specific_evidence'])
    assert any(x['value'] == '35' for x in c['groups']['build']['specific_evidence'])
    assert any(x['value'].startswith('pillow') for x in c['groups']['dependencies']['specific_evidence'])
    assert c['groups']['installer']['assessment'] == 'component_evidence'


def test_buildozer_does_not_leak_paths_or_parse_secret_values():
    data = {'requirements.txt': 'kivy', 'buildozer.spec':
            '[app]\nicon.filename = ../private/logo.ico\n'
            'title = My App\nandroid.keystore_passwd = superSecretToken\n'
            'android.permissions = INTERNET\n', 'private/logo.ico': 'x'}
    c = _component(data, 'kivy')
    assert not any(x['field'] == 'kivy_icon_filename' for x in c['groups']['visuals']['specific_evidence'])
    all_values = str(c)
    assert 'superSecretToken' not in all_values
    assert '../private' not in all_values


def test_kivy_reader_not_invoked_for_other_python_framework():
    read = []
    docs = {'requirements.txt': 'flet', 'buildozer.spec': '[app]\ntitle = Fake Kivy'}
    def reader(path):
        read.append(path)
        return docs[path]
    result = catalogue(docs, reader)
    # Buildozer is itself a Kivy package signal, so it is intentionally read.
    assert 'kivy' in {x['id'] for x in result['python_subtechnology_coverage']['subtechnologies']}
    assert 'flet' in {x['id'] for x in result['python_subtechnology_coverage']['subtechnologies']}
    assert read.count('buildozer.spec') <= 2


def test_entrypoints_and_python_constraints_from_pyproject():
    docs = {'pyproject.toml': {'project': {
        'name': 'Şehir Defteri', 'requires-python': '>=3.11',
        'scripts': {'defter': 'entry:main', 'evil': 'os.system("whoami")'},
        'gui-scripts': {'defter-gui': 'ui.app:start'},
        'dependencies': ['PySide6>=6.9']}}}
    result = _catalogue(docs)['groups']
    assert any(x['value'] == 'defter=entry:main' for x in result['architecture'])
    assert any(x['value'] == 'defter-gui=ui.app:start' for x in result['architecture'])
    assert not any('os.system' in x['value'] for x in result['architecture'])
    assert any(x['value'] == '>=3.11' for x in result['dependencies'])


def test_pytest_quality_from_python_toml_and_setup_cfg_entrypoint():
    docs = {'pyproject.toml': {'project': {'name': 'Demo'},
            'tool': {'pytest': {'ini_options': {'testpaths': ['tests', '../private']}}, 'ruff': {}}},
            'setup.cfg': '[options.entry_points]\nconsole_scripts = cli = package.main:main\n'}
    groups = _catalogue(docs)['groups']
    assert any(x['value'] == 'tests' for x in groups['quality'])
    assert not any(x['value'] == '../private' for x in groups['quality'])
    assert any(x['value'] == 'cli=package.main:main' for x in groups['architecture'])


def test_web_procfile_only_reports_runner_not_command_or_secrets():
    docs = {'requirements.txt': 'fastapi\n', 'Procfile':
            'web: uvicorn app:main --token SECRET123\nworker: python worker.py --token SECRETABC\n'}
    groups = _catalogue(docs)['groups']
    assert any(x['value'] == 'uvicorn' for x in groups['build'])
    assert all('SECRET' not in str(items) for items in groups.values())
    assert any(x['value'] == 'web' for x in groups['structure'])


def test_no_procfile_scan_for_plain_desktop_project():
    calls=[]
    docs={'requirements.txt': 'PySide6', 'Procfile': 'web: python app.py --token secret'}
    _ = catalogue(docs, lambda p: calls.append(p) or docs[p])
    assert 'Procfile' not in calls


def test_broken_config_ignored_without_execution():
    docs={'requirements.txt': 'kivy', 'buildozer.spec': '[app]\ninvalid = %(execute)s\n',
          'pyproject.toml': 'this is not TOML'}
    result = _catalogue(docs)
    assert result['execution_authorized'] is False
    assert result['publish_authorized'] is False


def test_script_only_pyside6_is_a_candidate_not_runtime_proof():
    docs = {'main.py': 'from PySide6.QtWidgets import QApplication\nraise RuntimeError("never execute")'}
    result = _catalogue(docs)
    p = next(x for x in result['python_subtechnology_coverage']['subtechnologies'] if x['id'] == 'pyside6')
    assert p['detection_level'] == 'candidate'
    assert result['execution_authorized'] is False


def test_web_import_without_declared_dependency_does_not_activate_deep_reader():
    docs = {'pyproject.toml': '[project]\nname="test"\nversion="1.0"\n',
            'main.py': 'from fastapi import FastAPI\nFastAPI(title="Not enough proof")'}
    report = _catalogue(docs)
    assert any(x['field'] == 'framework' and x['value'] == 'FastAPI'
               and x['confidence'] == 'candidate' for x in report['groups']['architecture'])
    assert not any(x['field'] == 'fastapi_title' for x in report['groups']['architecture'])


def test_mixed_nonpython_project_with_main_py_does_not_trigger_python_reader():
    docs = {'Cargo.toml': {'package': {'name': 'rust-app'}},
            'main.py': 'import tkinter\nraise RuntimeError("never run")'}
    calls = []
    report = catalogue(docs, lambda p: calls.append(p) or docs[p])
    assert 'python' not in report['routing']['detected_families']
    assert 'main.py' not in calls


def test_manifest_declared_web_still_scans_framework_details():
    docs = {'requirements.txt': 'fastapi>=0.100',
            'main.py': 'from fastapi import FastAPI\napp=FastAPI(title="Çevrim İçi")'}
    report = _catalogue(docs)
    assert any(x['field'] == 'fastapi_title' and x['value'] == 'Çevrim İçi'
               for x in report['groups']['architecture'])
