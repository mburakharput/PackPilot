"""Offline tests never access GitHub or require a private source repository."""
import json
from pathlib import Path
import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from common_updater_compatibility import required_assets
from update_manifest import manifest_bytes
from previous_packpilot_release import (BaselineUnavailable, published_candidates,
                                        discover_previous_release)


def _release(tag, draft=False, prerelease=False):
    return {'tagName': tag, 'isDraft': draft, 'isPrerelease': prerelease}


class FakeGithub:
    def __init__(self, directory, rows, detail=None):
        self.directory, self.rows, self.detail = directory, rows, detail
        self.calls = []

    def __call__(self, *args):
        self.calls.append(args)
        if args[:2] == ('release', 'list'):
            return json.dumps(self.rows)
        if args[:2] == ('release', 'view'):
            return json.dumps(self.detail)
        if args[:2] == ('release', 'download'):
            import shutil
            name = args[args.index('--pattern') + 1]
            dest = Path(args[args.index('--dir') + 1])
            shutil.copy2(self.directory / name, dest / name)
            return ''
        raise AssertionError(args)


def fixture(tmp_path):
    key = Ed25519PrivateKey.generate()
    expected = required_assets('packpilot', '1.3.24')
    setup, manifest, sig = (tmp_path / x for x in expected)
    setup.write_bytes(b'PackPilot synthetic installer')
    raw = manifest_bytes(setup, 'packpilot', '1.3.24')
    manifest.write_bytes(raw)
    sig.write_text(key.sign(raw).hex(), encoding='ascii')
    pub = tmp_path / 'trusted.pub'
    pub.write_bytes(key.public_key().public_bytes(serialization.Encoding.PEM,
                                                   serialization.PublicFormat.SubjectPublicKeyInfo))
    gh = FakeGithub(tmp_path, [_release('PackPilot-v1.3.24')],
                    {'tagName': 'PackPilot-v1.3.24', 'isDraft': False,
                     'isPrerelease': False, 'assets': [{'name': n} for n in expected]})
    return gh, pub, setup, manifest, sig


def test_latest_published_older_version_is_used(tmp_path):
    gh, pub, *_ = fixture(tmp_path)
    result = discover_previous_release('owner/releases', '1.3.25', pub, gh=gh)
    assert result['signature_verified'] and result['setup_name'] == 'PackPilot-1.3.24-64bit.exe'
    assert not result['install_authorized'] and not result['publish_authorized']
    assert not result['file_inventory_available']
    assert len([c for c in gh.calls if c[:2] == ('release', 'download')]) == 3
    assert all('private' not in str(c) for c in gh.calls)


def test_sort_and_exclude_drafts_prereleases_and_newer(tmp_path):
    gh, _, *_ = fixture(tmp_path)
    gh.rows = [_release('PackPilot-v1.3.22'), _release('Other-v1.3.23'),
               _release('PackPilot-v1.3.24', True), _release('PackPilot-v1.3.23'),
               _release('PackPilot-v1.3.25'), _release('PackPilot-v1.3.24', prerelease=True)]
    result = published_candidates('owner/releases', '1.3.25', gh=gh)
    assert [r['version'] for r in result] == ['1.3.23', '1.3.22']


@pytest.mark.parametrize('repo', ['../repo', 'one/repo/extra', 'foo;echo bad', 'https://github.com/a/b', ''])
def test_repo_not_used_as_command_injection(repo):
    with pytest.raises(BaselineUnavailable):
        published_candidates(repo, '1.3.25', gh=lambda *a: (_ for _ in ()).throw(AssertionError('called')))


def test_tampered_installer_is_rejected(tmp_path):
    gh, pub, setup, *_ = fixture(tmp_path)
    setup.write_bytes(b'tampered')
    with pytest.raises(BaselineUnavailable):
        discover_previous_release('owner/releases', '1.3.25', pub, gh=gh)


def test_forged_signature_is_rejected(tmp_path):
    gh, pub, _, _, sig = fixture(tmp_path)
    sig.write_text('00' * 64, encoding='ascii')
    with pytest.raises(BaselineUnavailable):
        discover_previous_release('owner/releases', '1.3.25', pub, gh=gh)


def test_detail_must_still_be_published(tmp_path):
    gh, pub, *_ = fixture(tmp_path)
    gh.detail['isDraft'] = True
    with pytest.raises(BaselineUnavailable):
        discover_previous_release('owner/releases', '1.3.25', pub, gh=gh)


def test_missing_asset_rejected(tmp_path):
    gh, pub, *_ = fixture(tmp_path)
    gh.detail['assets'].pop()
    with pytest.raises(BaselineUnavailable):
        discover_previous_release('owner/releases', '1.3.25', pub, gh=gh)


def test_latest_invalid_does_not_fall_back_to_older(tmp_path):
    gh, pub, _, _, sig = fixture(tmp_path)
    gh.rows.append(_release('PackPilot-v1.3.23'))
    sig.write_text('garbage', encoding='ascii')
    with pytest.raises(BaselineUnavailable):
        discover_previous_release('owner/releases', '1.3.25', pub, gh=gh)


def test_no_release_falls_back_to_full_setup(tmp_path):
    gh, pub, *_ = fixture(tmp_path)
    gh.rows = [_release('PackPilot-v1.3.25')]
    with pytest.raises(BaselineUnavailable, match='Tam Setup'):
        discover_previous_release('owner/releases', '1.3.25', pub, gh=gh)
