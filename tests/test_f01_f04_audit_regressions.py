import io
import json
import os
import shutil
import subprocess
import threading
import time
import zipfile
from pathlib import Path
from types import SimpleNamespace

import pytest

import local_github_pr as pr
import packaging_test_progress as progress
import path_safety
from worker_output_batch import BoundedLineQueue
from source_limits import (MAX_FILES, MAX_TOTAL_BYTES, validate_source_size)


def test_folder_upload_rejects_sensitive_relative_components(tmp_path):
    root = tmp_path / 'source'
    secret = root / 'docs' / '.AWS' / 'config'
    secret.parent.mkdir(parents=True)
    secret.write_text('opaque')
    with pytest.raises(ValueError, match='Hassas'):
        pr.check_upload_safety([secret], root=root)


@pytest.mark.parametrize('member', [
    '.aws/credentials', 'nested/.ssh/id_ed25519', 'x/.ＧＮＵＰＧ/key',
    'folder/credentials/token.json', 'keys/private.PFX',
])
def test_archive_upload_rejects_sensitive_unicode_and_nested_paths(member):
    payload = io.BytesIO()
    with zipfile.ZipFile(payload, 'w') as archive:
        archive.writestr(member, 'opaque')
    with zipfile.ZipFile(io.BytesIO(payload.getvalue())) as archive:
        with pytest.raises(ValueError, match='hassas'):
            pr.scan_archive(archive, archive.infolist())


def test_nested_zip_is_scanned_for_sensitive_paths():
    inner = io.BytesIO()
    with zipfile.ZipFile(inner, 'w') as archive:
        archive.writestr('wrapper/.ssh/id_rsa', 'opaque')
    outer = io.BytesIO()
    with zipfile.ZipFile(outer, 'w') as archive:
        archive.writestr('bundle/inner.zip', inner.getvalue())
    with zipfile.ZipFile(io.BytesIO(outer.getvalue())) as archive:
        with pytest.raises(ValueError, match='gönderim engellendi'):
            pr.scan_archive(archive, archive.infolist())


def test_archive_link_entry_is_rejected():
    stream = io.BytesIO()
    entry = zipfile.ZipInfo('link/secret.txt')
    entry.create_system = 3
    entry.external_attr = (0o120777 << 16)
    with zipfile.ZipFile(stream, 'w') as archive:
        archive.writestr(entry, 'opaque')
    with zipfile.ZipFile(io.BytesIO(stream.getvalue())) as archive:
        with pytest.raises(ValueError, match='bağlantı'):
            pr.scan_archive(archive, archive.infolist())


def test_reparse_point_on_ancestor_is_rejected(tmp_path, monkeypatch):
    root = tmp_path / 'linked' / 'source'
    root.mkdir(parents=True)
    actual = path_safety.has_reparse_or_link
    monkeypatch.setattr(path_safety, 'has_reparse_or_link',
                        lambda item: Path(item).name == 'linked' or actual(item))
    with pytest.raises(ValueError, match='Bağlantılı'):
        pr._reject_linked_path(root, Path('nested/file.txt'))


@pytest.mark.skipif(os.name != 'nt' or not shutil.which('powershell.exe'),
                    reason='Gerçek NTFS junction testi Windows PowerShell gerektirir')
def test_real_ntfs_junction_is_rejected_by_all_source_readers(tmp_path):
    target = tmp_path / 'real-source'
    target.mkdir()
    (target / 'pyproject.toml').write_text('[project]\nname="junction-test"', encoding='utf-8')
    junction = tmp_path / 'source-junction'
    env = dict(os.environ, PACKPILOT_JUNCTION=str(junction),
               PACKPILOT_TARGET=str(target))
    create = ("New-Item -ItemType Junction -Path $env:PACKPILOT_JUNCTION "
              "-Target $env:PACKPILOT_TARGET | Out-Null")
    create_result = subprocess.run(
        ['powershell.exe', '-NoProfile', '-NonInteractive', '-Command', create],
        capture_output=True, text=True, encoding='utf-8', errors='replace', env=env)
    if create_result.returncode and 'newitemcreateioerror' in (create_result.stderr or '').casefold():
        pytest.skip('Real NTFS junction creation was denied by the workspace environment')
    assert create_result.returncode == 0, create_result.stderr
    try:
        assert junction.is_junction()
        with pytest.raises(ValueError, match='Yeniden yönlendirilmiş'):
            path_safety.reject_reparse_path(junction)
        from technology_detection import detect_project
        with pytest.raises(ValueError, match='Yeniden yönlendirilmiş'):
            detect_project(junction)
        from application_profiles import inspect_profile
        with pytest.raises(ValueError, match='Yeniden yönlendirilmiş'):
            inspect_profile('rundows', junction)
        from project_registry import validate
        with pytest.raises(ValueError, match='Yeniden yönlendirilmiş'):
            validate({'id': 'junction-project', 'name': 'Junction',
                      'source_type': 'local', 'source_path': str(junction),
                      'kind': 'windows'})
    finally:
        # Remove the reparse-point directory itself. PowerShell Remove-Item
        # may try to traverse the junction target, which is both unnecessary
        # and unsafe for a regression fixture.
        if junction.exists() or junction.is_symlink() or junction.is_junction():
            os.rmdir(junction)


