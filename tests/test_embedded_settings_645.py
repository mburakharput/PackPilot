from pathlib import Path
import ast
SOURCE = (Path(__file__).resolve().parents[1] / 'main.py').read_text(encoding='utf-8')

def test_settings_embedded_in_stage_stack():
    assert "self.stage_stack.addWidget(page)" in SOURCE
    assert "self._build_settings_page(setup_row)" in SOURCE
    assert "self.settings_button.clicked.connect(self._open_settings)" in SOURCE
    # Modal confirmation dialogs remain valid for safe process cancellation and
    # application shutdown. Only the Settings view must be embedded/non-modal.
    tree = ast.parse(SOURCE)
    settings_methods = {
        node.name: ast.get_source_segment(SOURCE, node)
        for node in ast.walk(tree)
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
        and node.name in {'_build_settings_page', '_open_settings'}
    }
    assert set(settings_methods) == {'_build_settings_page', '_open_settings'}
    for method_source in settings_methods.values():
        assert 'dialog.exec()' not in method_source
        assert 'QDialog(' not in method_source
    assert 'self._select_stage(self.stage_stack.indexOf(self.settings_page))' in settings_methods['_open_settings']

def test_tools_moved_to_settings():
    assert "tools_layout.addWidget(self.tools_button)" in SOURCE
    assert "tools_layout.addLayout(setup_row)" in SOURCE
    assert "[], expanded=True" in SOURCE

def test_settings_turkish_and_publishers_preserved():
    assert "QPushButton('Ayarları kaydet')" in SOURCE
    assert "QPushButton('Bu depo için kaydet')" in SOURCE
    assert "QPushButton('Hesabımın tüm depolarında kullan')" in SOURCE
    assert "self._save_owner_publisher_profile()" in SOURCE

def test_recovery_navigation_kept_after_settings_page():
    assert "def _open_recovery(self):" in SOURCE
    assert "self._select_stage(7)" in SOURCE
    assert "def _close_recovery(self):" in SOURCE
    assert "visible_indexes.update(range(7, len(self.stage_panels)))" in SOURCE


def test_safe_shutdown_confirmation_is_not_mistaken_for_settings_dialog():
    """Do not accidentally disable safety confirmations to satisfy UI tests."""
    tree = ast.parse(SOURCE)
    methods = [node for node in ast.walk(tree)
               if isinstance(node, ast.FunctionDef) and node.name == 'closeEvent']
    assert len(methods) == 1
    close_source = ast.get_source_segment(SOURCE, methods[0])
    assert 'dialog.exec()' in close_source
