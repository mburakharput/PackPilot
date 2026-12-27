"""The child-process evidence cannot authorize an installed app update."""
from pathlib import Path
from unittest.mock import patch
import pytest
from tests.integration.test_external_binary_worker import scenario, launch
from offline_patch_health import (probe_disposable_snapshot,
    decide_external_offline_health, inspect_disposable_snapshot)


def prepare(tmp_path, *, interrupt_after=None):
    old, artifacts, pub, work = scenario(tmp_path)
    result = launch(old, artifacts, pub, work, interrupt_after=interrupt_after)
    return old, pub, work, Path(result['session'])


def test_observed_child_process_and_commit_only_sandbox(tmp_path):
    old, pub, work, tx = prepare(tmp_path)
    proof = probe_disposable_snapshot(session=tx, workspace=work, pinned_public_key=pub)
    assert proof['observed_pid'] > 0
    assert proof['installation_enabled'] is False
    assert proof['mode'] == 'offline-process-probe'
    result = decide_external_offline_health(session=tx, workspace=work, pinned_public_key=pub)
    assert result['status'] == 'simulated-success'
    assert result['health_evidence'] == 'offline-process-probe'
    assert (old / 'PackPilot.exe').read_bytes() == b'MZ-old-app'


def test_interrupted_patch_rolls_back_despite_health_call(tmp_path):
    old, pub, work, tx = prepare(tmp_path, interrupt_after=1)
    result = decide_external_offline_health(session=tx, workspace=work, pinned_public_key=pub)
    assert result['status'] == 'simulated-rollback'
    assert (tx / 'sandbox' / 'PackPilot.exe').read_bytes() == b'MZ-old-app'


def test_tampered_new_executable_causes_rollback_refusal(tmp_path):
    _, pub, work, tx = prepare(tmp_path)
    (tx / 'sandbox' / 'PackPilot.exe').write_bytes(b'foreign')
    with pytest.raises(ValueError):
        decide_external_offline_health(session=tx, workspace=work, pinned_public_key=pub)


def test_modified_signed_manifest_is_not_promoted(tmp_path):
    _, pub, work, tx = prepare(tmp_path)
    (tx / 'candidate.json').write_bytes((tx / 'candidate.json').read_bytes() + b' ')
    with pytest.raises(Exception):
        decide_external_offline_health(session=tx, workspace=work, pinned_public_key=pub)


def test_probe_failure_rolls_back(tmp_path):
    _, pub, work, tx = prepare(tmp_path)
    with patch('offline_patch_health.probe_disposable_snapshot', side_effect=ValueError('probe failed')):
        result = decide_external_offline_health(session=tx, workspace=work, pinned_public_key=pub)
    assert result['status'] == 'simulated-rollback'


def test_probe_timeout_rolls_back(tmp_path):
    _, pub, work, tx = prepare(tmp_path)
    with patch('offline_patch_health.probe_disposable_snapshot', side_effect=ValueError('timeout')):
        result = decide_external_offline_health(session=tx, workspace=work, pinned_public_key=pub)
    assert result['status'] == 'simulated-rollback'


def test_wrong_workspace_refused(tmp_path):
    _, pub, work, tx = prepare(tmp_path)
    with pytest.raises(ValueError):
        probe_disposable_snapshot(session=tx, workspace=tx, pinned_public_key=pub)


def test_invalid_challenge_refused(tmp_path):
    _, pub, work, tx = prepare(tmp_path)
    with pytest.raises(ValueError):
        inspect_disposable_snapshot(session=tx, workspace=work,
            pinned_public_key=pub, challenge='invalid')


def test_untrusted_key_not_promoted(tmp_path):
    _, pub, work, tx = prepare(tmp_path)
    pub.write_text('broken')
    with pytest.raises(Exception):
        decide_external_offline_health(session=tx, workspace=work, pinned_public_key=pub)
