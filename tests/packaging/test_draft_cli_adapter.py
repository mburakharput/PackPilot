import json
import subprocess
from types import SimpleNamespace
import pytest
import release_remote_integrity as remote


def test_draft_lookup_uses_cli_pending_tag_support(monkeypatch):
    calls = []
    def run(command, **kwargs):
        calls.append(command)
        return SimpleNamespace(stdout=json.dumps({'tagName': 'app-v1', 'isDraft': True,
            'isPrerelease': True, 'databaseId': 42, 'assets': [{'name': 'package.zip'}],
            'author': {'login': 'owner'}, 'url': 'https://github.com/owner/repo/releases/tag/app-v1'}))
    monkeypatch.setattr(remote.subprocess, 'run', run)
    result = json.loads(remote.gh('api', 'repos/owner/repo/releases/tags/app-v1'))
    assert calls[0][:4] == ['gh', 'release', 'view', 'app-v1']
    assert result['draft'] and result['id'] == 42
    assert result['assets'][0]['name'] == 'package.zip'


def test_missing_release_requires_confirmed_repo_access(monkeypatch):
    calls = []
    def run(command, **kwargs):
        calls.append(command)
        if command[1] == 'release':
            raise subprocess.CalledProcessError(1, command, stderr='release not found')
        return SimpleNamespace(stdout='{"id":123}')
    monkeypatch.setattr(remote.subprocess, 'run', run)
    with pytest.raises(subprocess.CalledProcessError) as caught:
        remote.gh('api', 'repos/owner/repo/releases/tags/app-v1')
    assert '404' in caught.value.stderr
    assert calls[-1] == ['gh', 'api', 'repos/owner/repo']


def test_auth_error_is_never_converted_to_missing_release(monkeypatch):
    def run(command, **kwargs):
        raise subprocess.CalledProcessError(1, command, stderr='HTTP 401 Bad credentials')
    monkeypatch.setattr(remote.subprocess, 'run', run)
    with pytest.raises(subprocess.CalledProcessError) as caught:
        remote.gh('api', 'repos/owner/repo/releases/tags/app-v1')
    assert '401' in caught.value.stderr and '404' not in caught.value.stderr
