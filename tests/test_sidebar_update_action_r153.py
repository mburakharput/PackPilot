"""The footer exposes signed check, download and explicit install without Settings routing."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_footer_has_visible_status_and_conditional_action():
    source = (ROOT / 'src/ui/main_navigation_workspace.py').read_text(encoding='utf-8')
    assert "self.sidebar_update_status.setWordWrap(True)" in source
    assert "self.sidebar_update_action.clicked.connect(self._sidebar_update_next_step)" in source
    assert "self.sidebar_update_button.clicked.connect(self._check_updates_from_sidebar)" in source
    assert "self.sidebar_update_status.hide()" not in source
    assert "self.sidebar_update_action.hide()" in source


def test_footer_check_never_navigates_or_installs():
    source = (ROOT / 'main.py').read_text(encoding='utf-8')
    method = source.split('    def _check_updates_from_sidebar(self):', 1)[1].split('    def _sidebar_update_next_step(self):', 1)[0]
    assert 'panel.check()' in method
    assert "_navigation_activate_route('settings-update')" not in method
    assert 'panel.install()' not in method and 'panel.download()' not in method


def test_footer_explicit_next_step_uses_existing_safe_updater():
    source = (ROOT / 'main.py').read_text(encoding='utf-8')
    method = source.split('    def _sidebar_update_next_step(self):', 1)[1].split('    def _refresh_topbar(self):', 1)[0]
    assert 'panel.download()' in method
    assert 'panel.install()' in method
    assert "getattr(sys, 'frozen', False)" in method
    update = (ROOT / 'src/ui/app_update_panel.py').read_text(encoding='utf-8')
    assert 'launch_managed_setup(' in update
    assert 'approved=True' in update
    assert 'QMessageBox.question(' in update
    secure = (ROOT / 'src/publishing/secure_update.py').read_text(encoding='utf-8')
    assert 'verify_staged(' in secure and 'verify_manifest(' in secure
