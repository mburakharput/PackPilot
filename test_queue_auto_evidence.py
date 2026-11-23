"""Queue evidence belongs to the verified output of the current job."""
import json
from types import SimpleNamespace

import pytest

from common_operation_queue import OperationQueue
from operation_history import OperationHistory
import queue_local_runner as local


@pytest.fixture
def output(monkeypatch, tmp_path):
    source = tmp_path / 'source'
    source.mkdir()
    out = tmp_path / 'output'
    out.mkdir()
    project = {'id': 'fixture', 'name': 'Fixture', 'source_type': 'local',
               'source_path': str(source), 'version': '1.2.3', 'publisher': 'Example'}
    monkeypatch.setattr(local, '_registered_project', lambda app: project)
    monkeypatch.setattr(local, 'default_output', lambda app: out)
    return out


def test_new_package_automatically_attaches_to_completed_job(monkeypatch, tmp_path, output):
    (output / 'existing.exe').write_bytes(b'old')
    artifact = output / 'delivery' / 'new.exe'

    def runner(command, **kwargs):
        if '--test-only' in command:
            return SimpleNamespace(returncode=0, stdout='')
        artifact.parent.mkdir()
        artifact.write_bytes(b'new installer')
        return SimpleNamespace(returncode=0, stdout='FINAL_OUTPUT_VERIFIED=' +
                               json.dumps({'artifact': str(artifact)}))

    def verified_receipt(result):
        assert result['artifact'] == str(artifact)
        return artifact, {'tests_passed': True}

    monkeypatch.setattr('generic_exe.verified_result_receipt', verified_receipt)
    queue = OperationQueue(tmp_path / 'jobs.json')
    job = queue.submit('fixture', 'local-test-package', ['source-check-and-local-package'])
    history = OperationHistory(queue.path)
    delivered = {}
    queue.run_next({'local-test-package': lambda record, stage: local.local_callback(
        record, stage, runner=runner, on_artifacts=delivered.__setitem__)})
    assert queue.list()[0]['status'] == 'completed'
    assert delivered[job] == [artifact]
    history.record_file(job, artifact)
    evidence, = history.evidence(job)
    assert evidence['scope'] == 'sha256-only-not-signature-or-publication'


def test_success_exit_without_verified_output_fails(output):
    def runner(command, **kwargs):
        (output / 'unverified.exe').write_bytes(b'unverified')
        return SimpleNamespace(returncode=0, stdout='')

    with pytest.raises(ValueError, match='doğrulanmış teslim kaydı'):
        local.local_callback({'id': 'job', 'app': 'fixture', 'operation': 'local-test-package'},
                             'source-check-and-local-package', runner=runner)


def test_output_outside_selected_folder_is_not_evidence(tmp_path, output):
    outside = tmp_path / 'outside.exe'
    outside.write_bytes(b'outside')
    line = 'FINAL_OUTPUT_VERIFIED=' + json.dumps({'artifact': str(outside)})
    with pytest.raises(ValueError, match='çıktı klasörünün dışında'):
        local._verified_output([line], output)
