import json
import hashlib

import pytest
from cryptography.hazmat.primitives import serialization
from update_manifest import manifest_bytes
from common_updater_compatibility import required_assets
from packpilot_file_inventory import create_inventory, sign_inventory
from packpilot_combined_release_preflight import review_combined_release
from tests.security.test_signed_inventory_patch import scenario


def base(tmp_path):
    inputs, old, _ = scenario(tmp_path)
    setup = inputs['baseline_setup']
    version = inputs['base_version']
    _, name, sig = required_assets('packpilot', version)
    release = tmp_path / name
    release_sig = tmp_path / sig
    private = serialization.load_pem_private_key(inputs['signing_private_key'].read_bytes(), password=None)
    raw = manifest_bytes(setup, 'packpilot', version)
    release.write_bytes(raw)
    release_sig.write_text(private.sign(raw).hex() + '\n')
    return dict(setup=setup, setup_manifest=release, setup_signature=release_sig,
                file_inventory=inputs['baseline_manifest'],
                file_inventory_signature=inputs['baseline_signature'],
                trusted_public_key=inputs['pinned_public_key'], version=version), private


def test_setup_and_files_signed_but_no_release_authority(tmp_path):
    opts, _ = base(tmp_path)
    r = review_combined_release(**opts)
    assert r['setup_verified'] and r['inventory_verified']
    assert r['publication_authorized'] is False and r['patch_installable'] is False


def test_fake_patch_exe_is_never_installable(tmp_path):
    opts, key = base(tmp_path)
    exe = tmp_path / 'PackPilot-1.3.24-Yama.exe'
    exe.write_bytes(b'MZ' + b'0' * 100)
    doc = dict(schema=1, kind='packpilot-binary-patch-exe', base_version='1.3.23',
               version='1.3.24', name=exe.name, size=exe.stat().st_size,
               sha256=hashlib.sha256(exe.read_bytes()).hexdigest(),
               publisher_thumbprint='A'*40,
               publisher_key_sha256=hashlib.sha256(key.public_key().public_bytes(
                   serialization.Encoding.Raw, serialization.PublicFormat.Raw)).hexdigest(),
               candidate_manifest_sha256='0'*64, installation_enabled=False,
               publication_authorized=False, baseline_disk_verified=False)
    raw = (json.dumps(doc, sort_keys=True, separators=(',', ':')) + '\n').encode()
    manifest = tmp_path / (exe.name+'.json')
    signature = tmp_path / (exe.name+'.sig')
    manifest.write_bytes(raw)
    signature.write_bytes(key.sign(raw))
    opts.update(patch_exe=exe, patch_manifest=manifest, patch_signature=signature)
    with pytest.raises(ValueError, match='Authenticode'):
        review_combined_release(**opts)
    report = review_combined_release(**opts, authenticode_verifier=lambda *_: True)
    assert report['patch_verified'] and not report['patch_installable']
    assert report['publication_authorized'] is False
    exe.write_bytes(b'tampered')
    with pytest.raises(ValueError, match='doğrulaması'):
        review_combined_release(**opts, authenticode_verifier=lambda *_: True)
