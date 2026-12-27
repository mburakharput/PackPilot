"""Subtechnology-level evidence and 12-group coverage, without false completeness."""
from source_intelligence_catalog import catalogue
from source_intelligence import inspect_identity
from source_intelligence_python_coverage import GROUPS, assess_python_subtechnologies


def _scan(data):
    return catalogue(data, data.__getitem__)['python_subtechnology_coverage']


def _tech(result, slug):
    return next(t for t in result['subtechnologies'] if t['id'] == slug)


def test_python_qt_and_packager_are_separate():
    doc={'project': {'name':'Öğretmen Aracı', 'dependencies':['PySide6>=6.8', 'pyinstaller>=6.0']}}
    result=_scan({'pyproject.toml':doc,'packaging/main.spec':'# never execute this'})
    assert {t['id'] for t in result['subtechnologies']} == {'pyside6','pyinstaller'}
    qt=_tech(result,'pyside6')
    builder=_tech(result,'pyinstaller')
    assert len(qt['groups']) == len(GROUPS) == 12
    assert qt['groups']['dependencies']['status']=='observed'
    assert builder['groups']['build']['status']=='observed'
    assert qt['groups']['build']['status']=='project_shared'
    assert not qt['groups']['build']['specific_evidence']
    assert not qt['all_groups_verified']
    assert not result['execution_authorized']


def test_related_but_distinct_frameworks_never_misattributed():
    result=_scan({'requirements.txt':'PyQt6==6.9\nFlask==3.1\n', 'assets/icon.ico':'not parsed'})
    assert {x['id'] for x in result['subtechnologies']} == {'pyqt6','flask'}
    for tech in result['subtechnologies']:
        dep=tech['groups']['dependencies']['specific_evidence']
        assert len(dep)==1
        assert dep[0]['value'].lower().startswith('pyqt6' if tech['id']=='pyqt6' else 'flask')
        assert tech['groups']['visuals']['status']=='project_shared'
        assert not tech['groups']['visuals']['specific_evidence']


def test_unknown_technology_does_not_claim_full_coverage():
    result=_scan({'pyproject.toml': {'project':{'name':'library','version':'1.0.0'}}})
    assert result['subtechnologies']==[]


def test_nested_spec_and_no_commands_executed():
    calls=[]
    files={'src/app.spec':'import os; os.system("exit 123")','requirements.txt':'kivy==2.3'}
    result=catalogue(files,lambda p: calls.append(p) or files[p])['python_subtechnology_coverage']
    assert {x['id'] for x in result['subtechnologies']}=={'pyinstaller','kivy'}
    assert 'src/app.spec' not in calls


def test_identity_evidence_is_project_shared_not_per_framework():
    docs={'pyproject.toml': {'project':{'name':'Özel Ürün','version':'1.4', 'dependencies':['flet>=0.2']}}}
    result=inspect_identity(docs, docs.__getitem__)
    tech=_tech(result['capabilities']['python_subtechnology_coverage'],'flet')
    assert tech['groups']['identity']['status']=='project_shared'
    assert any(x['value']=='Özel Ürün' for x in tech['groups']['identity']['project_shared_evidence'])
    assert not tech['all_groups_verified']


def test_absent_facts_are_not_marked_not_applicable():
    result=_scan({'requirements.txt':'fastapi==1.0'})
    tech=_tech(result,'fastapi')
    assert tech['groups']['installer']['status']=='not_found'
    assert tech['groups']['installer']['reader_depth']=='candidate'


def test_shared_installer_is_not_ascribed_to_gui_framework():
    result=_scan({'requirements.txt':'pyside6==6.8', 'installer/main.iss':'[Setup]\nAppName=Test'})
    qt=_tech(result, 'pyside6')
    assert qt['groups']['installer']['status']=='project_shared'
    assert qt['groups']['installer']['specific_evidence']==[]
    assert any(x['value']=='Inno Setup' for x in qt['groups']['installer']['project_shared_evidence'])


def test_only_spec_is_candidate_not_verified_python_framework():
    result=_scan({'pyproject.toml':{'project':{'name':'demo'}},'build/app.spec':'# static source'})
    tool=_tech(result, 'pyinstaller')
    assert tool['detection_level']=='candidate'
    assert tool['all_groups_verified'] is False
