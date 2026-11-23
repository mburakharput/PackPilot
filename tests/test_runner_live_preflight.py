import base64
import json
from types import SimpleNamespace
from unittest.mock import Mock
import pytest
from github_sync import REPOSITORIES
from runner_live_preflight import live_preflight

APP = 'gh-test-owner-test-app'
REPO = 'test-owner/test-app'
SHA = 'a' * 40
WORKFLOW = '''on: workflow_dispatch
permissions:
  contents: read
jobs:
  package:
    runs-on: [self-hosted, Windows, X64, paketleme-merkezi]
    steps:
      - run: echo ok
'''

def response(data, code=0):
    return SimpleNamespace(stdout=json.dumps(data), returncode=code)

def mock_calls(*, workflow=WORKFLOW, runner=True, private=True, admin=True, sha=SHA):
    payloads = [
        {'full_name': REPO, 'private': private, 'permissions': {'admin': admin}},
        {'sha': sha},
        {'encoding': 'base64', 'content': base64.b64encode(workflow.encode()).decode()},
        {'runners': ([{'id': 9, 'status': 'online', 'busy': False,
            'labels': [{'name': k} for k in ('self-hosted','Windows','X64','paketleme-merkezi')]}] if runner else [])},
    ]
    return Mock(side_effect=[response(p) for p in payloads])

def test_good_read_only():
    call = mock_calls()
    result = live_preflight(APP, SHA, call=call)
    assert result['live_github_checked'] and result['dispatched'] is False
    assert all('--method' in c.args[0] and 'GET' in c.args[0] for c in call.call_args_list)
    assert f'ref={SHA}' in call.call_args_list[2].args[0][-1]

def test_wrong_commit():
    with pytest.raises(RuntimeError): live_preflight(APP, SHA, call=mock_calls(sha='b'*40))

def test_public_repo():
    with pytest.raises(RuntimeError): live_preflight(APP, SHA, call=mock_calls(private=False))

def test_missing_admin():
    with pytest.raises(RuntimeError): live_preflight(APP, SHA, call=mock_calls(admin=False))

def test_no_runner():
    with pytest.raises(RuntimeError): live_preflight(APP, SHA, call=mock_calls(runner=False))

def test_push_workflow_rejected():
    with pytest.raises(ValueError): live_preflight(APP, SHA, call=mock_calls(workflow=WORKFLOW.replace('workflow_dispatch','push')))

def test_bad_sha_and_filename_never_call():
    call = Mock()
    with pytest.raises(ValueError): live_preflight(APP, 'wrong', call=call)
    with pytest.raises(ValueError): live_preflight(APP, SHA, '../evil.yml', call=call)
    call.assert_not_called()


@pytest.fixture(autouse=True)
def example_repository(monkeypatch):
    monkeypatch.setitem(REPOSITORIES, APP, 'test-owner/test-app')
