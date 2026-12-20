"""Stage 1 regressions: stable file reads after atomic replace and Settings worker close gating."""
import pytest

from packpilot_core.storage import atomic_write_bytes, open_stable_regular
from qt_close_state import active_close_blockers


def test_stable_read_after_atomic_replace_and_mutation_is_rejected(tmp_path):
    target = tmp_path / 'state.json'
    atomic_write_bytes(target, b'{"a": 1}')
    atomic_write_bytes(target, b'{"a": 2}')
    with open_stable_regular(target) as stream:
        assert stream.read() == b'{"a": 2}'
    with pytest.raises(ValueError):
        with open_stable_regular(target) as stream:
            stream.read()
            with open(target, 'ab') as writer:
                writer.write(b' ')


def test_running_settings_repository_worker_blocks_window_close():
    class Running:
        def isRunning(self):
            return True

    class Window:
        _settings_release_worker = Running()

    assert 'window._settings_release_worker' in active_close_blockers(Window())
