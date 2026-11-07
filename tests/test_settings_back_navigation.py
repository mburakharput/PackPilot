"""Settings navigation remains safe and explicit even without Qt on CI."""
import ast
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TREE = ast.parse((ROOT / 'main.py').read_text(encoding='utf-8'))


def _method(name):
    return next(node for cls in ast.walk(TREE) if isinstance(cls, ast.ClassDef)
                for node in cls.body if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name == name)


def test_settings_footer_contains_back_button():
    source = ast.get_source_segment((ROOT / 'main.py').read_text(encoding='utf-8'), _method('_build_settings_page'))
    assert "QPushButton('← İş akışına dön')" in source
    assert 'self.settings_back_button.clicked.connect(self._close_settings)' in source


def test_back_warns_before_discarding_changes():
    source = ast.get_source_segment((ROOT / 'main.py').read_text(encoding='utf-8'), _method('_close_settings'))
    assert 'self._settings_form_values()' in source
    assert 'QMessageBox.question(' in source
    assert 'QMessageBox.No' in source
    assert 'self._select_stage(return_stage)' in source


def test_settings_save_refreshes_snapshot():
    source = ast.get_source_segment((ROOT / 'main.py').read_text(encoding='utf-8'), _method('_save_settings'))
    assert 'self._save_config()' in source
    assert 'self._settings_snapshot = self._settings_form_values()' in source
