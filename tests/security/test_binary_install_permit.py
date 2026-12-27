"""Cryptographically bound installer permit: not a live install switch."""
import pytest
from tests.packaging.test_binary_patch_candidate import make
from binary_patch_install_permit import create_signed_install_permit, verify_signed_install_permit


def fixture(tmp_path):
    old, new, files, secret, public = make(tmp_path)
    archive, manifest, signature = [p.read_bytes() for p in files]
    return archive, manifest, signature, secret, public


def issue(data):
    a, m, s, private, public = data
    return create_signed_install_permit(archive=a, manifest=m, signature=s,
        signing_private_key=private, pinned_public_key=public)


def verify(data, permit, sign, **replacements):
    a, m, s, _, public = data
    return verify_signed_install_permit(permit=permit, permit_signature=sign,
        archive=replacements.get('archive', a), manifest=replacements.get('manifest', m),
        signature=replacements.get('signature', s), pinned_public_key=public)


def test_round_trip_binds_signed_candidate_but_never_authorizes_live_install(tmp_path):
    data = fixture(tmp_path)
    permit, sign = issue(data)
    result = verify(data, permit, sign)
    assert result['permit_signature_verified'] is True
    assert result['installation_enabled'] is False
    assert result['publication_authorized'] is False


@pytest.mark.parametrize('part', ['archive', 'manifest', 'signature'])
def test_any_modified_candidate_bytes_rejected(tmp_path, part):
    data = fixture(tmp_path)
    permit, sign = issue(data)
    content = {'archive': data[0], 'manifest': data[1], 'signature': data[2]}[part]
    with pytest.raises(Exception):
        verify(data, permit, sign, **{part: content + b'changed'})


def test_permit_byte_tamper_rejected(tmp_path):
    data = fixture(tmp_path)
    permit, sign = issue(data)
    with pytest.raises(Exception):
        verify(data, permit.replace(b'candidate-only', b'install-enabled'), sign)


def test_signature_tamper_rejected(tmp_path):
    data = fixture(tmp_path)
    permit, sign = issue(data)
    with pytest.raises(Exception):
        verify(data, permit, b'0' * 64)


def test_permit_for_other_signed_candidate_rejected(tmp_path):
    first = tmp_path / 'first'
    first.mkdir()
    second = tmp_path / 'second'
    second.mkdir()
    a = fixture(first)
    b = fixture(second)
    permit, sign = issue(a)
    with pytest.raises(Exception):
        verify_signed_install_permit(permit=permit, permit_signature=sign,
            archive=b[0], manifest=b[1], signature=b[2], pinned_public_key=b[4])
