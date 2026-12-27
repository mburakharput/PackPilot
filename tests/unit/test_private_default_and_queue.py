"""Private-only automatic membership and registry-bound queue execution."""
import subprocess
from pathlib import Path
import pytest
import queue_local_runner as queue
from github_application_registry import sync_discovered
from project_registry import load, save_project


def test_auto_private_only_and_manual_public_retained(tmp_path):
    path = tmp_path / 'projects.json'
    repos = [
        {'name': 'Private', 'repository': 'owner/private', 'private': True},
        {'name': 'Public', 'repository': 'owner/public', 'private': False},
        {'name': 'Unverified', 'repository': 'owner/unverified'},
    ]
    assert [p['repository'] for p in sync_discovered(path, repos)] == ['owner/private']
    save_project(path, {'id': 'manual-public', 'name': 'Public', 'repository': 'owner/public',
                        'source_type': 'github', 'kind': 'windows'})
    assert sync_discovered(path, repos) == []
    assert {p['repository'] for p in load(path)} == {'owner/private', 'owner/public'}


def test_queue_test_command_never_uses_legacy_workflow(monkeypatch):
    project = {'id': 'private', 'name': 'Private', 'repository': 'owner/private',
               'source_type': 'github', 'kind': 'windows', 'enabled': True}
    monkeypatch.setattr(queue, '_registered_project', lambda app: project)
    captured = []
    def fake_run(command, **kwargs):
        captured.append(command)
        return subprocess.CompletedProcess(command, 0, '[1] Kaynakları GitHub’dan al / güncelle', '')
    assert queue.local_callback({'id': '1', 'app': 'private', 'operation': 'source-check'},
                                'source-and-version-check', runner=fake_run) is True
    command = captured[0]
    assert Path(command[2]).name == 'generic_exe.py'
    assert '--inspect-only' in command
    assert 'owner/private' in command
    assert 'workflow.py' not in ' '.join(command)


def test_queue_package_requires_version_publisher_and_evidence(monkeypatch):
    project = {'id': 'private', 'name': 'Private', 'repository': 'owner/private',
               'source_type': 'github', 'kind': 'windows', 'enabled': True}
    monkeypatch.setattr(queue, '_registered_project', lambda app: project)
    with pytest.raises(ValueError, match='sürüm'):
        queue.local_callback({'id': '2', 'app': 'private', 'operation': 'local-test-package'},
                             'source-check-and-local-package', runner=lambda *a, **k: None)
    project.update(version='1.2.3', publisher='Example')
    command = queue._generic_command(project, True)
    assert '--require-test-evidence' in command
    assert '--authorized' in command
    assert '--version' in command and '--publisher' in command


def test_queue_runs_tests_before_pinning_same_github_commit(tmp_path, monkeypatch):
    commit = 'a' * 40
    project = {'id': 'private', 'name': 'Örnek', 'repository': 'owner/private',
               'source_type': 'github', 'kind': 'windows', 'enabled': True,
               'version': '1.2.3', 'publisher': 'Yayıncı'}
    monkeypatch.setattr(queue, '_registered_project', lambda app: project)
    monkeypatch.setattr(queue, 'default_output', lambda app: tmp_path / 'output')
    monkeypatch.setattr(queue, '_verified_output',
                        lambda lines, folder: (folder / 'setup.exe', {'github_commit': commit}))
    commands = []

    def run(command, **kwargs):
        commands.append(command)
        return subprocess.CompletedProcess(command, 0, f'GitHub commit doğrulandı: {commit}\n', '')

    assert queue.local_callback({'id': '1', 'app': 'private', 'operation': 'local-test-package'},
                                'source-check-and-local-package', runner=run)
    assert '--test-only' in commands[0]
    assert '--require-test-evidence' in commands[1]
    assert commands[1][commands[1].index('--expected-commit') + 1] == commit


def test_queue_rejects_changed_registration_without_running_source(monkeypatch):
    project = {'id': 'private', 'name': 'Örnek', 'repository': 'owner/new',
               'source_type': 'github', 'kind': 'windows', 'enabled': True}
    monkeypatch.setattr(queue, '_registered_project', lambda app: project)
    with pytest.raises(ValueError, match='kaynak değişti'):
        queue.local_callback({'id': '1', 'app': 'private', 'operation': 'source-check',
                              'source': {'kind': 'github', 'location': 'owner/old'}},
                             'source-and-version-check', runner=lambda *a, **k: pytest.fail('wrong source'))


def test_queue_exit_130_records_cancellation(tmp_path, monkeypatch):
    from common_operation_queue import OperationQueue

    project = {'id': 'private', 'name': 'Örnek', 'repository': 'owner/demo',
               'source_type': 'github', 'kind': 'windows', 'enabled': True}
    monkeypatch.setattr(queue, '_registered_project', lambda app: project)
    jobs = OperationQueue(tmp_path / 'queue.json')
    jobs.submit('private', 'source-check', ['source-and-version-check'])
    jobs.run_next({'source-check': lambda job, stage: queue.local_callback(
        job, stage, runner=lambda command, **_: subprocess.CompletedProcess(command, 130, '', ''))})
    assert jobs.list()[0]['status'] == 'cancelled'
