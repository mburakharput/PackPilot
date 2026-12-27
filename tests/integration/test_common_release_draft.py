import json
import hashlib
import shutil
import subprocess
from unittest.mock import patch
from pathlib import Path

import pytest

import common_release_draft


def _not_found(*args):
    raise subprocess.CalledProcessError(1, args, stderr='gh: Not Found (HTTP 404)')


def _plan():
    return {
        'app': 'rundows',
        'version': '1.2.3',
        'repository': 'mburakharput/example',
        'tag': 'RunDows-v1.2.3',
        'source_repository': 'mburakharput/example-source',
        'source_commit': 'a' * 40,
        'receipt': {'kind': 'windows'},
        'files': [],
    }


def _verified_create(data, api):
    with patch.object(common_release_draft, 'recheck'), \
            patch.object(common_release_draft, 'review'), \
            patch.object(common_release_draft, 'require_public_target'), \
            patch.object(common_release_draft, 'require_plan_newer'):
        return common_release_draft.create(data, 'trusted-key', authorized=True, api=api)


def test_existing_verified_draft_is_reused_without_mutation():
    calls = []
    data = _plan()

    def api(*args):
        calls.append(args)
        if args[0] == 'api':
            if args[1] == 'user':
                return json.dumps({'login': 'release-owner'})
            return json.dumps({'tag_name': data['tag'], 'draft': True,
                               'prerelease': False, 'author': {'login': 'release-owner'},
                               'assets': []})
        pytest.fail('A verified existing draft must not be mutated')

    with patch.object(common_release_draft, 'verify', return_value={'verified': True}) as verify:
        result = _verified_create(data, api)
    assert result == {'verified': True}
    verify.assert_called_once_with(data, draft=True, api=api)
    assert len(calls) == 2


def test_published_release_with_same_tag_blocks_before_mutation():
    data = _plan()

    def api(*args):
        if args[0] == 'api':
            return json.dumps({'tag_name': data['tag'], 'draft': False,
                               'prerelease': False, 'assets': []})
        pytest.fail('A published tag must never be mutated')

    with pytest.raises(ValueError, match='üzerine yazma engellendi'):
        _verified_create(data, api)


def test_existing_git_tag_blocks_new_release_creation():
    data = _plan()
    mutations = []

    def api(*args):
        if args[0] == 'api' and '/releases/tags/' in args[1]:
            return _not_found(*args)
        if args[0] == 'api':
            return json.dumps({'ref': 'refs/tags/' + data['tag']})
        mutations.append(args)
        pytest.fail('A conflicting Git tag must block release creation')

    with pytest.raises(ValueError, match='etiketi zaten var'):
        _verified_create(data, api)
    assert not mutations


def test_unverifiable_remote_status_fails_closed():
    data = _plan()

    def api(*args):
        raise subprocess.CalledProcessError(1, args, stderr='HTTP 403: Forbidden')

    with pytest.raises(ValueError, match='durumu doğrulanamadı'):
        _verified_create(data, api)


def test_version_number_404_does_not_turn_http_403_into_not_found():
    data = _plan()
    data['tag'] = 'Example-v1.2.404'

    def api(*args):
        raise subprocess.CalledProcessError(
            1, args, stderr='HTTP 403: Forbidden for tag Example-v1.2.404')

    with pytest.raises(ValueError, match='durumu doğrulanamadı'):
        _verified_create(data, api)


def test_partial_draft_upload_resumes_only_missing_files(tmp_path):
    existing = tmp_path / 'installer.exe'
    missing = tmp_path / 'manifest.json'
    existing.write_bytes(b'verified installer')
    missing.write_text('{"version":"1.2.3"}')
    data = _plan()
    data['files'] = [
        {'name': existing.name, 'path': str(existing), 'size': existing.stat().st_size,
         'sha256': hashlib.sha256(existing.read_bytes()).hexdigest()},
        {'name': missing.name, 'path': str(missing), 'size': missing.stat().st_size,
         'sha256': hashlib.sha256(missing.read_bytes()).hexdigest()},
    ]
    uploaded = []

    def api(*args):
        if args[0] == 'api':
            if args[1] == 'user':
                return json.dumps({'login': 'release-owner'})
            return json.dumps({'tag_name': data['tag'], 'draft': True,
                               'prerelease': False, 'author': {'login': 'release-owner'},
                               'assets': [{'name': existing.name, 'size': existing.stat().st_size}]})
        if args[:2] == ('release', 'download'):
            directory = Path(args[args.index('--dir') + 1])
            shutil.copyfile(existing, directory / existing.name)
            return ''
        if args[:2] == ('release', 'upload'):
            uploaded.extend(args[args.index('--repo') + 2:])
            return ''
        pytest.fail('Unexpected GitHub operation')

    with patch.object(common_release_draft, 'verify', return_value={'verified': True}):
        result = _verified_create(data, api)
    assert result == {'verified': True}
    assert uploaded == [str(missing)]


def test_partial_draft_with_wrong_existing_bytes_is_not_modified(tmp_path):
    expected = tmp_path / 'installer.exe'
    expected.write_bytes(b'expected')
    data = _plan()
    data['files'] = [{'name': expected.name, 'path': str(expected), 'size': expected.stat().st_size,
                      'sha256': hashlib.sha256(expected.read_bytes()).hexdigest()}]
    mutations = []

    def api(*args):
        if args[0] == 'api':
            if args[1] == 'user':
                return json.dumps({'login': 'release-owner'})
            return json.dumps({'tag_name': data['tag'], 'draft': True,
                               'prerelease': False, 'author': {'login': 'release-owner'},
                               'assets': [{'name': expected.name, 'size': expected.stat().st_size}]})
        if args[:2] == ('release', 'download'):
            directory = Path(args[args.index('--dir') + 1])
            (directory / expected.name).write_bytes(b'tampered')
            return ''
        mutations.append(args)
        pytest.fail('Incorrect existing bytes must never be overwritten')

    with pytest.raises(ValueError, match='taslak dosyası planla uyuşmuyor'):
        _verified_create(data, api)
    assert not mutations


def test_existing_draft_from_another_account_is_not_resumed():
    data = _plan()
    mutations = []

    def api(*args):
        if args[:2] == ('api', 'user'):
            return json.dumps({'login': 'current-user'})
        if args[0] == 'api':
            return json.dumps({'tag_name': data['tag'], 'draft': True,
                               'prerelease': False, 'author': {'login': 'other-user'},
                               'assets': [{'name': 'old.exe'}]})
        mutations.append(args)
        pytest.fail('A draft without matching owner evidence must not be resumed')

    with pytest.raises(ValueError, match='bu oturumun hesabına ait değil'):
        _verified_create(data, api)
    assert not mutations
