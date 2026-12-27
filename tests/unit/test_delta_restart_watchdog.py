"""r340 — fail-closed, offline restart monitoring; no real Windows installs."""
import hashlib
from unittest import mock
import pytest

import delta_windows_bridge as bridge
from delta_transaction import prepare_transaction, apply_transaction, _read


def _sha(data):
    return hashlib.sha256(data).hexdigest()


@pytest.fixture
def pending(tmp_path):
    root, stage, work = [tmp_path / x for x in ('installed', 'stage', 'work')]
    for directory in (root, stage, work):
        directory.mkdir()
    for directory, data in ((root, b'old'), (stage, b'new')):
        (directory / 'resources').mkdir()
        (directory / 'resources' / 'readme.txt').write_bytes(data)
    manifest = {'base_version': '1.3.24', 'version': '1.3.25', 'files': [
        {'path': 'resources/readme.txt', 'old_sha256': _sha(b'old'),
         'new_sha256': _sha(b'new'), 'size': 3}]}
    tx = prepare_transaction(manifest, root, stage, work)
    apply_transaction(tx, approved=True, stopped=True)
    return root, tx


def _windows_context():
    return mock.patch.object(bridge, '_windows', return_value=True)


def _lock_context():
    return mock.patch.object(bridge, '_exclusive_transaction_lock', side_effect=lambda tx: mock.MagicMock(
        __enter__=lambda self: None, __exit__=lambda self, *a: False))


def test_child_exit_without_health_rolls_back(pending):
    root, tx = pending
    with _windows_context(), _lock_context(), mock.patch.object(bridge, 'wait_for_parent_exit') as wait:
        result = bridge.monitor_restarted_application(tx, 999)
    assert result == {'state': 'rolled_back', 'rolled_back': True}
    assert (root / 'resources/readme.txt').read_bytes() == b'old'
    assert _read(tx)[1]['state'] == 'rolled_back'
    wait.assert_called_once()


def test_healthy_app_removes_transaction(pending):
    root, tx = pending
    def healthy(*args, **kwargs):
        bridge.confirm_startup_health(tx, installed_root=root, observed_version='1.3.25', ui_ready=True)
    with _windows_context(), _lock_context(), mock.patch.object(bridge, 'wait_for_parent_exit', side_effect=healthy):
        result = bridge.monitor_restarted_application(tx, 999)
    assert result['state'] == 'health_confirmed'
    assert not tx.exists()
    assert (root / 'resources/readme.txt').read_bytes() == b'new'


def test_timeout_never_rolls_back_live_process(pending):
    root, tx = pending
    with _windows_context(), mock.patch.object(bridge, 'wait_for_parent_exit', side_effect=TimeoutError('running')):
        with pytest.raises(TimeoutError):
            bridge.monitor_restarted_application(tx, 999)
    assert _read(tx)[1]['state'] == 'pending_health'
    assert (root / 'resources/readme.txt').read_bytes() == b'new'


def test_does_not_monitor_prepared_transaction(tmp_path):
    with _windows_context():
        with pytest.raises((OSError, ValueError)):
            bridge.monitor_restarted_application(tmp_path, 999)


def test_unsupported_platform_never_monitors(pending):
    _, tx = pending
    if bridge._windows():
        # Real Windows must refuse an unobservable nonexistent process.
        with pytest.raises(OSError, match='izlenemiyor'):
            bridge.monitor_restarted_application(tx, 0x7FFFFFFF)
    else:
        with pytest.raises(RuntimeError, match='Windows'):
            bridge.monitor_restarted_application(tx, 999)


def test_modified_journal_blocks_rollback(pending):
    root, tx = pending
    def modify(*args, **kwargs):
        from delta_transaction import _state
        _, data = _read(tx)
        data['version'] = '9.9.9'
        _state(tx, data, 'pending_health')
    with _windows_context(), _lock_context(), mock.patch.object(bridge, 'wait_for_parent_exit', side_effect=modify):
        with pytest.raises(ValueError, match='değişti'):
            bridge.monitor_restarted_application(tx, 999)
    assert (root / 'resources/readme.txt').read_bytes() == b'new'
