"""Settings navigation remains safe and explicit even without Qt on CI."""
from tests.helpers.paths import contract_anchor
from ui_contract_sources import read_window_sources
import ast
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
TREE = ast.parse(read_window_sources(contract_anchor(__file__)))


def _method(name):
    return next(node for cls in ast.walk(TREE) if isinstance(cls, ast.ClassDef)
                for node in cls.body if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name == name)


def test_settings_footer_contains_back_button():
    builder = (ROOT / 'src/ui/main_page_builders.py').read_text(encoding='utf-8')
    method = next(node for node in ast.walk(ast.parse(builder))
                  if isinstance(node, ast.FunctionDef) and node.name == '_build_settings_page')
    source = ast.get_source_segment(builder, method)
    assert "QPushButton('← Ana Sayfaya dön')" in source
    assert 'self.settings_back_button.clicked.connect(self._close_settings)' in source


def test_back_warns_before_discarding_changes():
    source = ast.get_source_segment(read_window_sources(contract_anchor(__file__)), _method('_close_settings'))
    assert 'self._settings_form_values()' in source
    assert 'QMessageBox.question(' in source
    assert 'QMessageBox.No' in source
    assert 'self._open_dashboard()' in source


def test_settings_save_refreshes_snapshot():
    source = ast.get_source_segment(read_window_sources(contract_anchor(__file__)), _method('_save_settings'))
    assert 'self._save_config()' in source
    assert 'self._settings_snapshot = self._settings_form_values()' in source


def test_reopening_active_settings_preserves_unsaved_fields():
    source = ast.get_source_segment(read_window_sources(contract_anchor(__file__)), _method('_open_settings'))
    assert 'if self.stage_stack.currentWidget() is self.settings_page:' in source
    assert "self._mark_primary_navigation('settings')" in source
