from tests.helpers.paths import contract_anchor
from ui_contract_sources import read_window_sources
from types import SimpleNamespace
import subprocess
import pytest
from github_account import connection_status, start_browser_login, GitHubAccountError


def test_missing_cli():
    assert not connection_status(locate=lambda _: None)['connected']


def test_authenticated():
    def run(args, **kwargs):
        assert args[1:] == ['api', 'user', '--jq', '.login']
        return SimpleNamespace(returncode=0, stdout='sample-user\n')
    assert connection_status(locate=lambda _: 'gh', execute=run)['account'] == 'sample-user'


def test_auth_failure_does_not_expose_cli_stderr():
    result = connection_status(locate=lambda _: 'gh', execute=lambda *a, **k:
                               SimpleNamespace(returncode=1, stdout='', stderr='secret token'))
    assert not result['connected']
    assert 'secret' not in result['message']


def test_invalid_account_is_rejected():
    assert not connection_status(locate=lambda _: 'gh', execute=lambda *a, **k:
                SimpleNamespace(returncode=0, stdout='name\nTOKEN=abc'))['connected']


def test_browser_login_uses_external_interactive_console():
    called = {}
    def spawn(args, **kwargs):
        called['args'], called['kwargs'] = args, kwargs
        return 12
    assert start_browser_login(locate=lambda _: 'gh.exe', popen=spawn, platform='win32') == 12
    assert called['args'][-1] == '--web'
    assert called['kwargs']['creationflags'] == getattr(subprocess, 'CREATE_NEW_CONSOLE', 0x00000010)


def test_no_cli_cannot_login():
    with pytest.raises(GitHubAccountError):
        start_browser_login(locate=lambda _: None, platform='win32')


def test_gui_has_github_account_controls():
    source = read_window_sources(contract_anchor(__file__))
    assert 'GitHub’a bağlan' in source
    assert 'Bağlantıyı kontrol et' in source
    assert 'self.github_status.setText(' in source
