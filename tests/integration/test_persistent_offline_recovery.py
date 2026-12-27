import json
import pytest
from tests.packaging.test_binary_patch_candidate import make
from self_binary_patch_recovery import begin_offline_patch_transaction, finish_offline_patch_transaction


def setup(tmp_path, *, interruption=None):
    old, new, paths, _, public = make(tmp_path)
    workspace = tmp_path / 'scratch'
    workspace.mkdir()
    result = begin_offline_patch_transaction(archive=paths[0].read_bytes(),
        manifest=paths[1].read_bytes(), signature=paths[2].read_bytes(),
        pinned_public_key=public, old_root=old, workspace=workspace,
        interrupt_after=interruption)
    return old, new, public, workspace, result


@pytest.mark.parametrize('at', [1, 2])
def test_interrupted_transaction_recovers_after_new_call(tmp_path, at):
    old, _, public, workspace, result = setup(tmp_path, interruption=at)
    assert result['status'] == 'interrupted'
    tx = result['session']
    assert finish_offline_patch_transaction(session=tx, workspace=workspace,
        pinned_public_key=public, simulated_health_ok=True)['status'] == 'simulated-rollback'
    from pathlib import Path
    assert (Path(tx) / 'sandbox' / 'PackPilot.exe').read_bytes() == b'MZ-old-app'
    assert (Path(tx) / 'sandbox' / 'engine.dll').read_bytes() == b'MZ-old-dll'
    assert (old / 'PackPilot.exe').read_bytes() == b'MZ-old-app'
    assert finish_offline_patch_transaction(session=tx, workspace=workspace,
        pinned_public_key=public)['status'] == 'simulated-rollback'


def test_simulated_health_ack_explicit_only(tmp_path):
    old, _, public, workspace, result = setup(tmp_path)
    assert result['status'] == 'awaiting-simulated-health'
    assert finish_offline_patch_transaction(session=result['session'], workspace=workspace,
        pinned_public_key=public, simulated_health_ok=True)['status'] == 'simulated-success'
    assert (old / 'PackPilot.exe').read_bytes() == b'MZ-old-app'


def test_default_fail_closed_without_health_ack(tmp_path):
    _, _, public, workspace, result = setup(tmp_path)
    assert finish_offline_patch_transaction(session=result['session'], workspace=workspace,
        pinned_public_key=public)['status'] == 'simulated-rollback'


def test_modified_sandbox_refuses_rollback(tmp_path):
    from pathlib import Path
    _, _, public, workspace, result = setup(tmp_path, interruption=1)
    tx = Path(result['session'])
    (tx / 'sandbox' / 'PackPilot.exe').write_bytes(b'foreign content')
    with pytest.raises(ValueError, match='Haricen'):
        finish_offline_patch_transaction(session=tx, workspace=workspace,
            pinned_public_key=public)
    assert (tx / 'sandbox' / 'PackPilot.exe').read_bytes() == b'foreign content'


def test_modified_original_refuses_recovery(tmp_path):
    from pathlib import Path
    _, _, public, workspace, result = setup(tmp_path, interruption=1)
    tx = Path(result['session'])
    (tx / 'original' / 'PackPilot.exe').write_bytes(b'foreign')
    with pytest.raises(ValueError):
        finish_offline_patch_transaction(session=tx, workspace=workspace,
            pinned_public_key=public)


def test_workspace_cannot_be_source_directory(tmp_path):
    old, _, paths, _, public = make(tmp_path)
    with pytest.raises(ValueError, match='bağımsız'):
        begin_offline_patch_transaction(archive=paths[0].read_bytes(),
            manifest=paths[1].read_bytes(), signature=paths[2].read_bytes(),
            pinned_public_key=public, old_root=old, workspace=old)


def test_unauthorized_session_path_rejected(tmp_path):
    _, _, public, workspace, result = setup(tmp_path, interruption=1)
    with pytest.raises(ValueError, match='bağımsız'):
        finish_offline_patch_transaction(session=result['session'],
            workspace=tmp_path, pinned_public_key=public)


def test_corrupted_signed_manifest_rejected(tmp_path):
    from pathlib import Path
    _, _, public, workspace, result = setup(tmp_path, interruption=1)
    tx = Path(result['session'])
    (tx / 'candidate.json').write_bytes((tx / 'candidate.json').read_bytes() + b' ')
    with pytest.raises(Exception):
        finish_offline_patch_transaction(session=tx, workspace=workspace,
            pinned_public_key=public)


def test_cli_begin_and_recover(tmp_path, capsys):
    import json
    from tools.offline_patch_transaction import main
    old, _, paths, _, public = make(tmp_path)
    workspace = tmp_path / 'work'; workspace.mkdir()
    assert main(['begin', '--archive', str(paths[0]), '--manifest', str(paths[1]),
                 '--signature', str(paths[2]), '--pinned-public-key', str(public),
                 '--old-snapshot', str(old), '--workspace', str(workspace),
                 '--interrupt-after', '1']) == 0
    tx = json.loads(capsys.readouterr().out)['session']
    assert main(['recover', '--session', tx, '--workspace', str(workspace),
                 '--pinned-public-key', str(public)]) == 0
    assert json.loads(capsys.readouterr().out)['status'] == 'simulated-rollback'
