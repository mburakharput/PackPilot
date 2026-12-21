from ui_contract_sources import WINDOW_MIXINS
from pathlib import Path

S = "\n".join(
    (Path(__file__).resolve().parents[1] / filename).read_text(encoding="utf-8-sig")
    for filename in ('main.py', *WINDOW_MIXINS, 'src/ui/main_page_builders.py', 'src/ui/source_tool_controls.py')
)


def test_settings_github_page_owns_single_compact_connection_row():
    assert 'github_account_row.addWidget(self.github_login_button)' in S
    assert 'github_account_row.addWidget(self.github_check_button)' in S
    assert 'github_layout.addLayout(self.github_account_row)' in S
    assert 'source_form.addLayout(github_account_row)' not in S
    assert 'github_account_state' not in S
    assert 'githubAccountState' not in S


def test_header_preparation_source_share_snapshot():
    method = S.split('def _set_github_connection_ui(', 1)[1].split('def _github_login(', 1)[0]
    assert 'self._last_github_connection = dict(status) if checked else None' in method
    assert 'self.github_status.setText' in method
    assert 'self._refresh_prechecks()' in method
    assert "self.github_check_button.setText('Yenile')" in method
    assert "self.github_login_button.setText(f'Bağlı: {account}')" in method
    assert "self.github_login_button.setEnabled(False)" in method


def test_login_failure_resets_all_connection_indicators():
    block = S.split('def _github_login_finished(', 1)[1].split('def _github_login_cleanup(', 1)[0]
    assert "self._set_github_connection_ui({'connected': False, 'account': None})" in block
