import hashlib
import pytest
from operation_history import OperationHistory
from common_operation_queue import OperationQueue


def test_history_filters_and_records_real_hash(tmp_path):
    path = tmp_path / 'queue.json'
    queue = OperationQueue(path)
    good = queue.submit('app-1', 'check', ['run'])
    queue.submit('app-2', 'check', ['run'])
    queue.run_next({'check': lambda job, stage: True})
    history = OperationHistory(path)
    assert len(history.jobs('app-1')) == 1
    assert len(history.jobs()) == 2
    artifact = tmp_path / 'installer.exe'
    artifact.write_bytes(b'installer test bytes')
    evidence = history.record_file(good, artifact)
    assert evidence['sha256'] == hashlib.sha256(artifact.read_bytes()).hexdigest()
    assert history.verify_file(evidence)
    assert history.evidence(good)[0] == evidence
    artifact.write_bytes(b'changed')
    assert not history.verify_file(evidence)


def test_noncompleted_cannot_attach_and_malformed_evidence_not_overwritten(tmp_path):
    path = tmp_path / 'queue.json'
    queue = OperationQueue(path)
    job = queue.submit('app', 'test', ['run'])
    artifact = tmp_path / 'file.zip'
    artifact.write_bytes(b'x')
    history = OperationHistory(path)
    with pytest.raises(ValueError):
        history.record_file(job, artifact)
    queue.run_next({'test': lambda j, s: True})
    evidence_path = tmp_path / 'evidence.json'
    evidence_path.write_text('{"schema":44,"items":[]}')
    corrupted = OperationHistory(path, evidence_path)
    with pytest.raises(ValueError):
        corrupted.record_file(job, artifact)
    assert '44' in evidence_path.read_text()


def test_missing_file_is_not_valid_evidence(tmp_path):
    path = tmp_path / 'queue.json'
    queue = OperationQueue(path)
    job = queue.submit('app', 'test', ['run'])
    queue.run_next({'test': lambda j, s: True})
    history = OperationHistory(path)
    with pytest.raises(FileNotFoundError):
        history.record_file(job, tmp_path / 'missing')


def test_history_dialog_contract():
    from pathlib import Path
    ui = (Path(__file__).resolve().parents[1] / 'src/ui/operation_queue_dialog.py').read_text(encoding='utf-8')
    assert 'İşlem Geçmişi ve Kanıt Merkezi' in ui
    assert 'OperationHistoryDialog(self.queue.path' in ui
