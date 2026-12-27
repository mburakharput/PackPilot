import json
import pytest
from common_operation_queue import OperationQueue


def test_sequential_progress_and_multiple_apps(tmp_path):
    q = OperationQueue(tmp_path / 'queue.json')
    first = q.submit('mizansen', 'local-test', ['sync', 'test'])
    second = q.submit('rundows', 'local-test', ['sync', 'test'])
    seen = []
    for _ in range(2):
        q.run_next({'local-test': lambda job, stage: seen.append((job['app'], stage)) or True})
    assert seen == [('mizansen', 'sync'), ('mizansen', 'test'), ('rundows', 'sync'), ('rundows', 'test')]
    assert [j['status'] for j in q.list()] == ['completed', 'completed']
    assert [j['id'] for j in q.list()] == [first, second]


def test_failure_blocks_later_stage_and_retries_from_beginning(tmp_path):
    q = OperationQueue(tmp_path / 'q.json')
    job_id = q.submit('future-app', 'build', ['source', 'build', 'sign'])
    called = []
    q.run_next({'build': lambda _, stage: called.append(stage) or stage != 'build'})
    assert called == ['source', 'build']
    assert q.list()[0]['status'] == 'failed'
    with pytest.raises(ValueError):
        q.retry_from_start(job_id)
    q.retry_from_start(job_id, evidence_checked=True)
    q.run_next({'build': lambda _, stage: called.append(stage) or True})
    assert called[-3:] == ['source', 'build', 'sign']
    assert q.list()[0]['attempt'] == 2


def test_restart_is_fail_closed(tmp_path):
    path = tmp_path / 'queue.json'
    q = OperationQueue(path)
    job_id = q.submit('x', 'publish', ['sign', 'publish'])
    assert q.start_next()['id'] == job_id
    assert OperationQueue(path).recover_interrupted() == 1
    assert q.start_next() is None
    assert q.list()[0]['status'] == 'interrupted'


def test_unknown_operation_is_not_executed(tmp_path):
    q = OperationQueue(tmp_path / 'q.json')
    q.submit('x', 'unknown', ['publish'])
    q.run_next({})
    assert q.list()[0]['status'] == 'failed'


def test_queue_validation_cancel_and_bad_order(tmp_path):
    q = OperationQueue(tmp_path / 'q.json')
    with pytest.raises(ValueError):
        q.submit('x', 'build', ['same', 'same'])
    job_id = q.submit('x', 'build', ['one', 'two'])
    q.cancel_queued(job_id)
    assert q.start_next() is None
    with pytest.raises(ValueError):
        q.advance(job_id, 'two', True)


def test_callback_exception_blocks_progress(tmp_path):
    q = OperationQueue(tmp_path / 'q.json')
    q.submit('x', 'build', ['a', 'b'])
    def fail(job, stage):
        raise RuntimeError('test failure')
    q.run_next({'build': fail})
    assert q.list()[0]['completed'] == []
    assert 'RuntimeError' in q.list()[0]['error']


def test_corrupt_queue_not_overwritten(tmp_path):
    path = tmp_path / 'q.json'
    path.write_text(json.dumps({'schema': 44, 'jobs': []}))
    with pytest.raises(ValueError):
        OperationQueue(path).submit('x', 'build', ['a'])
    assert json.loads(path.read_text())['schema'] == 44


def test_external_workflow_cancellation_is_not_recorded_as_success(tmp_path):
    queue = OperationQueue(tmp_path / 'queue.json')
    job_id = queue.record_external_result('rundows', 'main-local-test-package', False,
                                          ['source', 'package'], cancelled=True)
    job = next(item for item in queue.list() if item['id'] == job_id)
    assert job['status'] == 'cancelled'
    assert job['completed'] == []
    assert job['progress'] == 0


def test_external_workflow_persists_verified_local_source_metadata(tmp_path):
    queue = OperationQueue(tmp_path / 'queue.json')
    evidence = {'source_type': 'local', 'app': 'izrota', 'project_root': str(tmp_path / 'workspace'),
                'entrypoint': 'manifest.json', 'technology': {'all': ['browser-extension']},
                'source_sha256': 'a' * 64, 'commit_sha': None, 'commit_verified': False}
    job_id = queue.record_external_result('izrota', 'main-local-test-package', True,
                                          ['source', 'preflight'], source_evidence=evidence)
    job = next(item for item in OperationQueue(queue.path).list() if item['id'] == job_id)
    assert job['source_evidence'] == evidence


def test_external_workflow_rejects_source_evidence_for_another_app(tmp_path):
    queue = OperationQueue(tmp_path / 'queue.json')
    evidence = {'source_type': 'local', 'app': 'rundows', 'project_root': str(tmp_path),
                'entrypoint': 'main.py', 'technology': {'all': ['python']},
                'source_sha256': 'b' * 64, 'commit_sha': None, 'commit_verified': False}
    with pytest.raises(ValueError, match='uyuşmuyor'):
        queue.record_external_result('izrota', 'main-local-test-package', False,
                                     ['source'], source_evidence=evidence)


def test_external_workflow_persists_only_independently_verified_signing_evidence(tmp_path):
    queue = OperationQueue(tmp_path / 'queue.json')
    evidence = {'app': 'rundows', 'status': 'verified', 'published': False,
                'trusted_key_fingerprint': 'a' * 64, 'artifact_sha256': 'b' * 64,
                'package_signature_verified': True, 'manifest_signature_verified': True,
                'signed_receipt_signature_verified': True,
                'evidence_files': [str(tmp_path / 'manifest.json.sig')]}
    job_id = queue.record_external_result('rundows', 'main-local-test-package', True,
                                          ['build', 'sign'], signing_evidence=evidence)
    job = next(item for item in queue.list() if item['id'] == job_id)
    assert job['signing_evidence'] == evidence


def test_external_workflow_rejects_signing_success_without_manifest_verification(tmp_path):
    queue = OperationQueue(tmp_path / 'queue.json')
    evidence = {'app': 'rundows', 'status': 'verified', 'published': False,
                'trusted_key_fingerprint': 'a' * 64, 'artifact_sha256': 'b' * 64,
                'package_signature_verified': True, 'manifest_signature_verified': False,
                'signed_receipt_signature_verified': True}
    with pytest.raises(ValueError, match='Bağımsız doğrulama işaretleri eksik'):
        queue.record_external_result('rundows', 'main-local-test-package', True,
                                     ['build', 'sign'], signing_evidence=evidence)
