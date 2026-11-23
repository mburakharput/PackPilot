"""Bound source content to opt-in verified queue reuse, without publishing."""
import pytest
from pathlib import Path
from build_contracts import resolve_contract, DELIVERABLES
from common_operation_queue import OperationQueue
from contract_queue_bridge import enqueue_contract, execute_queued_contract
from verified_source_snapshot import source_content_identity, UnsafeSource


def _setup(tmp_path):
    source = tmp_path / 'source'
    source.mkdir()
    (source / 'app.py').write_text('print(1)')
    receipts = tmp_path / 'receipts'
    receipts.mkdir()
    q = OperationQueue(tmp_path / 'queue.json')
    contract = resolve_contract('delta', {'full': True, 'delta': True, 'patch_exe': False},
                                app_id='tr.example.app', base_version='1.0.0', target_version='1.0.1')
    calls = []
    def producer(_):
        calls.append('produce')
        results = {}
        for role in DELIVERABLES['delta']:
            file = tmp_path / (role + '.bin')
            file.write_bytes(role.encode())
            results[role] = file
        return results
    def verifier(_, files):
        calls.append('verify')
        return all(file.is_file() for file in files.values())
    kwargs = {'producers': {'delta': producer}, 'verifiers': {'delta': verifier}, 'allow_verified_reuse': True}
    return q, contract, receipts, source, calls, kwargs


def test_local_source_digest_is_measured_and_rechecked(tmp_path):
    q, contract, receipts, source, calls, kwargs = _setup(tmp_path)
    for _ in range(2):
        enqueue_contract(q, contract, receipt_directory=receipts, verified_local_source_root=source)
        execute_queued_contract(q, receipts, **kwargs)
    assert calls.count('produce') == 1
    assert calls.count('verify') == 2
    assert all(job['status'] == 'completed' for job in q.list())


def test_changed_source_before_execution_does_not_consume_job(tmp_path):
    q, contract, receipts, source, calls, kwargs = _setup(tmp_path)
    enqueue_contract(q, contract, receipt_directory=receipts, verified_local_source_root=source)
    (source / 'app.py').write_text('print(2)')
    with pytest.raises(Exception, match='kaynak değişti'):
        execute_queued_contract(q, receipts, **kwargs)
    assert q.list()[0]['status'] == 'queued'
    assert calls == []


def test_change_during_build_rejects_handoff(tmp_path):
    q, contract, receipts, source, calls, kwargs = _setup(tmp_path)
    old_producer = kwargs['producers']['delta']
    def tamper(contract):
        result = old_producer(contract)
        (source / 'app.py').write_text('print(3)')
        return result
    kwargs['producers']['delta'] = tamper
    enqueue_contract(q, contract, receipt_directory=receipts, verified_local_source_root=source)
    with pytest.raises(Exception, match='kaynak değişti'):
        execute_queued_contract(q, receipts, **kwargs)
    assert q.list()[0]['status'] == 'failed'
    assert not list(receipts.glob('contract-*.json'))


def test_unsupported_link_fails_closed(tmp_path):
    source = tmp_path / 'folder'
    source.mkdir()
    target = tmp_path / 'outside.txt'
    target.write_text('x')
    link = source / 'alias'
    try:
        link.symlink_to(target)
    except (OSError, NotImplementedError):
        pytest.skip('Symlinks unsupported')
    with pytest.raises(UnsafeSource):
        source_content_identity(source)


def test_github_cannot_claim_local_source_evidence(tmp_path):
    q, contract, receipts, source, calls, kwargs = _setup(tmp_path)
    with pytest.raises(Exception, match='GitHub'):
        enqueue_contract(q, contract, receipt_directory=receipts,
                         source={'kind':'github','location':'example/repo'}, verified_local_source_root=source)
    assert q.list() == []


def test_zip_file_changes_invalidate_content_identity(tmp_path):
    p = tmp_path / 'source.zip'
    p.write_bytes(b'zip-content-1')
    original = source_content_identity(p)
    p.write_bytes(b'zip-content-2')
    assert original != source_content_identity(p)


def test_selected_source_must_match_measured_root(tmp_path):
    q, contract, receipts, source, _, _ = _setup(tmp_path)
    with pytest.raises(Exception, match='uyuşmuyor'):
        enqueue_contract(q, contract, receipt_directory=receipts,
                         source={'kind':'computer','location':str(tmp_path / 'other')},
                         verified_local_source_root=source)
    assert q.list() == []