def _mock_github(monkeypatch, branch_ref):
    calls = []
    monkeypatch.setattr(pr, 'repositories', lambda: {'app': 'owner/source'})

    def fake_run(*args, **kwargs):
        calls.append(args)
        if args[:2] == ('gh', 'api'):
            return json.dumps({'full_name': 'owner/source', 'private': True,
                               'default_branch': branch_ref['value']})
        if args[:3] == ('gh', 'repo', 'clone'):
            Path(args[4]).mkdir()
            return ''
        if args[:4] == ('git', 'remote', 'get-url', 'origin'):
            return 'https://github.com/owner/source.git'
        if args[:3] == ('git', 'rev-parse', 'HEAD'):
            return 'a' * 40
        if args[:3] == ('gh', 'auth', 'status'):
            return ''
        pytest.fail('Unexpected command in offline preview: ' + repr(args))

    monkeypatch.setattr(pr, 'run', fake_run)
    return calls


@pytest.mark.parametrize('branch', ['main', 'master', 'release/stable'])
def test_clone_uses_repository_default_branch_and_binds_it_to_preview(
        tmp_path, monkeypatch, capsys, branch):
    source = tmp_path / 'src'
    source.mkdir()
    (source / 'app.py').write_text('print(1)')
    branch_ref = {'value': branch}
    calls = _mock_github(monkeypatch, branch_ref)
    pr.prepare_local_pr('app', source)
    clone = next(call for call in calls if call[:3] == ('gh', 'repo', 'clone'))
    assert '--branch=' + branch in clone
    output = capsys.readouterr().out
    digest = output.split('SOURCE_PR_PREVIEW=')[1].splitlines()[0]
    assert len(digest) == 64


def test_default_branch_change_invalidates_previous_preview(tmp_path, monkeypatch, capsys):
    source = tmp_path / 'src'
    source.mkdir()
    (source / 'app.py').write_text('print(1)')
    branch_ref = {'value': 'main'}
    _mock_github(monkeypatch, branch_ref)
    pr.prepare_local_pr('app', source)
    digest = capsys.readouterr().out.split('SOURCE_PR_PREVIEW=')[1].splitlines()[0]
    branch_ref['value'] = 'master'
    with pytest.raises(ValueError, match='ön incelemeden sonra değişti'):
        pr.prepare_local_pr('app', source, upload=True, expected_preview=digest)


def test_default_branch_metadata_rejects_invalid_refs(monkeypatch):
    branch_ref = {'value': '../main'}
    _mock_github(monkeypatch, branch_ref)
    with pytest.raises(ValueError, match='varsayılan dalı geçersiz'):
        pr.verify_private_source_repository('app')


def _session(items):
    return SimpleNamespace(items=items)


def _report(nodeid, when, outcome):
    return SimpleNamespace(nodeid=nodeid, when=when, outcome=outcome,
                           failed=outcome == 'failed', skipped=outcome == 'skipped')


