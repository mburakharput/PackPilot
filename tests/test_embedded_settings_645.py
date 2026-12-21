from pathlib import Path
import ast
SOURCE = "\n".join(
    (Path(__file__).resolve().parents[1] / filename).read_text(encoding="utf-8-sig")
    for filename in ('main.py', 'packpilot_core/ui/settings_github_mixin.py', 'src/ui/expert_stage_controls.py', 'src/ui/main_page_builders.py', 'src/ui/main_window_chrome.py', 'src/ui/main_workflow_actions.py')
)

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
    assert "QPushButton('Tüm depolarımda kullan')" in SOURCE
    assert "self._save_owner_publisher_profile()" in SOURCE

def test_recovery_navigation_kept_after_settings_page():
    assert "def _open_recovery(self, *, mark_navigation=True):" in SOURCE
    assert "target = self.stage_stack.indexOf(self.recovery_panel)" in SOURCE
    assert "self._select_stage(target)" in SOURCE
    assert "def _close_recovery(self):" in SOURCE
    assert "visible_indexes.update(range(7, len(self.stage_panels)))" in SOURCE


def test_safe_shutdown_confirmation_is_not_mistaken_for_settings_dialog():
    """Do not accidentally disable safety confirmations to satisfy UI tests."""
    tree = ast.parse(SOURCE)
    methods = [node for node in ast.walk(tree)
               if isinstance(node, ast.FunctionDef) and node.name == 'closeEvent']
    assert len(methods) == 1
    close_source = ast.get_source_segment(SOURCE, methods[0])
    assert 'dialog.open()' in close_source
    assert 'dialog.finished.connect(finish_close_confirmation)' in close_source
    assert 'dialog.clickedButton() != stop' in close_source


def test_shutdown_waits_for_all_ui_workers_and_stops_owned_timers():
    tree = ast.parse(SOURCE)
    close_method = next(node for node in ast.walk(tree)
                        if isinstance(node, ast.FunctionDef) and node.name == 'closeEvent')
    close_source = ast.get_source_segment(SOURCE, close_method)
    assert 'active_close_blockers(' in close_source
    inventory = Path(__file__).resolve().parents[1].joinpath('src/ui/qt_close_state.py').read_text(encoding='utf-8')
    for worker in ('login_thread', 'github_check_thread', '_windows_test_dialog'):
        assert worker in inventory
    for timer in ('_overall_progress_timer', '_operation_watchdog', 'ready_timer', 'startup_check_timer'):
        assert timer in close_source
    assert 'login_worker.cancel_event.set()' in close_source
