"""r398 external process boundary remains offline-only and fails closed."""
from pathlib import Path
import pytest
from tests.packaging.test_binary_patch_candidate import make
from external_binary_patch_worker import (run_external_offline_patch,
                                          recover_external_offline_patch,
                                          _run_worker)


def scenario(tmp_path):
    old, _, artifacts, _, public = make(tmp_path)
    workspace = tmp_path / 'independent-workspace'
    workspace.mkdir()
    return old, artifacts, public, workspace


def launch(old, artifacts, pub, work, **extra):
    return run_external_offline_patch(archive=artifacts[0], manifest=artifacts[1],
        signature=artifacts[2], pinned_public_key=pub, old_snapshot=old,
        workspace=work, **extra)


def test_independent_process_apply_and_separate_health_approval(tmp_path):
    old, artifacts, pub, work = scenario(tmp_path)
    result = launch(old, artifacts, pub, work)
    assert result['status'] == 'awaiting-simulated-health'
    assert result['installation_enabled'] is False
    tx = Path(result['session'])
    assert (tx / 'sandbox' / 'PackPilot.exe').read_bytes() == b'MZ-new-app'
    assert (old / 'PackPilot.exe').read_bytes() == b'MZ-old-app'
    done = recover_external_offline_patch(session=tx, workspace=work,
                                           pinned_public_key=pub, simulated_health_ok=True)
    assert done['status'] == 'simulated-success'
    assert (old / 'PackPilot.exe').read_bytes() == b'MZ-old-app'


@pytest.mark.parametrize('cut', [1, 2])
def test_independent_process_interruption_and_recovery(tmp_path, cut):
    old, artifacts, pub, work = scenario(tmp_path)
    result = launch(old, artifacts, pub, work, interrupt_after=cut)
    assert result['status'] == 'interrupted'
    tx = Path(result['session'])
    assert recover_external_offline_patch(session=tx, workspace=work,
        pinned_public_key=pub, simulated_health_ok=True)['status'] == 'simulated-rollback'
    assert (tx / 'sandbox' / 'PackPilot.exe').read_bytes() == b'MZ-old-app'
    assert (tx / 'sandbox' / 'engine.dll').read_bytes() == b'MZ-old-dll'


def test_missing_health_approval_rolls_back(tmp_path):
    old, artifacts, pub, work = scenario(tmp_path)
    result = launch(old, artifacts, pub, work)
    assert recover_external_offline_patch(session=result['session'], workspace=work,
                                           pinned_public_key=pub)['status'] == 'simulated-rollback'


def test_edited_old_snapshot_is_rejected_without_mutation(tmp_path):
    old, artifacts, pub, work = scenario(tmp_path)
    (old / 'PackPilot.exe').write_bytes(b'MZ-tampered')
    with pytest.raises(ValueError):
        launch(old, artifacts, pub, work)
    assert list(work.iterdir()) == []


def test_bad_workspace_or_source_rejected(tmp_path):
    old, artifacts, pub, work = scenario(tmp_path)
    with pytest.raises(ValueError):
        launch(old, artifacts, pub, old)
    with pytest.raises(ValueError):
        launch(old, artifacts, pub, work, interrupt_after=0)


def test_invalid_session_refused(tmp_path):
    old, artifacts, pub, work = scenario(tmp_path)
    with pytest.raises(ValueError):
        recover_external_offline_patch(session=old, workspace=work, pinned_public_key=pub)


def test_child_invalid_operation_rejected():
    with pytest.raises(ValueError):
        _run_worker(['not-a-valid-operation'])


def test_invalid_timeout_rejected():
    with pytest.raises(ValueError):
        _run_worker(['begin'], timeout=0)
