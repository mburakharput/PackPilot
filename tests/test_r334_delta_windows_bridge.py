from pathlib import Path
from unittest import mock
import hashlib
import json

import pytest

import delta_windows_bridge as bridge
from delta_transaction import prepare_transaction, _read


def digest(data):
    return hashlib.sha256(data).hexdigest()


@pytest.fixture
def transaction(tmp_path):
    root = tmp_path / 'installed'
    stage = tmp_path / 'stage'
    parent = tmp_path / 'work'
    for directory in (root, stage, parent):
        directory.mkdir()
    (root / 'PackPilot.exe').write_bytes(b'untouched executable')
    for folder, data in ((root, b'old'), (stage, b'new')):
        (folder / 'resources').mkdir()
        (folder / 'resources' / 'help.txt').write_bytes(data)
    doc = {'base_version': '1.3.24', 'version': '1.3.25', 'files': [{
        'path': 'resources/help.txt', 'size': 3,
        'old_sha256': digest(b'old'), 'new_sha256': digest(b'new')}]}
    return root, prepare_transaction(doc, root, stage, parent)


def test_approval_required_and_linux_blocked(transaction):
    root, tx = transaction
    with pytest.raises(ValueError, match='onayı'):
        bridge.apply_after_shutdown(tx, 99, root / 'PackPilot.exe')
    if bridge._windows():
        # Never attempt a real installation: a nonexistent parent PID must
        # be rejected before any protected file is modified.
        with pytest.raises(OSError, match='izlenemiyor'):
            bridge.apply_after_shutdown(tx, 0x7FFFFFFF, root / 'PackPilot.exe', approved=True)
    else:
        with pytest.raises(RuntimeError, match='Windows'):
            bridge.apply_after_shutdown(tx, 99, root / 'PackPilot.exe', approved=True)
    assert (root / 'resources' / 'help.txt').read_bytes() == b'old'


def test_restart_only_root_executable(transaction, tmp_path):
    root, tx = transaction
    assert bridge.validate_restart_executable(tx, root / 'PackPilot.exe') == root / 'PackPilot.exe'
    wrong = tmp_path / 'PackPilot.exe'
    wrong.write_bytes(b'x')
    with pytest.raises(ValueError, match='kurulumun'):
        bridge.validate_restart_executable(tx, wrong)
    with pytest.raises(ValueError, match='kurulumun'):
        bridge.validate_restart_executable(tx, root / 'resources' / 'help.txt')


def test_pinned_parent_wait_closes_handle_and_checks_outcome():
    kernel = mock.Mock()
    kernel.OpenProcess.return_value = 881
    kernel.WaitForSingleObject.return_value = bridge.WAIT_OBJECT_0
    with mock.patch.object(bridge, '_windows', return_value=True):
        assert bridge.wait_for_parent_exit(43211, kernel=kernel)
    kernel.OpenProcess.assert_called_once_with(bridge.SYNCHRONIZE, False, 43211)
    kernel.CloseHandle.assert_called_once_with(881)


@pytest.mark.parametrize('outcome, error', [
    (bridge.WAIT_TIMEOUT, TimeoutError), (0xFFFFFFFF, OSError)])
def test_wait_rejects_timeout_and_error(outcome, error):
    kernel = mock.Mock()
    kernel.OpenProcess.return_value = 332
    kernel.WaitForSingleObject.return_value = outcome
    with mock.patch.object(bridge, '_windows', return_value=True):
        with pytest.raises(error):
            bridge.wait_for_parent_exit(43212, kernel=kernel)
    kernel.CloseHandle.assert_called_once_with(332)


def test_wait_rejects_inaccessible_pid():
    kernel = mock.Mock()
    kernel.OpenProcess.return_value = 0
    with mock.patch.object(bridge, '_windows', return_value=True):
        with pytest.raises(OSError, match='izlenemiyor'):
            bridge.wait_for_parent_exit(43212, kernel=kernel)


def test_health_from_other_install_refused(transaction, tmp_path):
    root, tx = transaction
    with pytest.raises(ValueError, match='farklı'):
        bridge.confirm_startup_health(tx, installed_root=tmp_path,
                                      observed_version='1.3.25', ui_ready=True)
    assert tx.exists()


def test_health_not_approved_until_real_startup(transaction):
    root, tx = transaction
    with pytest.raises(ValueError, match='sağlık'):
        bridge.confirm_startup_health(tx, installed_root=root,
                                      observed_version='1.3.25', ui_ready=False)
    assert tx.exists()


def test_no_arbitrary_rollback(transaction):
    _, tx = transaction
    with pytest.raises(ValueError, match='Kurtarılacak'):
        bridge.recover_failed_startup(tx, 991)


def test_simulated_offline_apply_and_cleanup(transaction):
    root, tx = transaction
    with mock.patch.object(bridge, '_windows', return_value=True), \
         mock.patch.object(bridge, 'wait_for_parent_exit') as wait, \
         mock.patch.object(bridge, '_exclusive_transaction_lock') as lock, \
         mock.patch.object(bridge, 'apply_transaction') as apply, \
         mock.patch.object(bridge, 'rollback_transaction') as rollback:
        lock.return_value.__enter__ = mock.Mock()
        lock.return_value.__exit__ = mock.Mock(return_value=False)
        child = mock.Mock(pid=551)
        result = bridge.apply_after_shutdown(tx, 78, root / 'PackPilot.exe',
                                             approved=True, restart=lambda *a, **k: child)
    assert result['state'] == 'pending_health'
    wait.assert_called_once()
    apply.assert_called_once()
    rollback.assert_not_called()


def test_restart_failure_rolls_back(transaction):
    root, tx = transaction
    with mock.patch.object(bridge, '_windows', return_value=True), \
         mock.patch.object(bridge, 'wait_for_parent_exit'), \
         mock.patch.object(bridge, '_exclusive_transaction_lock') as lock, \
         mock.patch.object(bridge, 'apply_transaction'), \
         mock.patch.object(bridge, 'rollback_transaction') as rollback:
        lock.return_value.__enter__ = mock.Mock()
        lock.return_value.__exit__ = mock.Mock(return_value=False)
        def fail(*args, **kwargs):
            raise OSError('launch failed')
        with pytest.raises(OSError, match='launch failed'):
            bridge.apply_after_shutdown(tx, 78, root / 'PackPilot.exe',
                                        approved=True, restart=fail)
    rollback.assert_called_once_with(tx, stopped=True)
