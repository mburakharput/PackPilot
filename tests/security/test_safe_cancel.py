"""Fail-closed cancellation policy and UI wiring regression tests."""
from pathlib import Path
import sys
from safe_cancel_policy import can_cancel

ROOT = Path(__file__).resolve().parents[2]
SOURCE = "\n".join(
    (ROOT / filename).read_text(encoding="utf-8-sig")
    for filename in ('main.py', 'src/ui/main_window_chrome.py', 'src/runner/worker_operation_start.py')
)


def test_readonly_checks_may_be_cancelled():
    for name in ('src/packaging/tool_check.py','src/runner/runner_status.py','src/runner/runner_preflight.py',
                 'src/runner/runner_workflow_check.py', 'src/runner/runner_workflow_policy.py'):
        assert can_cancel([sys.executable, str(ROOT / name)], ROOT)


def test_mutating_and_publishing_scripts_cannot_be_cancelled():
    for name in ('src/github/github_sync.py', 'src/signing/signing_cli.py', 'src/signing/candidate_signing_cli.py',
                 'src/packaging/tool_install.py', 'src/runner/runner_install.py', 'src/runner/runner_artifact_download.py',
                 'src/runner/runner_artifact_auto.py'):
        assert not can_cancel([sys.executable, str(ROOT / name)], ROOT)


def test_unknown_commands_and_shells_cannot_be_cancelled(tmp_path):
    bogus = tmp_path / 'src/packaging/tool_check.py'
    bogus.parent.mkdir(parents=True)
    bogus.write_text('')
    assert not can_cancel(['powershell.exe', str(ROOT / 'src/packaging/tool_check.py')], ROOT)
    assert not can_cancel([sys.executable, str(bogus)], ROOT)
    assert not can_cancel('python tool_check.py', ROOT)
    assert not can_cancel([], ROOT)
    misplaced = tmp_path / 'src/packaging/runner_status.py'
    misplaced.touch()
    assert not can_cancel([sys.executable, str(misplaced)], tmp_path)


def test_button_requires_policy_and_never_reenables_before_thread_cleanup():
    assert 'self._current_cancel_allowed = can_cancel(command, ROOT)' in SOURCE
    assert 'self.cancel_button.clicked.connect(self._cancel_safe_operation)' in SOURCE
    assert 'self.worker.request_cancel()' in SOURCE
    assert 'self.cancel_button.setEnabled(False)' in SOURCE
    assert 'self.thread.finished.connect(self._clear_thread)' in SOURCE
    assert 'result == 130' in SOURCE
