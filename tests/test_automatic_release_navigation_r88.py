"""Automatic-source build fallback must not select Release Center."""
import ast
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SOURCE = (ROOT / "main.py").read_text(encoding="utf-8")
TREE = ast.parse(SOURCE)
WINDOW = next(n for n in TREE.body if isinstance(n, ast.ClassDef) and n.name == "MainWindow")

def method_text(name):
    node = next(n for n in WINDOW.body if isinstance(n, ast.FunctionDef) and n.name == name)
    return ast.get_source_segment(SOURCE, node)

def test_automatic_source_fallback_keeps_automatic_navigation():
    text = method_text("_prepare_full_draft")
    assert "self._open_generic_package(automatic=True, initial_format='setup'," in text
    assert "release_source=False, release_version=version" in text
    assert "release_source=bool(source_args)" not in text

def test_automatic_navigation_takes_precedence_even_if_source_flag_is_present():
    text = method_text("_open_generic_package")
    assert "'automatic' if automatic else 'release-center' if release_source else 'package'" in text

def test_release_center_explicit_source_route_remains():
    release_source = (ROOT / "release_center_panel.py").read_text(encoding="utf-8")
    assert 'self.host._start_automatic_stages(release=True,' in release_source


def test_source_only_transition_skips_modal_and_resets_automatic_return_context():
    text = method_text("_prepare_full_draft")
    branch = text.split("if kind_for(app) == 'source-zip':", 1)[1].split("return\n", 1)[0]
    assert "QMessageBox.information" not in branch
    assert "self._return_to_automatic_home()" in branch
    assert branch.index("self._return_to_automatic_home()") < branch.index("self._open_generic_package(")
    assert "initial_format='setup'" in branch
    assert "automatic=True" in branch


def test_explicit_release_source_route_is_not_removed():
    text = method_text("_open_generic_package")
    assert "'release-center' if release_source" in text


def test_source_only_route_opens_setup_directly_without_dialog(monkeypatch):
    """Exercise the actual source-only branch with a small isolated host."""
    import sys
    import types
    node = next(n for n in WINDOW.body if isinstance(n, ast.FunctionDef) and n.name == '_prepare_full_draft')
    branch = next(n for n in ast.walk(node) if isinstance(n, ast.If)
                  and isinstance(n.test, ast.Compare)
                  and any(isinstance(x, ast.Constant) and x.value == 'source-zip'
                          for x in n.test.comparators))
    def fake_kind(_app):
        return 'source-zip'
    events = []
    class FakeHost:
        _project_package_source_pending = None
        def _return_to_automatic_home(self):
            events.append('home')
        def _open_generic_package(self, **kw):
            events.append(('form', kw, self._project_package_source_pending))
    mod = ast.Module(body=[ast.FunctionDef(name='route', args=ast.arguments(posonlyargs=[],args=[ast.arg(arg='self')],vararg=None,kwonlyargs=[],kw_defaults=[],kwarg=None,defaults=[]), body=branch.body, decorator_list=[])], type_ignores=[])
    ast.fix_missing_locations(mod)
    namespace = {'source_args': ['--source', 'C:/sample.zip'], 'version': '1.3.24'}
    exec(compile(mod, '<setup-route>', 'exec'), namespace)
    namespace['route'](FakeHost())
    assert events == ['home', ('form', {'automatic': True, 'initial_format': 'setup',
                                      'release_source': False, 'release_version': '1.3.24'}, 'C:/sample.zip')]
