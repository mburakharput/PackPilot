"""Signed permit and independent subprocess acceptance; installation stays off."""
import pytest
from tests.packaging.test_binary_patch_candidate import make
from binary_patch_install_permit import create_signed_install_permit
from permit_bound_patch_acceptance import run_permit_bound_offline_acceptance


def fixture(tmp_path):
    old, _, artifacts, private, public = make(tmp_path)
    archive, manifest, signature = (item.read_bytes() for item in artifacts)
    signed, signed_sig = create_signed_install_permit(
        archive=archive, manifest=manifest, signature=signature,
        signing_private_key=private, pinned_public_key=public)
    permit = tmp_path / 'permit.json'
    sig = tmp_path / 'permit.sig'
    permit.write_bytes(signed)
    sig.write_bytes(signed_sig)
    work = tmp_path / 'work'
    work.mkdir()
    return old, artifacts, public, permit, sig, work


def run(parts, **kw):
    old, (archive, manifest, signature), public, permit, sig, work = parts
    return run_permit_bound_offline_acceptance(
        archive=archive, manifest=manifest, signature=signature,
        permit=permit, permit_signature=sig, pinned_public_key=public,
        old_snapshot=old, workspace=work, **kw)


def test_verified_permit_and_subprocess_simulated_success(tmp_path):
    p = fixture(tmp_path)
    result = run(p, health_ok=True)
    assert result['status'] == 'simulated-success'
    assert result['permit_signature_verified']
    assert result['external_process_verified']
    assert result['installation_enabled'] is False
    assert (p[0] / 'PackPilot.exe').read_bytes() == b'MZ-old-app'


def test_unapproved_health_rolls_back_clone(tmp_path):
    p = fixture(tmp_path)
    result = run(p)
    assert result['status'] == 'simulated-rollback'
    assert (p[0] / 'engine.dll').read_bytes() == b'MZ-old-dll'


@pytest.mark.parametrize('cut', [1, 2])
def test_interruption_rolls_back_without_promoting_health(tmp_path, cut):
    p = fixture(tmp_path)
    result = run(p, health_ok=True, interrupt_after=cut)
    assert result['status'] == 'simulated-rollback'
    assert (p[0] / 'PackPilot.exe').read_bytes() == b'MZ-old-app'


@pytest.mark.parametrize('position', [3, 4])
def test_changed_permit_or_signature_refused_before_subprocess(tmp_path, position):
    p = fixture(tmp_path)
    original = p[position].read_bytes()
    p[position].write_bytes(original + b'tamper')
    with pytest.raises(Exception):
        run(p, health_ok=True)
    assert not list(p[-1].iterdir())


def test_wrong_old_files_fail_before_subprocess(tmp_path):
    p = fixture(tmp_path)
    (p[0] / 'PackPilot.exe').write_bytes(b'MZ-wrong-version')
    with pytest.raises(ValueError):
        run(p)
    assert not list(p[-1].iterdir())


def test_workspaces_cannot_overlap(tmp_path):
    p = fixture(tmp_path)
    with pytest.raises(ValueError):
        run_permit_bound_offline_acceptance(
            archive=p[1][0], manifest=p[1][1], signature=p[1][2],
            permit=p[3], permit_signature=p[4], pinned_public_key=p[2],
            old_snapshot=p[0], workspace=p[0])
