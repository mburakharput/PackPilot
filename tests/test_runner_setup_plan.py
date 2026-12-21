import pytest
pytestmark = pytest.mark.usefixtures("registered_test_apps")
from runner_setup_plan import make_plan, RUNNER_LABELS


def test_plan_is_safe_and_read_only(registered_test_apps):
    result = make_plan('rundows', os_name='Windows', architecture='AMD64')
    assert result['supported_host']
    assert result['repository'] == registered_test_apps['rundows']
    assert result['registration_url'].startswith('https://github.com/')
    assert result['labels'] == list(RUNNER_LABELS)
    assert not any(result[x] for x in ('automatic_registration', 'workflow_dispatch', 'release_publish'))


def test_unsupported_host_is_flagged():
    assert not make_plan('rundows', os_name='Linux', architecture='x86_64')['supported_host']


def test_unknown_app_fails_closed():
    with pytest.raises(ValueError):
        make_plan('something-else', os_name='Windows', architecture='AMD64')


def test_every_repo_has_safe_registration_link():
    from github_sync import REPOSITORIES
    for app in REPOSITORIES:
        result = make_plan(app, os_name='Windows', architecture='AMD64')
        assert result['registration_url'].endswith('/settings/actions/runners/new')
        assert result['repository'] == REPOSITORIES[app]


def test_ui_is_connected():
    from pathlib import Path
    ui = (Path(__file__).resolve().parents[1] / 'main.py').read_text(encoding='utf-8')
    controls = (Path(__file__).resolve().parents[1] / 'src/ui/source_tool_controls.py').read_text(encoding='utf-8')
    assert 'Çalıştırıcı kurulum rehberi' in controls
    assert 'def _runner_setup_plan(self):' in ui
    assert 'runner_setup_plan.py' in ui
