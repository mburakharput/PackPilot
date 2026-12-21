from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SOURCE = (ROOT / 'main.py').read_text(encoding='utf-8')


def _method(name):
    for filename in ('main.py', 'src/runner/worker_operation_start.py', 'src/ui/precheck_panel_actions.py',
                     'src/ui/main_workflow_actions.py', 'src/publishing/release_workflow_actions.py',
                     'src/runner/worker_event_handlers.py', 'src/ui/main_page_builders.py', 'packpilot_core/ui/automatic_mode_mixin.py', 'packpilot_core/ui/expert_source_mixin.py', 'packpilot_core/ui/settings_github_mixin.py', 'packpilot_core/ui/journal_progress_mixin.py'):
        source = (ROOT / filename).read_text(encoding='utf-8')
        marker = f'    def {name}('
        if marker in source:
            return source.split(marker, 1)[1].split('    def ', 1)[0]
    raise AssertionError(f'No owner for {name}')


def test_application_choice_begins_with_placeholder():
    category = _method('_changed_category')
    assert "'Eklenti seç...' if category == 'Chrome / Edge Eklentileri' else 'Uygulama seç...'" in category
    assert 'selector.setCurrentIndex(0)' in category
    assert 'selector.blockSignals(True)' in category
    assert "self.app_choice_label.setText('Eklenti'" in category


def test_automatic_cards_require_application_except_history():
    home = _method('_refresh_automatic_home')
    assert "_expert_profile_context()[2]" in home
    assert 'build_card.setEnabled(True)' in home
    assert "review_card.setEnabled(bool(app))" in home
    assert "'Önceki işlemler'" not in home  # History can be browsed without a selection.


def test_execution_paths_reject_unselected_application():
    for name in ('_automatic_import_package', '_suggest_version'):
        assert 'if not self._require_application():' in _method(name)
    assert 'return self._check_expert_source()' in _method('_check_registered_source')
    assert 'return self._check_expert_source()' in _method('_start')
    assert 'return self._open_generic_package(automatic=False)' in _method('_start')
    launch = (ROOT / 'src/runner/worker_operation_start.py').read_text(encoding='utf-8')
    classification = (ROOT / 'src/runner/worker_operation_classification.py').read_text(encoding='utf-8')
    assert "Path(command[1]) == root / 'src' / 'packaging' / 'generic_exe.py'" in classification
    assert 'if not (generic or tool_diagnostics or release_app) and not self._require_application():' in launch


def test_both_modes_keep_sidebar_and_navigation_visible():
    mode = _method('_set_usage_mode')
    assert 'self.nav_scroll.setVisible(not automatic)' in mode
    assert 'self._update_workflow_visibility()' in mode
    assert 'self._update_primary_navigation_layout()' in mode


def test_missing_selection_clears_old_precheck_status():
    prechecks = _method('_refresh_prechecks')
    assert "'Bu kontrol için bir uygulama veya eklenti seçin.'" in prechecks
