import json
from pathlib import Path
from types import SimpleNamespace
import pytest
pytestmark = pytest.mark.usefixtures("registered_test_apps")
from project_registry import save_project, load, remove_project
from workflow_progress import Progress
from operation_feedback import Feedback
from version_suggestion import suggest
from common_release_final import publish
from common_local_build import execute
from windows_install_test_session import prepare
from release_flow import stages


def project():
    return {'id': 'new-app', 'name': 'New App', 'repository': 'owner/new-app', 'kind': 'windows'}


def test_project_roundtrip_and_remove_keeps_unrelated_files(tmp_path):
    path = tmp_path / 'projects.json'
    sentinel = tmp_path / 'repository.txt'
    sentinel.write_text('keep')
    save_project(path, project())
    assert load(path)[0]['id'] == 'new-app'
    remove_project(path, 'new-app')
    assert load(path) == [] and sentinel.read_text() == 'keep'


def test_project_duplicate_and_builtin_are_rejected(tmp_path):
    path = tmp_path / 'projects.json'
    save_project(path, project())
    with pytest.raises(ValueError):
        save_project(path, project())
    with pytest.raises(ValueError):
        save_project(path, {**project(), 'id': 'rundows'})


@pytest.mark.parametrize('entry', ['../build.py', '/build.py', 'C:/build.py', 'a\\build.py', 'a/../build.py'])
def test_recipe_escape_rejected(tmp_path, entry):
    with pytest.raises(ValueError):
        save_project(tmp_path / 'projects.json', {**project(), 'recipe': {'engine': 'python', 'entry': entry}})


def test_saving_recipe_never_enables_execution(tmp_path):
    path = tmp_path / 'projects.json'
    save_project(path, {**project(), 'recipe': {'engine': 'python', 'entry': 'build.py'}, 'recipe_verified': True})
    assert load(path)[0]['recipe_verified'] is False


def test_progress_restart_invalidates_downstream(tmp_path):
    path = tmp_path / 'progress.json'
    p = Progress(path, 'rundows', 'windows')
    p.start('source'); p.finish('source', True, {'commit': 'a' * 40})
    p.start('test'); p.finish('test', True, {'report': 'hash'})
    restored = Progress(path, 'rundows', 'windows')
    restored.start('source'); restored.finish('source', False)
    assert 'test' not in restored.data['steps']
    with pytest.raises(ValueError):
        restored.start('build')


@pytest.mark.parametrize('step', ['publish', 'remote_verify', 'cleanup'])
def test_generic_progress_cannot_authorize_release(tmp_path, step):
    with pytest.raises(ValueError):
        Progress(tmp_path / 'p.json', 'rundows', 'windows').start(step)


def test_feedback_excludes_concurrent_and_false_publication(tmp_path):
    f = Feedback(tmp_path / 'operations.json')
    f.start('a', 'test')
    with pytest.raises(ValueError):
        f.start('b', 'build')
    f.finish('a', 0)
    assert f.data['a']['published'] is False


def test_version_suggestion_ignores_other_apps_and_prereleases():
    entries = [{'tag_name': 'RunDows-v0.9.32', 'draft': False, 'prerelease': False},
               {'tag_name': 'RunDows-v9.0.0', 'draft': True}, {'tag_name': 'Mizansen-v99.0.0'},
               {'tag_name': 'RunDows-v1.0.0-rc1'}]
    assert suggest('rundows', api=lambda *args: json.dumps(entries)) == '0.9.33'


def test_build_refuses_without_execution_authority():
    called = []
    with pytest.raises(ValueError):
        execute('.', 'rundows', '1.0.0', '.', runner=lambda *a, **k: called.append(a))
    assert not called


def test_extension_flow_has_no_windows_sign_or_release():
    assert 'sign' not in stages('extension') and 'publish' not in stages('extension')


def test_project_logo_roundtrip_is_preserved(tmp_path):
    path = tmp_path / 'projects.json'
    save_project(path, {**project(), 'logo': str(tmp_path / 'logo.png')})
    assert load(path)[0]['logo'].endswith('logo.png')
