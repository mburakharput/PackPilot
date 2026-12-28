"""Tests for central trust records inventory and safe Ed25519 key rotation."""
from __future__ import annotations

import base64
import hashlib
import json
from pathlib import Path

import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from packpilot_core.errors import SecurityError
from packpilot_core.services.trust_records_service import (
    apply_key_rotation,
    list_trust_records,
    preview_key_rotation,
    summarize_trust_records,
)


def _gen_ed25519():
    priv = Ed25519PrivateKey.generate()
    pub_pem = priv.public_key().public_bytes(
        serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo
    )
    raw = priv.public_key().public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw)
    fp = hashlib.sha256(raw).hexdigest()
    return priv, pub_pem, fp


def test_list_trust_records_reports_matched_missing_and_mismatch(tmp_path):
    _priv, pub_pem, fp = _gen_ed25519()
    _priv2, pub_pem2, fp2 = _gen_ed25519()

    # Matched app
    matched_dir = tmp_path / '.package-pilotage' / 'release-trust' / 'app-ok'
    matched_dir.mkdir(parents=True)
    (matched_dir / 'publisher-public.pem').write_bytes(pub_pem)
    (matched_dir / 'release-profile.json').write_text(
        json.dumps({'schema': 1, 'applications': {'app-ok': {'trusted_fingerprint': fp}}}),
        encoding='utf-8',
    )

    # Mismatched app (profile fp != pub key fp)
    bad_dir = tmp_path / '.package-pilotage' / 'release-trust' / 'app-bad'
    bad_dir.mkdir(parents=True)
    (bad_dir / 'publisher-public.pem').write_bytes(pub_pem2)
    (bad_dir / 'release-profile.json').write_text(
        json.dumps({'schema': 1, 'applications': {'app-bad': {'trusted_fingerprint': fp}}}),
        encoding='utf-8',
    )

    settings = tmp_path / 'signing.json'
    settings.write_text(json.dumps({'keys': {'app-ok': {'fingerprint': fp}}}), encoding='utf-8')

    projects = {
        'app-ok': {'name': 'App OK', 'repository': 'owner/app-ok'},
        'app-bad': {'name': 'App Bad', 'repository': 'owner/app-bad'},
        'app-new': {'name': 'App New', 'repository': 'owner/app-new'},
    }
    records = list_trust_records(tmp_path, {}, settings, projects)
    by_id = {r['app_id']: r for r in records}

    assert by_id['app-ok']['status'] == 'Eşleşti'
    assert by_id['app-ok']['fingerprint'] == fp
    assert by_id['app-bad']['status'] == 'Uyumsuz'
    assert by_id['app-new']['status'] == 'Güven Kaydı Yok'

    summary = summarize_trust_records(records)
    assert summary['total'] == 3
    assert summary['matched'] == 1
    assert summary['mismatch'] == 1
    assert summary['missing_trust'] == 1


def test_key_rotation_preview_and_apply_require_valid_signed_schema2(tmp_path):
    old_priv, old_pub_pem, old_fp = _gen_ed25519()
    new_priv, new_pub_pem, new_fp = _gen_ed25519()

    pub_file = tmp_path / 'root.pub'
    pub_file.write_bytes(old_pub_pem)
    policy_path = tmp_path / 'update-policy.json'
    policy_path.write_text(
        json.dumps({
            'schema': 1,
            'app': 'PackPilot',
            'repository': 'owner/releases',
            'public_key': 'root.pub',
            'key_sha256': old_fp,
        }),
        encoding='utf-8',
    )

    payload = {
        'schema': 2,
        'app_id': 'PackPilot',
        'old_fingerprint': old_fp,
        'new_public_pem': new_pub_pem.decode('ascii'),
        'new_fingerprint': new_fp,
        'sequence': 1,
        'bridge_version': '1.3.29',
        'rotated_at': '2026-12-29T00:00:00Z',
    }
    canonical = json.dumps(payload, sort_keys=True, separators=(',', ':')).encode('utf-8')
    doc = {'payload': payload, 'signature_hex': old_priv.sign(canonical).hex()}
    doc_path = tmp_path / 'rotation.json'
    doc_path.write_text(json.dumps(doc), encoding='utf-8')

    # Unapproved apply must fail closed
    with pytest.raises(SecurityError):
        apply_key_rotation(policy_path, doc_path, '1.3.29', approved=False)

    # Preview validates cleanly without modifying policy
    result = preview_key_rotation(policy_path, doc_path, '1.3.29')
    assert result['info']['new_fingerprint'] == new_fp
    assert 'manifest_rotations' not in json.loads(policy_path.read_text(encoding='utf-8'))

    # Apply with wrong bridge version must fail
    with pytest.raises(SecurityError):
        apply_key_rotation(policy_path, doc_path, '1.3.28', approved=True)

    # Approved apply with matching bridge version succeeds and updates active key
    applied = apply_key_rotation(policy_path, doc_path, '1.3.29', approved=True)
    assert applied['new_fingerprint'] == new_fp
    from packpilot_core.services import key_rotation_service
    assert key_rotation_service.active_fingerprint(policy_path) == new_fp


def test_trust_records_dialog_constructs_with_both_tabs(tmp_path):
    pytest.importorskip('PySide6')
    from PySide6.QtWidgets import QApplication
    from trust_records_dialog import TrustRecordsDialog

    app = QApplication.instance() or QApplication([])
    dialog = TrustRecordsDialog(
        None,
        root=tmp_path,
        config={},
        signing_settings=tmp_path / 'signing.json',
        projects={'demo': {'name': 'Demo', 'repository': 'owner/demo'}},
    )
    assert dialog.tabs.count() == 2
    assert dialog.table.rowCount() == 1
    assert not dialog.apply_btn.isEnabled()
    dialog.close()
    assert app is not None
