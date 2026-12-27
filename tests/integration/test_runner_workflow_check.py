import json
from types import SimpleNamespace
import pytest
pytestmark = pytest.mark.usefixtures("registered_test_apps")
from runner_workflow_check import workflow_readiness


def test_online_idle_runner_is_only_readiness_not_dispatch(registered_test_apps):
    calls = []
    def fake(cmd, **kwargs):
        calls.append(cmd)
        return SimpleNamespace(returncode=0, stdout=json.dumps({'runners': [
            {'name': 'private-runner', 'status': 'online', 'busy': False,
             'labels': [{'name': n} for n in ('self-hosted', 'Windows', 'X64')]}]}))
    result = workflow_readiness('rundows', call=fake)
    assert result['runner_ready'] and not result['can_dispatch']
    assert calls == [['gh', 'api', '--method', 'GET', f"repos/{registered_test_apps['rundows']}/actions/runners"]]


def test_busy_runner_not_ready():
    def fake(cmd, **kwargs):
        return SimpleNamespace(returncode=0, stdout=json.dumps({'runners': [
            {'name': 'runner', 'status': 'online', 'busy': True,
             'labels': [{'name': n} for n in ('self-hosted', 'Windows', 'X64')]}]}))
    assert not workflow_readiness('mizansen', call=fake)['runner_ready']


def test_unknown_repo_rejected_without_call():
    with pytest.raises(ValueError):
        workflow_readiness('fake', call=lambda *a, **k: pytest.fail('called'))


def test_github_errors_redacted():
    def fake(cmd, **kwargs):
        return SimpleNamespace(returncode=1, stdout='TOKEN=secret', stderr='secret')
    with pytest.raises(RuntimeError) as e:
        workflow_readiness('izrota', call=fake)
    assert 'secret' not in str(e.value)
