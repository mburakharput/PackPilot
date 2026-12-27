import hashlib
from types import SimpleNamespace
import pytest
from windows_test_assertions import validate_assertions, snapshot, evaluate
from tests.windows.test_windows_test_executor import fixture
from windows_test_executor import execute


def test_change_detected(tmp_path):
    target = tmp_path/'data.bin'
    target.write_bytes(b'original')
    rules = validate_assertions([{'kind':'unchanged','path':str(target)}])
    before = snapshot(rules)
    target.write_bytes(b'changed')
    assert not evaluate(rules,before)[0]['passed']


def test_expected_hash_and_size(tmp_path):
    target = tmp_path/'installer.exe'
    target.write_bytes(b'MZ hello')
    rules = validate_assertions([{'kind':'sha256','path':str(target),'value':hashlib.sha256(target.read_bytes()).hexdigest()},
                                 {'kind':'min_size','path':str(target),'value':7}])
    assert all(i['passed'] for i in evaluate(rules,{}))


def test_rejects_unsafe_rules(tmp_path):
    with pytest.raises(ValueError):
        validate_assertions([{'kind':'exists','path':'relative.exe'}])
    with pytest.raises(ValueError):
        validate_assertions([{'kind':'sha256','path':str(tmp_path/'x'),'value':'invalid'}])


def test_command_success_does_not_hide_failed_assertion(tmp_path):
    artifact, receipt, steps = fixture(tmp_path)
    steps[0]['assertions'] = [{'kind':'exists','path':str(tmp_path/'not-created.exe')}]
    result = execute(artifact, receipt, steps, tmp_path/'log.json', confirmed=True, platform='win32',
                     runner=lambda *a,**k:SimpleNamespace(returncode=0,stdout='',stderr=''))
    assert result['checks']['install']['status'] == 'observations_failed'
    assert not result['checks']['install']['observations'][0]['passed']
    assert not result['publish_allowed']


def test_command_passed_with_observation(tmp_path):
    artifact, receipt, steps = fixture(tmp_path)
    target = tmp_path/'installed.exe'
    steps[0]['assertions'] = [{'kind':'exists','path':str(target)}]
    def fake(*args,**kwargs):
        target.write_bytes(b'ok')
        return SimpleNamespace(returncode=0,stdout='',stderr='')
    result = execute(artifact, receipt, steps, tmp_path/'log.json', confirmed=True,platform='win32',runner=fake)
    assert result['checks']['install']['status']=='observations_passed'
    assert result['independently_verified'] is False
