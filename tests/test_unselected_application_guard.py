from pathlib import Path

SOURCE = (Path(__file__).resolve().parents[1] / 'main.py').read_text(encoding='utf-8')


def _method(name):
    return SOURCE.split(f'    def {name}(', 1)[1].split('    def ', 1)[0]


def test_application_choice_begins_with_placeholder():
    category = _method('_changed_category')
    assert "'Eklenti seç...' if category == 'Chrome / Edge Eklentileri' else 'Uygulama seç...'" in category
    assert 'self.app_choice.setCurrentIndex(0)' in category
    assert "self.app_choice_label.setText('Eklenti'" in category


def test_automatic_cards_require_application_except_history():
    home = _method('_refresh_automatic_home')
    assert "allowed = (bool(app) and (self.source_mode == 'github' or app in VERIFIED_BUILD)) or local_ready" in home
    assert 'build_card.setEnabled(True)' in home
    assert "review_card.setEnabled(bool(app))" in home
    assert "'Önceki işlemler'" not in home  # History can be browsed without a selection.


def test_execution_paths_reject_unselected_application():
    for name in ('_automatic_import_package', '_suggest_version', '_start', '_check_registered_source'):
        assert 'if not self._require_application():' in _method(name)
    launch = _method('_launch')
    assert "Path(command[1]) == ROOT / 'generic_exe.py'" in launch
    assert 'if not (generic or tool_diagnostics or release_app) and not self._require_application():' in launch


def test_both_modes_keep_sidebar_and_navigation_visible():
    mode = _method('_set_usage_mode')
    assert 'self.nav_scroll.setVisible(not automatic)' in mode
    assert 'self._update_workflow_visibility()' in mode
    assert 'self._update_primary_navigation_layout()' in mode


def test_missing_selection_clears_old_precheck_status():
    prechecks = _method('_refresh_prechecks')
    assert "'Bu kontrol için bir uygulama veya eklenti seçin.'" in prechecks
