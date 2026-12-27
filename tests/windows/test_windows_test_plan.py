import json
import pytest
from tests.windows.test_windows_test_executor import fixture
from windows_test_plan import load_plan


def test_load_plan_valid(tmp_path):
    artifact, receipt, steps = fixture(tmp_path)
    plan = tmp_path / 'plan.json'
    plan.write_text(json.dumps({'schema': 1, 'kind': 'windows_test_command_plan', 'app': receipt['app'], 'version': receipt['version'], 'artifact_sha256': receipt['sha256'], 'steps': steps}))
    assert load_plan(plan, artifact, receipt)[0]['check'] == 'install'


def test_load_plan_wrong_package(tmp_path):
    artifact, receipt, steps = fixture(tmp_path)
    plan = tmp_path / 'plan.json'
    plan.write_text(json.dumps({'schema': 1, 'kind': 'windows_test_command_plan', 'app': receipt['app'], 'version': receipt['version'], 'artifact_sha256': 'wrong', 'steps': steps}))
    with pytest.raises(ValueError, match='eşleşmiyor'):
        load_plan(plan, artifact, receipt)


def test_load_plan_unknown_format(tmp_path):
    artifact, receipt, steps = fixture(tmp_path)
    plan = tmp_path / 'plan.json'
    plan.write_text(json.dumps({'schema': 1, 'kind': 'other', 'steps': steps}))
    with pytest.raises(ValueError, match='biçimi'):
        load_plan(plan, artifact, receipt)
