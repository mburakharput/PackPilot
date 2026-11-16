import json
import pytest
from live_project_input import wait_for_config


def test_wait_resumes_same_process_without_restarting_source(tmp_path):
    response = tmp_path/'response.json'
    config = tmp_path/'.env.local'
    config.write_text('NEXT_PUBLIC_URL=https://example.invalid\n')
    checks = []
    def tick(_):
        response.write_text(json.dumps({'path': str(config)}))
    selected = wait_for_config(response, ('NEXT_PUBLIC_URL',), lambda: checks.append(True), sleep=tick)
    assert selected == config
    assert len(checks) == 2
    assert not response.exists()


def test_wait_honors_cancel_without_a_response(tmp_path):
    def cancel():
        raise InterruptedError('cancelled')
    with pytest.raises(InterruptedError):
        wait_for_config(tmp_path/'response.json', (), cancel)


def test_invalid_config_is_not_accepted(tmp_path):
    config = tmp_path/'.env.local'
    config.write_text('UNRELATED=abc\n')
    response = tmp_path/'response.json'
    response.write_text(json.dumps({'path': str(config)}))
    with pytest.raises(ValueError, match='eksik'):
        wait_for_config(response, ('NEXT_PUBLIC_URL',), lambda: None)
