"""Safety, ownership and regression coverage for local cancellation."""
from ui_contract_sources import WINDOW_MIXINS
import os
import subprocess
import sys
import time
import pytest
from pathlib import Path
from process_tree import force_stop_owned_tree, popen_group_options

ROOT = Path(__file__).resolve().parents[1]
SOURCE = "\n".join(
    (ROOT / filename).read_text(encoding="utf-8-sig")
    for filename in ('main.py', *WINDOW_MIXINS, 'src/ui/operation_journal_setup.py', 'src/runner/worker_operation_start.py')
)


def test_only_a_live_owned_process_is_killed():
    assert not force_stop_owned_tree(None)
    already_exited = subprocess.Popen([sys.executable, '-c', 'pass'], **popen_group_options())
    already_exited.wait(timeout=5)
    assert not force_stop_owned_tree(already_exited)


def test_force_stop_owned_process_group():
    process = subprocess.Popen([sys.executable, '-c', 'import time;time.sleep(60)'],
                               **popen_group_options())
    try:
        try:
            stopped = force_stop_owned_tree(process)
        except OSError as exc:
            denied = ('kullanıcı adı veya parola hatalı', 'user name or password is incorrect',
                      'access is denied', 'erişim engellendi')
            if os.name == 'nt' and any(text in str(exc).casefold() for text in denied):
                pytest.skip('Windows bu testin süreç ağacı sonlandırma yetkisini reddetti; başarı sayılmaz')
            raise
        assert stopped
        process.wait(timeout=8)
        assert process.poll() is not None
    finally:
        if process.poll() is None:
            process.kill()
            process.wait(timeout=5)


def test_cancel_button_is_in_log_footer_not_top():
    assert 'journal_toggle_row.addWidget(self.cancel_button)' in SOURCE
    assert 'layout.addWidget(self.cancel_button)' not in SOURCE
    assert "self.cancel_button.setText('Zorla sonlandır…')" in SOURCE
    assert 'def _confirm_force_stop(self):' in SOURCE
    assert 'def _check_operation_activity(self):' in SOURCE
    assert 'self._operation_watchdog.setInterval(15000)' in SOURCE
    assert 'self._close_after_stop = True' in SOURCE
    assert 'QTimer.singleShot(0, self.close)' in SOURCE


def test_no_automatic_forced_stop_on_silent_output():
    section = SOURCE.split('    def _check_operation_activity(self):', 1)[1].split('    def ', 1)[0]
    assert 'silent_for >= 120' in section
    assert 'force_stop' not in section
    assert 'terminate' not in section
