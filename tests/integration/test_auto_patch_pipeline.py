import json
from pathlib import Path

import pytest
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from packpilot_auto_patch_pipeline import create_patch_from_release
from previous_packpilot_release import BaselineUnavailable
from update_manifest import manifest_bytes
from packpilot_file_inventory import create_inventory, sign_inventory, sidecar_names
from tests.security.test_signed_inventory_patch import scenario


def inputs(tmp_path):
    args, old, new = scenario(tmp_path)
    setup = args['baseline_setup']
    base = args['base_version']
    from cryptography.hazmat.primitives import serialization
    publisher = serialization.load_pem_private_key(args['signing_private_key'].read_bytes(), password=None)
    release = tmp_path / f'PackPilot-{base}-manifest.json'
    signature = tmp_path / f'PackPilot-{base}-manifest.json.sig'
    # Asset names must match the updater's fixed published identity contract.
    from common_updater_compatibility import required_assets
    _, mname, sname = required_assets('packpilot', base)
    release = tmp_path / mname
    signature = tmp_path / sname
    raw = manifest_bytes(setup, 'packpilot', base)
    release.write_bytes(raw)
    signature.write_text(publisher.sign(raw).hex() + '\n', encoding='ascii')
    assets = [setup, release, signature, args['baseline_manifest'], args['baseline_signature']]
    def gh(*parts):
        if parts[:2] == ('release', 'list'):
            return json.dumps([{'tagName': f'PackPilot-v{base}', 'isDraft': False, 'isPrerelease': False}])
        if parts[:2] == ('release', 'view'):
            return json.dumps({'tagName': f'PackPilot-v{base}', 'isDraft': False,
                               'isPrerelease': False,
                               'assets': [{'name': x.name} for x in assets]})
        if parts[:2] == ('release', 'download'):
            name = parts[parts.index('--pattern') + 1]
            target = Path(parts[parts.index('--dir') + 1]) / name
            target.write_bytes(next(x.read_bytes() for x in assets if x.name == name))
            return ''
        raise AssertionError(parts)
    values = dict(release_repository='owner/releases', target_version='1.3.25',
                  new_root=new, signing_private_key=args['signing_private_key'],
                  pinned_public_key=args['pinned_public_key'], output_dir=args['output_dir'], gh=gh)
    return values, assets, old


def test_happy_path_old_source_not_needed(tmp_path):
    values, _, old = inputs(tmp_path)
    for f in old.iterdir(): f.unlink()
    old.rmdir()
    result = create_patch_from_release(**values)
    assert result['baseline_signature_verified'] is True
    assert result['inventory_signature_verified'] is True
    assert result['installation_enabled'] is False
    assert all(Path(p).is_file() for p in result['candidate_files'])


def test_missing_inventory_fails_closed(tmp_path):
    values, assets, _ = inputs(tmp_path)
    assets.pop()
    with pytest.raises(BaselineUnavailable, match='envanter'):
        create_patch_from_release(**values)
    assert not list(values['output_dir'].iterdir())


def test_modified_setup_fails_closed(tmp_path):
    values, assets, _ = inputs(tmp_path)
    assets[0].write_bytes(b'wrong')
    with pytest.raises(BaselineUnavailable, match='imza'):
        create_patch_from_release(**values)
    assert not list(values['output_dir'].iterdir())


def test_draft_fails_closed(tmp_path):
    values, assets, _ = inputs(tmp_path)
    real = values['gh']
    def draft(*parts):
        result = real(*parts)
        if parts[:2] == ('release', 'view'):
            doc = json.loads(result)
            doc['isDraft'] = True
            return json.dumps(doc)
        return result
    values['gh'] = draft
    with pytest.raises(BaselineUnavailable, match='yayımlanmış'):
        create_patch_from_release(**values)


def test_added_file_requires_full_setup(tmp_path):
    values, _, _ = inputs(tmp_path)
    (values['new_root'] / 'extra.dll').write_bytes(b'new')
    with pytest.raises(ValueError, match='tam Setup'):
        create_patch_from_release(**values)


def test_auto_exe_build_injection_preserves_authorization(tmp_path):
    values, _, _ = inputs(tmp_path)
    calls = []
    def builder(**kwargs):
        calls.append(kwargs)
        return ('not-installed.exe',)
    result = create_patch_from_release(**values, build_exe=True,
        publisher_thumbprint='A'*40, exe_builder=builder)
    assert result['publication_authorized'] is False
    assert calls[0]['publisher_thumbprint'] == 'A'*40
