from source_intelligence_catalog import catalogue


def facts(result, group, field):
    return [x['value'] for x in result['groups'][group] if x['field'] == field]


def scan(files):
    return catalogue(files, files.__getitem__)


def test_qml_qmake_declarative_fields():
    result = scan({'requirements.txt':'PySide6>=6.8',
                   'ui/Main.qml':'import QtQuick 2.15\nimport QtQuick.Controls 2.15\nComponent {}',
                   'desktop.pro':'TARGET = Merhaba\nVERSION = 2.1\nQT += core gui\nICON = assets/icon.ico\n',
                   'assets/icon.ico':'binary'})
    assert 'QtQuick' in facts(result,'dependencies','qt_qml_module')
    assert 'QtQuick.Controls' in facts(result,'dependencies','qt_qml_module')
    assert 'Merhaba' in facts(result,'build','qt_qmake_target')
    assert '2.1' in facts(result,'build','qt_qmake_version')
    assert 'assets/icon.ico' in facts(result,'visuals','qt_qmake_icon')


def test_qml_qmake_reject_dynamic_and_unsafe_paths():
    result = scan({'requirements.txt':'PyQt6',
                   'Main.qml':'import QtQuick 2.15\nimport __import__("os")',
                   'app.pro':'TARGET = $$system(whoami)\nICON = ../outside.ico\n',
                   'outside.ico':'binary'})
    assert not facts(result,'build','qt_qmake_target')
    assert not facts(result,'visuals','qt_qmake_icon')
    assert facts(result,'dependencies','qt_qml_module') == ['QtQuick']


def test_packagers_declarations_and_no_execution():
    result = scan({'pyproject.toml': {'project': {'dependencies':['briefcase','cx-Freeze','Nuitka']},
                       'tool': {'briefcase': {'app': {'demo': {'formal_name':'Örnek Ürün', 'version':'1.2', 'windows':{'system_installer':True}}}},
                                'cxfreeze': {'build_exe':'build/windows','packages':['PySide6']}}},
                   'main.py': '# nuitka-project: --standalone\n# nuitka-project: --windows-icon-from-ico=assets/icon.ico\n# nuitka-project: --output-filename=$(rm -rf /)\nprint("never execute")'})
    assert 'Örnek Ürün' in facts(result,'architecture','briefcase_formal_name')
    assert 'windows' in facts(result,'build','briefcase_target')
    assert 'PySide6' in facts(result,'build','cx_freeze_packages')
    assert '--standalone' in facts(result,'build','nuitka_option')
    assert len(facts(result,'build','nuitka_option')) == 2
    assert result['execution_authorized'] is False


def test_irrelevant_family_does_not_read_nuitka_or_qml():
    docs={'Cargo.toml':{'package':{'name':'demo'}},'Main.qml':'import QtQuick 2.0','main.py':'# nuitka-project: --standalone'}
    read=[]
    def getter(path):
        read.append(path)
        return docs[path]
    result=catalogue(docs,getter)
    assert 'Main.qml' not in read and 'main.py' not in read
    assert not facts(result,'build','nuitka_option')


def test_packagers_have_own_component_evidence():
    doc = scan({'pyproject.toml':{'tool':{'briefcase':{'app':{'editor':{'formal_name':'Editör','windows':{}}}},
                                         'cxfreeze':{'packages':['PySide6']}}},
                'main.py':'# nuitka-project: --standalone'})
    components={c['id']:c for c in doc['python_subtechnology_coverage']['subtechnologies']}
    assert {'briefcase','cx_freeze','nuitka'} <= components.keys()
    assert any(e['field']=='nuitka_option' for e in components['nuitka']['groups']['build']['specific_evidence'])
    assert any(e['field']=='cx_freeze_packages' for e in components['cx_freeze']['groups']['build']['specific_evidence'])
    assert any(e['field']=='briefcase_formal_name' for e in components['briefcase']['groups']['architecture']['specific_evidence'])
    assert not components['briefcase']['all_groups_verified']
