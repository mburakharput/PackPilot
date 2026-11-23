import json
from types import SimpleNamespace
import pytest
pytestmark = pytest.mark.usefixtures("registered_test_apps")
from runner_status import parse_runners, runner_status


def test_only_correct_runner_labels():
    result = parse_runners({'runners': [
        {'name': 'safe', 'status': 'online', 'busy': False, 'labels': [{'name': n} for n in ('self-hosted','Windows','X64')]},
        {'name': 'linux', 'status': 'online', 'labels': [{'name': 'self-hosted'}, {'name':'Linux'}]}
    ]})
    assert len(result) == 1 and result[0]['name'] == 'safe'


def test_runner_read_only_call(registered_test_apps):
    commands = []
    def fake(argv, **kwargs):
        commands.append(argv)
        return SimpleNamespace(returncode=0, stdout=json.dumps({'runners':[]}), stderr='')
    assert 'bulunamadı' in runner_status('mizansen', fake)
    assert commands == [['gh','api','--method','GET',f"repos/{registered_test_apps['mizansen']}/actions/runners",'--paginate']]


def test_unknown_project_rejected():
    with pytest.raises(ValueError):
        runner_status('not-a-project')


def test_invalid_payload_rejected():
    with pytest.raises(ValueError):
        parse_runners({'runners': 'bad'})


def test_no_secret_error_leak():
    def fake(argv, **kwargs):
        return SimpleNamespace(returncode=1, stdout='', stderr='token=SECRET')
    with pytest.raises(RuntimeError) as err:
        runner_status('rundows', fake)
    assert 'SECRET' not in str(err.value)
