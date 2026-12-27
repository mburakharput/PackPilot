from tests.helpers.paths import contract_anchor
from ui_contract_sources import read_window_sources
import subprocess
from types import SimpleNamespace
import pytest
from github_device_login import (begin_device_login, await_device_login, register_with_cli,
                                 DeviceLoginError, DEVICE_ENDPOINT, TOKEN_ENDPOINT)


def session_response():
    return {'user_code': 'ABCD-1234', 'verification_uri': 'https://github.com/login/device',
            'device_code': 'verylongdevicecode', 'interval': 5, 'expires_in': 900}


def test_begin_device_code_requires_client_id_and_fixed_github_url():
    with pytest.raises(DeviceLoginError):
        begin_device_login('bad id')
    session = begin_device_login('Iv1_abcdefgh', request=lambda url, fields: session_response())
    assert session['code'] == 'ABCD-1234'
    assert session['uri'] == 'https://github.com/login/device'


def test_reject_redirect_to_untrusted_domain():
    with pytest.raises(DeviceLoginError):
        begin_device_login('Iv1_abcdefgh', request=lambda u, f: {**session_response(),
                           'verification_uri': 'https://attacker.example/device'})


def test_device_wait_then_login_success():
    count = []
    def request(url, fields):
        assert url == TOKEN_ENDPOINT
        count.append(1)
        return {'error': 'authorization_pending'} if len(count) == 1 else {'access_token': 'token_long_enough_123456'}
    session = begin_device_login('Iv1_abcdefgh', request=lambda u, f: session_response())
    assert await_device_login(session, request=request, pause=lambda n: None,
                              now=lambda: 0) == 'token_long_enough_123456'


def test_denied_cannot_return_token():
    session = begin_device_login('Iv1_abcdefgh', request=lambda u, f: session_response())
    with pytest.raises(DeviceLoginError):
        await_device_login(session, request=lambda u, f: {'error': 'access_denied'},
                           pause=lambda n: None, now=lambda: 0)


def test_cli_uses_stdin_not_argv_for_token():
    def execute(args, **kwargs):
        assert 'token_secret_123456' not in ' '.join(args)
        assert kwargs['input'] == 'token_secret_123456\n'
        assert '--with-token' in args
        return SimpleNamespace(returncode=0)
    assert register_with_cli('token_secret_123456', locate=lambda _: 'gh.exe', execute=execute)


def test_gui_no_longer_opens_new_terminal():
    from pathlib import Path
    content = read_window_sources(contract_anchor(__file__))
    assert 'start_browser_login()' not in content
    assert 'webbrowser.open(url)' in content
    assert 'GitHubLoginWorker' in content
