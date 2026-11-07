"""Safety, ownership and regression coverage for local cancellation."""
import os
import subprocess
import sys
import time
from pathlib import Path
from process_tree import force_stop_owned_tree, popen_group_options

ROOT = Path(__file__).resolve().parents[1]
SOURCE = (ROOT / 'main.py').read_text('utf-8')


def test_only_a_live_owned_process_is_killed():
    assert not force_stop_owned_tree(None)
    already_exited = subprocess.Popen([sys.executable, '-c', 'pass'], **popen_group_options())
    already_exited.wait(timeout=5)
    assert not force_stop_owned_tree(already_exited)


def test_force_stop_owned_process_group():
    process = subprocess.Popen([sys.executable, '-c', 'import time;time.sleep(60)'],
                               **popen_group_options())
    try:
        assert force_stop_owned_tree(process)
        process.wait(timeout=8)
        assert process.poll() is not None
    finally:
        if process.poll() is None:
            process.kill()
            process.wait(timeout=5)


def test_cancel_button_is_in_log_footer_not_top():
    assert 'log_footer.addWidget(self.cancel_button)' in SOURCE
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
