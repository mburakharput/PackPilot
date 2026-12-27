"""Real subprocess death (not a return-based interruption), offline only."""
import json
import os
from pathlib import Path
import subprocess
import sys

import pytest

from tests.packaging.test_binary_patch_candidate import make
from self_binary_patch_recovery import finish_offline_patch_transaction

ROOT = Path(__file__).resolve().parents[2]
CLI = ROOT / 'tools' / 'offline_patch_transaction.py'


def _begin_command(paths, public, old, work, at):
    return [sys.executable, str(CLI), 'begin',
            '--archive', str(paths[0]), '--manifest', str(paths[1]),
            '--signature', str(paths[2]), '--pinned-public-key', str(public),
            '--old-snapshot', str(old), '--workspace', str(work),
            '--interrupt-after', str(at), '--simulate-hard-exit']


@pytest.mark.parametrize('at', [1, 2])
def test_hard_process_termination_recovers_in_fresh_process(tmp_path, at):
    old, _, paths, _, public = make(tmp_path)
    work = tmp_path / 'isolated'; work.mkdir()
    before = {p.name: p.read_bytes() for p in old.iterdir()}
    result = subprocess.run(_begin_command(paths, public, old, work, at),
                            cwd=ROOT, capture_output=True, text=True, timeout=20)
    assert result.returncode == 86, result.stderr
    sessions = list(work.glob('packpilot-offline-tx-*'))
    assert len(sessions) == 1
    session = sessions[0]
    journal = json.loads((session / 'journal.json').read_text())
    assert journal['status'] == 'applying' and journal['applied_steps'] == at
    assert journal['installation_enabled'] is False

    # Recovery is a new OS process, never the killed interpreter.
    recovery = subprocess.run([sys.executable, str(CLI), 'recover',
        '--session', str(session), '--workspace', str(work),
        '--pinned-public-key', str(public), '--simulated-health-ok'],
        cwd=ROOT, capture_output=True, text=True, timeout=20)
    assert recovery.returncode == 0, recovery.stderr
    assert json.loads(recovery.stdout)['status'] == 'simulated-rollback'
    assert (session / 'sandbox' / 'PackPilot.exe').read_bytes() == b'MZ-old-app'
    assert (session / 'sandbox' / 'engine.dll').read_bytes() == b'MZ-old-dll'
    assert {p.name: p.read_bytes() for p in old.iterdir()} == before


def test_hard_exit_requires_explicit_step(tmp_path):
    old, _, paths, _, public = make(tmp_path)
    work = tmp_path / 'isolated'; work.mkdir()
    args = _begin_command(paths, public, old, work, 1)
    # CLI must reject a hard-exit request without a selected step.
    at = args.index('--interrupt-after')
    del args[at:at + 2]
    result = subprocess.run(args, cwd=ROOT, capture_output=True, text=True, timeout=20)
    assert result.returncode != 0
    assert not list(work.iterdir())


def test_hard_exit_rejects_tampered_base_before_session(tmp_path):
    old, _, paths, _, public = make(tmp_path)
    work = tmp_path / 'isolated'; work.mkdir()
    (old / 'PackPilot.exe').write_bytes(b'foreign')
    result = subprocess.run(_begin_command(paths, public, old, work, 1),
                            cwd=ROOT, capture_output=True, text=True, timeout=20)
    assert result.returncode == 2
    assert not list(work.iterdir())


def test_recovery_rejects_changed_sandbox_after_real_exit(tmp_path):
    old, _, paths, _, public = make(tmp_path)
    work = tmp_path / 'isolated'; work.mkdir()
    result = subprocess.run(_begin_command(paths, public, old, work, 1),
                            cwd=ROOT, capture_output=True, text=True, timeout=20)
    assert result.returncode == 86
    session = next(work.glob('packpilot-offline-tx-*'))
    (session / 'sandbox' / 'PackPilot.exe').write_bytes(b'foreign')
    recovery = subprocess.run([sys.executable, str(CLI), 'recover',
        '--session', str(session), '--workspace', str(work),
        '--pinned-public-key', str(public)],
        cwd=ROOT, capture_output=True, text=True, timeout=20)
    assert recovery.returncode == 2
    assert (session / 'sandbox' / 'PackPilot.exe').read_bytes() == b'foreign'
