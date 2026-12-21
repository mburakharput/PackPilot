"""Regression guards for responsive GitHub status checks in frozen Windows GUI."""
from ui_contract_sources import WINDOW_MIXINS
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

import github_account

MAIN = "\n".join(
    (Path(__file__).resolve().parents[1] / filename).read_text(encoding="utf-8-sig")
    for filename in ('main.py', *WINDOW_MIXINS, 'src/ui/main_window_chrome.py', 'src/ui/source_tool_controls.py')
)


def test_connection_status_hides_windows_console(monkeypatch):
    monkeypatch.setattr(github_account.sys, 'platform', 'win32')
    execute = Mock(return_value=SimpleNamespace(returncode=0, stdout='demo-user\n'))
    status = github_account.connection_status(locate=lambda _: 'gh.exe', execute=execute)
    assert status['connected'] is True
    assert execute.call_args.kwargs['creationflags'] & 0x08000000


def test_connection_status_preserves_cross_platform_behavior(monkeypatch):
    monkeypatch.setattr(github_account.sys, 'platform', 'linux')
    execute = Mock(return_value=SimpleNamespace(returncode=0, stdout='demo-user\n'))
    github_account.connection_status(locate=lambda _: '/usr/bin/gh', execute=execute)
    assert execute.call_args.kwargs['creationflags'] == 0


def test_connection_status_handles_cli_errors_without_leaking_secrets(monkeypatch):
    monkeypatch.setattr(github_account.sys, 'platform', 'win32')
    def failure(*args, **kwargs):
        raise OSError('PRIVATE_TOKEN=secret')
    result = github_account.connection_status(locate=lambda _: 'gh.exe', execute=failure)
    assert result['connected'] is False
    assert 'secret' not in result['message']


def test_both_github_buttons_use_async_thread():
    assert 'self.github_status_button.clicked.connect(self._refresh_topbar)' in MAIN
    assert 'self._github_check()' in MAIN.split('    def _refresh_topbar(self):', 1)[1].split('    def _toggle_theme(self):', 1)[0]
    assert 'self.github_check_button.clicked.connect(self._github_check)' in MAIN
    worker = MAIN.split('class GitHubCheckWorker(QObject):', 1)[1].split('class ProjectSourceField(', 1)[0]
    assert 'self.finished.emit(connection_status())' in worker
    method = MAIN.split('    def _github_check(self):', 1)[1].split('    def _retry_with_project_input(self):', 1)[0]
    assert 'QThread(self)' in method
    assert 'self.github_check_worker.moveToThread(self.github_check_thread)' in method
    assert 'self.github_check_thread.started.connect(self.github_check_worker.run)' in method
    assert 'status = connection_status()' not in method
    assert 'self.github_status_button.setEnabled(False)' in method
    assert 'self.github_check_button.setEnabled(False)' in method
    assert "if getattr(self, 'github_check_thread', None) is not None:" in method
    assert 'self.github_check_thread = None' in method
    assert 'self.github_status_button.setEnabled(True)' in method
    assert 'self.github_check_button.setEnabled(True)' in method


def test_publisher_prefill_does_not_make_network_calls_on_gui_thread():
    method = MAIN.split('    def _refresh_publisher_profile(self):', 1)[1].split('    def _save_publisher_profile(self):', 1)[0]
    assert 'connection_status()' not in method
    assert "getattr(self, '_last_github_connection', None)" in method
