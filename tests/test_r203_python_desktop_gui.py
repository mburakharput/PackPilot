"""Read-only, technology-selective desktop GUI evidence tests."""
from source_intelligence_catalog import catalogue


def scan(files):
    return catalogue(files, files.__getitem__)


def values(result, group, field):
    return [r['value'] for r in result['groups'][group] if r['field'] == field]


def component(result, slug):
    return next(x for x in result['python_subtechnology_coverage']['subtechnologies'] if x['id'] == slug)


def test_tkinter_literal_window_metadata_without_executing():
    files = {'requirements.txt': 'customtkinter>=5',
             'main.py': 'import customtkinter\ncustomtkinter.CTk()\nroot.title("Öğretmen Masası")\nroot.iconbitmap("assets/app.ico")\n',
             'assets/app.ico': 'binary'}
    report = scan(files)
    assert values(report, 'architecture', 'tk_window_title') == ['Öğretmen Masası']
    assert values(report, 'visuals', 'tk_icon_reference') == ['assets/app.ico']
    assert values(report, 'architecture', 'tk_widget_candidate') == ['CTk']
    assert any(x['field'] == 'tk_window_title' for x in component(report, 'customtkinter')['groups']['architecture']['specific_evidence'])


def test_kivy_kv_static_rules():
    report = scan({'requirements.txt': 'kivy==2.3', 'ui/main.kv':
                   '#:import metrics kivy.metrics\n<MainView@BoxLayout>:\n    text: "Hello"\n'})
    assert values(report, 'architecture', 'kivy_widget_rule') == ['MainView']
    assert values(report, 'dependencies', 'kivy_kv_import') == ['kivy.metrics']
    assert component(report, 'kivy')['groups']['architecture']['status'] == 'observed'


def test_flet_pyproject_and_gui_entry():
    doc = {'project': {'dependencies': ['flet']}, 'tool': {'flet': {
        'product': 'Mavi Ekran', 'company': 'Örnek Şirket', 'icon': 'assets/app.ico'}}}
    report = scan({'pyproject.toml': doc, 'main.py':'import flet as ft\nft.app(target=main)\n',
                   'assets/app.ico':'binary'})
    assert values(report, 'architecture', 'flet_product') == ['Mavi Ekran']
    assert values(report, 'visuals', 'flet_icon') == ['assets/app.ico']
    assert 'app' in values(report, 'architecture', 'flet_app_entry')
    assert component(report, 'flet')['groups']['visuals']['status'] == 'observed'


def test_wxpython_static_declarations():
    result = scan({'requirements.txt':'wxPython>=4', 'main.py':
                   'import wx\nwx.App()\nwx.Frame(None, title="Home")\nframe.SetTitle("Pencere")'})
    assert values(result, 'architecture', 'wx_widget_candidate') == ['App', 'Frame']
    assert values(result, 'architecture', 'wx_window_title') == ['Pencere']
    assert component(result, 'wxpython')['groups']['architecture']['status'] == 'observed'


def test_irrelevant_technologies_do_not_read_python_source():
    docs = {'Cargo.toml': {'package': {'name': 'sample'}},
            'main.py': 'import tkinter\nraise RuntimeError("never read")',
            'layout.kv': '<Danger@BoxLayout>:'}
    reads = []
    catalogue(docs, lambda path: reads.append(path) or docs[path])
    assert 'main.py' not in reads and 'layout.kv' not in reads


def test_python_project_without_gui_dependency_skips_source():
    docs = {'requirements.txt':'fastapi>=0.100', 'main.py': 'import tkinter'}
    reads=[]
    report=catalogue(docs, lambda path: reads.append(path) or docs[path])
    # An independent packaging reader may still inspect main.py for Nuitka directives.
    assert not values(report, 'architecture', 'tk_window_title')
    assert not values(report, 'architecture', 'tk_widget_candidate')


def test_no_dynamic_expression_or_unsafe_path_is_claimed():
    report=scan({'requirements.txt':'customtkinter', 'main.py':
                 'import customtkinter\nroot.title(get_title())\nroot.iconbitmap("../secret.ico")\n'
                 'root.title("Safe")\n'})
    assert values(report, 'architecture', 'tk_window_title')==['Safe']
    assert not values(report, 'visuals', 'tk_icon_reference')


def test_bounded_or_invalid_kivy_content_ignored():
    report=scan({'requirements.txt':'kivy', 'main.kv': 'A' * (129*1024)})
    assert not values(report, 'architecture', 'kivy_kv_file')


def test_multiple_frameworks_do_not_share_evidence():
    report=scan({'requirements.txt': 'kivy\nflet',
                 'ui/view.kv':'<Root@Widget>:',
                 'pyproject.toml':{'tool':{'flet':{'product':'Flet App'}}}})
    assert component(report, 'kivy')['groups']['architecture']['status']=='observed'
    kivy_facts=component(report, 'kivy')['groups']['architecture']['specific_evidence']
    assert not any(x['field']=='flet_product' for x in kivy_facts)
    flet_facts=component(report, 'flet')['groups']['architecture']['specific_evidence']
    assert any(x['field']=='flet_product' for x in flet_facts)
