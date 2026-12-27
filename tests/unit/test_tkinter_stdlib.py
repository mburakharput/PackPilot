"""r207: bounded, AST-only Tkinter stdlib detection."""
from source_intelligence_catalog import catalogue


def analyze(docs, reader=None):
    return catalogue(docs, reader or docs.__getitem__)


def _tk(report):
    return next(x for x in report['python_subtechnology_coverage']['subtechnologies']
                if x['id'] == 'tkinter')


def test_tkinter_stdlib_without_requirements_dependency():
    docs = {'pyproject.toml': {'project': {'name': 'Sample'}},
            'main.py': 'import tkinter as tk\nroot = tk.Tk()\nroot.title("Türkçe Başlık")'}
    result = analyze(docs)
    assert _tk(result)['detection_level'] == 'candidate'
    assert any(x['value'] == 'Türkçe Başlık' and x['rule'] == 'tkinter.ast.title'
               for x in result['groups']['architecture'])
    assert _tk(result)['groups']['architecture']['assessment'] == 'component_evidence'


def test_import_from_tkinter_submodule():
    result = analyze({'requirements.txt':'requests',
                      'app.py':'from tkinter import Tk\nwindow = Tk()\nwindow.title("Merhaba")'})
    assert _tk(result)['detection_level'] == 'candidate'
    assert any(x['value'] == 'Merhaba' for x in result['groups']['architecture'])


def test_irrelevant_python_source_does_not_get_probed():
    docs={'Cargo.toml': {'package': {'name': 'demo'}}, 'main.py':'import tkinter'}
    reads=[]
    analyze(docs, lambda p: reads.append(p) or docs[p])
    assert 'main.py' not in reads


def test_unrelated_module_does_not_activate_tkinter():
    result=analyze({'requirements.txt':'requests', 'main.py':'import turtle\nprint("hello")'})
    assert not result['python_subtechnology_coverage']['subtechnologies']


def test_tkinter_syntax_errors_and_oversize_are_ignored():
    result=analyze({'requirements.txt':'requests', 'main.py':'import tkinter\nif True ???'})
    assert not result['python_subtechnology_coverage']['subtechnologies']
    result=analyze({'requirements.txt':'requests', 'main.py':'import tkinter\n' + ' ' * (130 * 1024)})
    assert not result['python_subtechnology_coverage']['subtechnologies']


def test_source_is_never_executed():
    result=analyze({'requirements.txt':'requests', 'main.py':
                    'import tkinter\nraise AssertionError("would run")\nroot.title("Static")'})
    assert _tk(result)['detection_level'] == 'candidate'
    assert any(x['value'] == 'Static' for x in result['groups']['architecture'])


def test_customtkinter_and_tkinter_remain_separate():
    result=analyze({'requirements.txt':'customtkinter',
                    'main.py':'import customtkinter\nimport tkinter\nroot.title("Ambiguous")'})
    assert {x['id'] for x in result['python_subtechnology_coverage']['subtechnologies']} == {'tkinter', 'customtkinter'}
    assert all(x['rule'] == 'tk.ast.title' for x in result['groups']['architecture'] if x['field'] == 'tk_window_title')
    for slug in ('tkinter', 'customtkinter'):
        part = next(x for x in result['python_subtechnology_coverage']['subtechnologies'] if x['id'] == slug)
        assert not any(x['field'] == 'tk_window_title' for x in part['groups']['architecture']['specific_evidence'])
