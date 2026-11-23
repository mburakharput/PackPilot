"""12-group statuses must distinguish reader gaps from absent project facts."""
from source_intelligence_catalog import catalogue
from source_intelligence_python_coverage import GROUPS


def _component(docs, slug):
    coverage = catalogue(docs, docs.__getitem__)['python_subtechnology_coverage']
    return next(item for item in coverage['subtechnologies'] if item['id'] == slug)


def test_common_installer_reader_remains_project_scoped():
    tech = _component({'requirements.txt': 'fastapi==0.120'}, 'fastapi')
    assert len(tech['groups']) == len(GROUPS) == 12
    installer = tech['groups']['installer']
    assert installer['status'] == 'not_found'  # existing clients remain compatible
    assert installer['assessment'] == 'not_found'
    assert installer['reader_implemented']
    assert installer['reader_scope'] == 'project'
    assert '*.iss [Setup]' in installer['supported_formats']
    assert installer['reader_support'] == 'shared_only' or installer['reader_support'] == 'not_implemented'
    assert installer['applicability'] == 'undetermined'
    assert not tech['all_groups_verified']


def test_missing_security_config_with_supported_reader_is_not_found():
    tech = _component({'requirements.txt': 'django==5.1'}, 'django')
    security = tech['groups']['security']
    assert security['reader_support'] == 'partial'
    assert security['assessment'] == 'not_found'


def test_shared_installer_not_misattributed_to_framework():
    tech = _component({'requirements.txt':'PySide6==6.9', 'installer/setup.iss':'[Setup]\nAppName=Demo'}, 'pyside6')
    installer = tech['groups']['installer']
    assert installer['status'] == 'project_shared'
    assert installer['assessment'] == 'project_evidence_only'
    assert not installer['specific_evidence']


def test_different_frameworks_own_independent_coverage():
    docs = {'requirements.txt':'django==5.1\nflask==3.1',
            'app/settings.py':'DEBUG=False\nSECURE_SSL_REDIRECT=True'}
    d = _component(docs, 'django')['groups']['security']
    f = _component(docs, 'flask')['groups']['security']
    assert d['assessment'] == 'component_evidence'
    assert f['assessment'] == 'project_evidence_only'
    assert not f['specific_evidence']


def test_no_runtime_validation_in_coverage():
    tech = _component({'requirements.txt': 'nuitka==2.6'}, 'nuitka')
    assert tech['groups']['build']['reader_support'] == 'partial'
    assert tech['assessment_counts']['not_found'] >= 0
    assert tech['all_groups_verified'] is False


def test_customtkinter_has_own_12_group_report_not_an_alias_for_tkinter():
    docs = {'requirements.txt': 'customtkinter>=5',
            'main.py': 'import customtkinter\nroot = customtkinter.CTk()\nroot.title("Özel Ekran")'}
    report = catalogue(docs, docs.__getitem__)['python_subtechnology_coverage']
    assert [x['id'] for x in report['subtechnologies']] == ['customtkinter']
    gui = report['subtechnologies'][0]
    assert gui['groups']['architecture']['assessment'] == 'component_evidence'
    assert any(x['field'] == 'tk_window_title' for x in gui['groups']['architecture']['specific_evidence'])
    assert gui['groups_assessed'] == 12

def test_tkinter_and_customtkinter_coexist_without_ownership_guess():
    docs = {'requirements.txt':'tkinter\ncustomtkinter',
            'main.py':'import tkinter\nimport customtkinter\nroot.title("Ambiguous")'}
    report = catalogue(docs, docs.__getitem__)['python_subtechnology_coverage']
    assert {t['id'] for t in report['subtechnologies']} == {'tkinter', 'customtkinter'}
    for tech in report['subtechnologies']:
        assert not any(x['field'] == 'tk_window_title'
                       for x in tech['groups']['architecture']['specific_evidence'])
