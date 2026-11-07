from pathlib import Path
import pytest
from common_operation_queue import OperationQueue
from operation_history import OperationHistory
from operation_verified_evidence import VerifiedEvidence


def setup(tmp_path):
    path = tmp_path / 'queue.json'
    q = OperationQueue(path)
    jid = q.submit('rundows', 'tools-check', ['check-tools'])
    q.run_next({'tools-check': lambda job, stage: True})
    artifact = tmp_path / 'setup.exe'
    artifact.write_bytes(b'setup')
    h = OperationHistory(path)
    evidence = h.record_file(jid, artifact)
    return jid, artifact, evidence, VerifiedEvidence(path)


def test_verified_signature_receipt(monkeypatch, tmp_path):
    jid, file, evidence, records = setup(tmp_path)
    monkeypatch.setattr('operation_verified_evidence.verify_release_artifact', lambda *args: {'verified': True, 'sha256': evidence['sha256']})
    item = records.record_signature(jid, file, tmp_path / 'sig', tmp_path / 'key')
    assert item['scope'] == 'verified-ed25519-signature'
    assert item['publication_verified'] is False
    with pytest.raises(ValueError, match='zaten'):
        records.record_signature(jid, file, 'sig', 'key')


def test_reject_unverified_signature(monkeypatch, tmp_path):
    jid, file, evidence, records = setup(tmp_path)
    monkeypatch.setattr('operation_verified_evidence.verify_release_artifact', lambda *args: {'verified': False})
    with pytest.raises(ValueError, match='doğrulanamadı'):
        records.record_signature(jid, file, 'sig', 'key')
    assert len(records.history.evidence(jid)) == 1


def test_remote_release_receipt(monkeypatch, tmp_path):
    jid, file, evidence, records = setup(tmp_path)
    data = {'app': 'rundows', 'files': [{'name': file.name, 'sha256': evidence['sha256']}]}
    monkeypatch.setattr('operation_verified_evidence.verify_remote_release', lambda *args, **kwargs: {
        'verified': True, 'app': 'rundows', 'files': {file.name: evidence['sha256']},
        'repository': 'owner/releases', 'tag': 'v1', 'release_id': 42, 'draft': False})
    item = records.record_publication(jid, file, data, draft=False)
    assert item['scope'] == 'verified-remote-release'
    assert item['release_id'] == 42


def test_remote_mismatch_fails_before_network(tmp_path):
    jid, file, evidence, records = setup(tmp_path)
    with pytest.raises(ValueError, match='başka uygulamaya'):
        records.record_publication(jid, file, {'app': 'other', 'files': []}, draft=False)


def test_changed_file_cannot_gain_verified_receipt(tmp_path):
    jid, file, evidence, records = setup(tmp_path)
    file.write_bytes(b'changed')
    with pytest.raises(ValueError, match='SHA-256'):
        records.record_signature(jid, file, 'sig', 'key')
