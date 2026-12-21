from ui_contract_sources import WINDOW_MIXINS
from pathlib import Path
S = "\n".join(
    (Path(__file__).resolve().parents[1] / filename).read_text(encoding="utf-8-sig")
    for filename in ('main.py', *WINDOW_MIXINS, 'src/ui/main_navigation_workspace.py', 'src/ui/precheck_panel_actions.py')
)

def test_source_selection_has_both_icons():
    assert 'self.github_source_button.setIcon(QIcon(str(github_mark)))' in S
    assert 'self.local_source_button.setIcon(self.style().standardIcon(QStyle.SP_ComputerIcon))' in S

def test_recovery_has_explicit_back_action():
    assert "QPushButton('← Ana Sayfaya dön')" in S
    assert 'self.recovery_panel.layout().insertWidget(0, self.recovery_back_button)' in S
    method = S.split('    def _close_recovery(self):', 1)[1].split('    def ', 1)[0]
    assert 'self._open_dashboard()' in method

def test_github_connection_syncs_precheck():
    assert 'self._last_github_connection = dict(status)' in S
    assert "github_info = getattr(self, '_last_github_connection', None)" in S
    check = S.split('def _github_check(self):', 1)[1].split('def _launch(', 1)[0]
    assert 'self._set_github_connection_ui(status)' in check
    sync = S.split('def _set_github_connection_ui(', 1)[1].split('def _github_login(', 1)[0]
    assert 'self._refresh_prechecks()' in sync
