from pathlib import Path
from types import SimpleNamespace
import pytest
from runner_registration import registration_readiness
from github_sync import REPOSITORIES

APP = 'gh-test-owner-test-app'


def test_ready(tmp_path):
    (tmp_path/'config.cmd').write_text('')
    (tmp_path/'run.cmd').write_text('')
    calls = []
    def run(cmd, **kwargs):
        calls.append(cmd)
        return SimpleNamespace(returncode=0, stdout=__import__('json').dumps({'full_name': REPOSITORIES[APP], 'private': True, 'admin': True}))
    result = registration_readiness(APP, tmp_path, system='Windows', machine='AMD64', command=run)
    assert result['ready'] and not result['registered']
    assert not result['workflow_dispatched']
    assert calls[0] == ['gh', 'auth', 'status']
    assert calls[1][:3] == ['gh', 'api', f'repos/{REPOSITORIES[APP]}']


def test_reject_non_windows(tmp_path):
    with pytest.raises(RuntimeError, match='Windows'):
        registration_readiness(APP, tmp_path, system='Linux', machine='x86_64')


def test_reject_existing_runner(tmp_path):
    for name in ('config.cmd', 'run.cmd', '.runner'):
        (tmp_path/name).touch()
    with pytest.raises(RuntimeError, match='zaten kayıtlı'):
        registration_readiness(APP, tmp_path, system='Windows', machine='AMD64')


def test_reject_missing_files(tmp_path):
    with pytest.raises(RuntimeError, match='eksik'):
        registration_readiness(APP, tmp_path, system='Windows', machine='AMD64')


def test_reject_auth_and_hide_output(tmp_path):
    (tmp_path/'config.cmd').touch()
    (tmp_path/'run.cmd').touch()
    def run(cmd, **kwargs):
        return SimpleNamespace(returncode=1, stderr='secret-private-token')
    with pytest.raises(RuntimeError) as err:
        registration_readiness(APP, tmp_path, system='Windows', machine='AMD64', command=run)
    assert 'secret-private-token' not in str(err.value)


def test_reject_unknown(tmp_path):
    with pytest.raises(ValueError):
        registration_readiness('unknown', tmp_path)


@pytest.mark.parametrize('info', [
    {'full_name': 'test-owner/test-app', 'private': False, 'admin': True},
    {'full_name': 'test-owner/test-app', 'private': True, 'admin': False},
    {'full_name': 'somebody/other', 'private': True, 'admin': True},
])
def test_reject_unauthorized_repository(tmp_path, info):
    import json
    (tmp_path/'config.cmd').touch()
    (tmp_path/'run.cmd').touch()
    def run(cmd, **kwargs):
        if cmd[:3] == ['gh', 'auth', 'status']:
            return SimpleNamespace(returncode=0)
        return SimpleNamespace(returncode=0, stdout=json.dumps(info))
    with pytest.raises(RuntimeError, match='yönetici izni'):
        registration_readiness(APP, tmp_path, system='Windows', machine='AMD64', command=run)


def test_reject_unreadable_permission_response(tmp_path):
    (tmp_path/'config.cmd').touch()
    (tmp_path/'run.cmd').touch()
    def run(cmd, **kwargs):
        return SimpleNamespace(returncode=0, stdout='not-json')
    with pytest.raises(RuntimeError, match='yanıtı geçersiz'):
        registration_readiness(APP, tmp_path, system='Windows', machine='AMD64', command=run)


@pytest.fixture(autouse=True)
def example_repository(monkeypatch):
    monkeypatch.setitem(REPOSITORIES, APP, 'test-owner/test-app')
