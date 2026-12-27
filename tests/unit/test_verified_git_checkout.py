"""Pinned local Git checkout is measured, not trusted merely by a supplied hash."""
import subprocess
import pytest
from pathlib import Path
from build_contracts import resolve_contract, DELIVERABLES
from common_operation_queue import OperationQueue
from contract_queue_bridge import enqueue_contract, execute_queued_contract
from verified_github_checkout import verified_checkout_identity
from verified_source_snapshot import UnsafeSource


def git(repo, *args):
    return subprocess.check_output(['git', '-C', str(repo), *args], stderr=subprocess.PIPE).decode().strip()


def setup(tmp_path):
    repo = tmp_path / 'checkout'
    repo.mkdir()
    git(repo, 'init', '-q')
    git(repo, 'config', 'user.email', 'tester@example.invalid')
    git(repo, 'config', 'user.name', 'Test')
    (repo / 'app.txt').write_text('v1')
    git(repo, 'add', 'app.txt')
    git(repo, 'commit', '-qm', 'Initial')
    commit = git(repo, 'rev-parse', 'HEAD')
    q = OperationQueue(tmp_path / 'queue.json')
    receipts = tmp_path / 'receipts'
    receipts.mkdir()
    contract = resolve_contract('delta', {'full': True, 'delta': True, 'patch_exe': False},
                                app_id='tr.example.app', base_version='1.0.0', target_version='1.0.1')
    calls=[]
    def producer(_):
        calls.append('produce')
        result={}
        for role in DELIVERABLES['delta']:
            path = tmp_path / (role + '.bin')
            path.write_bytes(role.encode())
            result[role] = path
        return result
    def verifier(_, files):
        calls.append('verify')
        return all(path.is_file() for path in files.values())
    return repo, commit, q, receipts, contract, calls, {'producers': {'delta':producer}, 'verifiers':{'delta':verifier}, 'allow_verified_reuse':True}


def enqueue(q, contract, receipts, repo, commit):
    return enqueue_contract(q, contract, receipt_directory=receipts,
          source={'kind':'github', 'location':'org/repo'},
          verified_git_checkout_root=repo, trusted_git_commit=commit)


def test_pinned_clean_checkout_reuses_only_verified_outputs(tmp_path):
    repo, commit, q, receipts, contract, calls, kwargs = setup(tmp_path)
    for _ in range(2):
        enqueue(q, contract, receipts, repo, commit)
        execute_queued_contract(q, receipts, **kwargs)
    assert calls.count('produce') == 1
    assert calls.count('verify') == 2


def test_modified_checkout_cannot_consume_queued_job(tmp_path):
    repo, commit, q, receipts, contract, calls, kwargs = setup(tmp_path)
    enqueue(q, contract, receipts, repo, commit)
    (repo / 'app.txt').write_text('tampered')
    with pytest.raises(Exception, match='Git checkout|çalışma ağacı'):
        execute_queued_contract(q, receipts, **kwargs)
    assert q.list()[0]['status'] == 'queued'
    assert not calls


def test_untracked_file_prevents_verification(tmp_path):
    repo, commit, *_ = setup(tmp_path)
    (repo / 'extra.txt').write_text('untracked')
    with pytest.raises(UnsafeSource, match='temiz değil'):
        verified_checkout_identity(repo, expected_commit=commit)


def test_wrong_commit_rejected(tmp_path):
    repo, commit, q, receipts, contract, *_ = setup(tmp_path)
    with pytest.raises(UnsafeSource, match='HEAD'):
        enqueue(q, contract, receipts, repo, '0'*40)
    assert q.list() == []


def test_git_source_cannot_use_local_evidence(tmp_path):
    repo, commit, q, receipts, contract, *_ = setup(tmp_path)
    with pytest.raises(Exception, match='GitHub'):
        enqueue_contract(q, contract, receipt_directory=receipts,
            source={'kind':'github','location':'org/repo'}, verified_local_source_root=repo)


def test_modified_during_production_rejects_handoff(tmp_path):
    repo, commit, q, receipts, contract, calls, kwargs = setup(tmp_path)
    normal=kwargs['producers']['delta']
    def tamper(c):
        result=normal(c)
        (repo / 'app.txt').write_text('tampered')
        return result
    kwargs['producers']['delta']=tamper
    enqueue(q, contract, receipts, repo, commit)
    with pytest.raises(Exception, match='Git checkout|çalışma ağacı'):
        execute_queued_contract(q, receipts, **kwargs)
    assert q.list()[0]['status'] == 'failed'
    assert not list(receipts.glob('contract-*.json'))


def test_ignored_extra_file_rejected(tmp_path):
    repo, commit, *_ = setup(tmp_path)
    (repo / '.gitignore').write_text('secret.txt\n')
    git(repo, 'add', '.gitignore')
    git(repo, 'commit', '-qm', 'Ignore test')
    commit = git(repo, 'rev-parse', 'HEAD')
    (repo / 'secret.txt').write_text('injected ignored file')
    with pytest.raises(UnsafeSource, match='yok sayılan'):
        verified_checkout_identity(repo, expected_commit=commit)
