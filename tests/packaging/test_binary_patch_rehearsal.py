import pytest
from pathlib import Path
from tests.packaging.test_binary_patch_candidate import make
from self_binary_patch_rehearsal import rehearse_binary_patch_candidate


def run(old, paths, public, work, **kwargs):
    work.mkdir()
    return rehearse_binary_patch_candidate(archive=paths[0].read_bytes(),
        manifest=paths[1].read_bytes(), signature=paths[2].read_bytes(),
        pinned_public_key=public, old_root=old, workspace=work, **kwargs)


def test_isolated_success_does_not_edit_original(tmp_path):
    old, new, paths, _, public = make(tmp_path)
    before = {p.name: p.read_bytes() for p in old.iterdir()}
    result = run(old, paths, public, tmp_path / 'scratch')
    assert result['status'] == 'simulated-success'
    assert result['installation_enabled'] is False
    assert {p.name: p.read_bytes() for p in old.iterdir()} == before
    assert list((tmp_path / 'scratch').iterdir()) == []


@pytest.mark.parametrize('fail', [1, 2])
def test_interrupted_apply_rolls_back_only_sandbox(tmp_path, fail):
    old, new, paths, _, public = make(tmp_path)
    result = run(old, paths, public, tmp_path / 'scratch', simulate_failure_at=fail)
    assert result['status'] == 'simulated-rollback'
    assert (old / 'PackPilot.exe').read_bytes() == b'MZ-old-app'
    assert list((tmp_path / 'scratch').iterdir()) == []


def test_health_failure_rollback(tmp_path):
    old, new, paths, _, public = make(tmp_path)
    assert run(old, paths, public, tmp_path / 'scratch', simulate_health_failure=True)['status'] == 'simulated-rollback'


def test_tampered_base_rejected_without_workspace_effect(tmp_path):
    old, new, paths, _, public = make(tmp_path)
    (old / 'engine.dll').write_bytes(b'tampered')
    with pytest.raises(ValueError, match='temel sürümü'):
        run(old, paths, public, tmp_path / 'scratch')
    assert list((tmp_path / 'scratch').iterdir()) == []


def test_workspace_must_be_independent(tmp_path):
    old, new, paths, _, public = make(tmp_path)
    with pytest.raises(ValueError, match='bağımsız'):
        rehearse_binary_patch_candidate(archive=paths[0].read_bytes(),
            manifest=paths[1].read_bytes(), signature=paths[2].read_bytes(),
            pinned_public_key=public, old_root=old, workspace=old)


def test_tampered_signature_rejected(tmp_path):
    old, new, paths, _, public = make(tmp_path)
    (tmp_path / 'scratch').mkdir()
    with pytest.raises(Exception):
        rehearse_binary_patch_candidate(archive=paths[0].read_bytes(),
            manifest=paths[1].read_bytes(), signature=b'0'*64,
            pinned_public_key=public, old_root=old, workspace=tmp_path / 'scratch')
    assert list((tmp_path / 'scratch').iterdir()) == []


def test_cli_simulated_success(tmp_path, capsys):
    from tools.rehearse_self_binary_patch import main
    old, new, paths, _, public = make(tmp_path)
    work = tmp_path / 'workspace'
    work.mkdir()
    assert main(['--archive', str(paths[0]), '--manifest', str(paths[1]),
                 '--signature', str(paths[2]), '--pinned-public-key', str(public),
                 '--old-snapshot', str(old), '--workspace', str(work)]) == 0
    assert 'simulated-success' in capsys.readouterr().out
    assert (old / 'PackPilot.exe').read_bytes() == b'MZ-old-app'