def test_progress_counters_update_reruns_without_rescanning_results(capsys, monkeypatch):
    item = SimpleNamespace(nodeid='tests/test_file.py::test_case',
                           path=Path('tests/test_file.py'))
    progress.pytest_collection_finish(_session([item]))
    progress.pytest_runtest_logstart(item.nodeid, None)
    progress.pytest_runtest_logreport(_report(item.nodeid, 'call', 'failed'))
    progress.pytest_runtest_logreport(_report(item.nodeid, 'teardown', 'passed'))
    assert progress._counts['failed'] == 1
    progress.pytest_runtest_logstart(item.nodeid, None)
    progress.pytest_runtest_logreport(_report(item.nodeid, 'call', 'passed'))
    progress.pytest_runtest_logreport(_report(item.nodeid, 'teardown', 'passed'))
    assert progress._counts == {'passed': 1, 'failed': 0, 'error': 0, 'skipped': 0}
    assert progress._completed_files == 1


def test_progress_counts_10000_cases_and_setup_call_teardown(capsys, monkeypatch):
    monkeypatch.setattr(progress, '_emit', lambda: None)
    items = [SimpleNamespace(nodeid=f'tests/test_{i // 100}.py::case_{i}',
                             path=Path(f'tests/test_{i // 100}.py')) for i in range(10000)]
    progress.pytest_collection_finish(_session(items))
    for item in items:
        progress.pytest_runtest_logstart(item.nodeid, None)
        progress.pytest_runtest_logreport(_report(item.nodeid, 'setup', 'passed'))
        progress.pytest_runtest_logreport(_report(item.nodeid, 'call', 'passed'))
        progress.pytest_runtest_logreport(_report(item.nodeid, 'teardown', 'passed'))
    assert progress._counts == {'passed': 10000, 'failed': 0, 'error': 0, 'skipped': 0}
    assert progress._completed_files == 100
    assert len(progress._finished) == 10000


def test_progress_classifies_setup_errors_and_skips(capsys, monkeypatch):
    monkeypatch.setattr(progress, '_emit', lambda: None)
    error = SimpleNamespace(nodeid='test.py::error', path=Path('test.py'))
    skipped = SimpleNamespace(nodeid='test.py::skip', path=Path('test.py'))
    progress.pytest_collection_finish(_session([error, skipped]))
    progress.pytest_runtest_logstart(error.nodeid, None)
    progress.pytest_runtest_logreport(_report(error.nodeid, 'setup', 'failed'))
    progress.pytest_runtest_logreport(_report(error.nodeid, 'teardown', 'passed'))
    progress.pytest_runtest_logstart(skipped.nodeid, None)
    progress.pytest_runtest_logreport(_report(skipped.nodeid, 'setup', 'skipped'))
    progress.pytest_runtest_logreport(_report(skipped.nodeid, 'teardown', 'passed'))
    assert progress._counts == {'passed': 0, 'failed': 0, 'error': 1, 'skipped': 1}


def test_bounded_queue_backpressures_without_losing_or_reordering_10000_lines():
    notices = []
    output = BoundedLineQueue(notices.append, capacity=64)
    total = 10000

    def produce():
        for i in range(total):
            output.put(f'line-{i}')

    producer = threading.Thread(target=produce)
    producer.start()
    received = []
    while producer.is_alive() or len(output):
        received.extend(output.drain(max_items=23, budget_seconds=0.01))
    producer.join(timeout=5)
    assert not producer.is_alive()
    assert len(received) == total
    assert received[0] == 'line-0' and received[-1] == f'line-{total - 1}'
    assert output.high_watermark <= output.capacity
    assert output.processed == total
    assert notices


def test_source_limits_are_shared_and_warn_before_rejection():
    assert validate_source_size(MAX_FILES - 50, 1) is True
    assert validate_source_size(1, MAX_TOTAL_BYTES - 1) is True
    assert validate_source_size(1, 1) is False
    with pytest.raises(ValueError):
        validate_source_size(MAX_FILES + 1, 1)
    with pytest.raises(ValueError):
        validate_source_size(1, MAX_TOTAL_BYTES + 1)


def test_source_plan_summary_is_compact_and_counted():
    from worker_event_handlers import format_source_plan_summary
    summary = format_source_plan_summary({
        'added': ['a'] * 10000, 'modified': ['b', 'c'], 'deleted': ['d'],
        'protected': ['e', 'f', 'g'], 'workflow_changes': ['.github/workflows/a.yml'],
    })
    assert '10000 eklendi' in summary
    assert '2 değiştirildi' in summary and '1 silinecek' in summary
    assert '3 korundu' in summary and '1 Actions değişikliği' in summary
    assert len(summary) < 200
