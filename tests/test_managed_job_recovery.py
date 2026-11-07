import json
import pytest
from common_job_workspace import create, validate, record, invalidate, state, cleanup
from job_lock import locked


@pytest.fixture
def job(tmp_path):
    path = create(tmp_path / 'Jobs', 'rundows', '1.2.3')
    record(path, 'draft', {'plan': {'app': 'rundows', 'version': '1.2.3', 'tag': 'RunDows-v1.2.3',
                                   'repository': 'mburakharput/uygulama-guncellemeleri'}})
    return path


def proof():
    return {'verified': True, 'draft': False, 'app': 'rundows', 'version': '1.2.3'}


def test_wrong_app_or_version_job_is_rejected(job):
    with pytest.raises(ValueError):
        validate(job, 'mizansen', '1.2.3')
    with pytest.raises(ValueError):
        validate(job, 'rundows', '1.2.4')


def test_modified_owner_marker_rejected(job):
    marker = job / '.job-owner.json'
    data = json.loads(marker.read_text()); data['nonce'] = 'replaced'
    marker.write_text(json.dumps(data))
    with pytest.raises(ValueError):
        validate(job)


def test_source_or_output_cannot_be_missing(job):
    (job / 'output').rmdir()
    with pytest.raises(ValueError):
        validate(job)


def test_retesting_invalidates_old_build_signature_and_release(job):
    for stage in ('source', 'test', 'build', 'sign', 'draft', 'publish', 'remote_verify'):
        record(job, stage, {'old': True})
    invalidate(job, 'test')
    assert set(state(job)['steps']) == {'source'}


def test_cleanup_cannot_use_unsaved_or_draft_proof(job):
    with pytest.raises(ValueError):
        cleanup(job, proof(), app='rundows', version='1.2.3')
    record(job, 'remote_verify', {**proof(), 'draft': True})
    with pytest.raises(ValueError):
        cleanup(job, {**proof(), 'draft': True}, app='rundows', version='1.2.3')
    assert job.exists()


def test_cleanup_preserves_key_material_and_job(job):
    (job / 'output' / 'synthetic.key').write_text('not an actual key')
    record(job, 'remote_verify', proof())
    with pytest.raises(ValueError, match='Anahtar'):
        cleanup(job, proof(), app='rundows', version='1.2.3')
    assert job.exists()


def test_valid_cleanup_leaves_other_jobs_and_completion_record(job):
    other = create(job.parent, 'mizansen', '2.3.4')
    record(job, 'remote_verify', proof())
    assert cleanup(job, proof(), app='rundows', version='1.2.3', remote_checker=lambda *a, **k: proof())
    assert not job.exists() and other.exists()
    assert (job.parent / (job.name + '.completed.json')).exists()


def test_same_job_cannot_run_concurrently_and_lock_released_on_error(job):
    with pytest.raises(RuntimeError):
        with locked(job):
            with pytest.raises(ValueError):
                with locked(job):
                    pass
            raise RuntimeError('interrupted operation')
    with locked(job):
        assert (job / '.operation.lock').exists()
    assert not (job / '.operation.lock').exists()
