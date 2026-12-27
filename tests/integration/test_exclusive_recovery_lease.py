"""Offline recovery cannot race another recovery process; no installed writes."""
import os
from pathlib import Path
import subprocess
import sys

import pytest

from tests.integration.test_persistent_offline_recovery import setup
from self_binary_patch_recovery import _exclusive_recovery_lease, finish_offline_patch_transaction


def test_second_lease_rejected_while_first_is_held(tmp_path):
    _, _, pub, work, result = setup(tmp_path, interruption=1)
    with _exclusive_recovery_lease(result['session'], work):
        with pytest.raises(ValueError, match='başka bir kurtarma'):
            finish_offline_patch_transaction(session=result['session'], workspace=work,
                pinned_public_key=pub)
    assert finish_offline_patch_transaction(session=result['session'], workspace=work,
        pinned_public_key=pub)['status'] == 'simulated-rollback'


def test_cross_process_lock_rejects_concurrent_recovery(tmp_path):
    _, _, pub, work, result = setup(tmp_path, interruption=1)
    root = Path(__file__).resolve().parents[2]
    script = ("import sys\nfrom self_binary_patch_recovery import _exclusive_recovery_lease\n"
              "with _exclusive_recovery_lease(sys.argv[1], sys.argv[2]):\n"
              " print('LOCKED', flush=True)\n"
              " sys.stdin.readline()\n")
    proc = subprocess.Popen([sys.executable, '-c', script, result['session'], str(work)],
                            cwd=root, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                            stderr=subprocess.PIPE, text=True)
    try:
        assert proc.stdout.readline().strip() == 'LOCKED'
        with pytest.raises(ValueError, match='başka bir kurtarma'):
            finish_offline_patch_transaction(session=result['session'], workspace=work,
                pinned_public_key=pub)
    finally:
        proc.stdin.write('\n'); proc.stdin.flush()
        proc.communicate(timeout=15)
    assert proc.returncode == 0
    assert finish_offline_patch_transaction(session=result['session'], workspace=work,
        pinned_public_key=pub)['status'] == 'simulated-rollback'


def test_killed_lock_holder_does_not_strand_recovery(tmp_path):
    _, _, pub, work, result = setup(tmp_path, interruption=1)
    root = Path(__file__).resolve().parents[2]
    script = ("import sys, time\nfrom self_binary_patch_recovery import _exclusive_recovery_lease\n"
              "with _exclusive_recovery_lease(sys.argv[1], sys.argv[2]):\n"
              " print('LOCKED', flush=True)\n"
              " time.sleep(120)\n")
    proc = subprocess.Popen([sys.executable, '-c', script, result['session'], str(work)],
                            cwd=root, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    try:
        assert proc.stdout.readline().strip() == 'LOCKED'
        proc.kill()
        proc.communicate(timeout=15)
    finally:
        if proc.poll() is None:
            proc.kill(); proc.communicate(timeout=15)
    assert finish_offline_patch_transaction(session=result['session'], workspace=work,
        pinned_public_key=pub)['status'] == 'simulated-rollback'


def test_symlinked_recovery_lock_rejected(tmp_path):
    _, _, pub, work, result = setup(tmp_path, interruption=1)
    lock = Path(result['session']) / 'recovery.lock'
    try:
        lock.symlink_to(Path(result['session']) / 'candidate.json')
    except (OSError, NotImplementedError):
        pytest.skip('Symlink creation denied')
    with pytest.raises(ValueError, match='bağlantı'):
        finish_offline_patch_transaction(session=result['session'], workspace=work,
            pinned_public_key=pub)
