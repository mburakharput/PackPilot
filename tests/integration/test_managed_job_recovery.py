import json
import pytest
from common_job_workspace import create, validate, record, invalidate, state, cleanup
from job_lock import locked


@pytest.fixture
def job(tmp_path, monkeypatch, registered_test_apps):
    from common_release_layout import RELEASE_REPOSITORY
    monkeypatch.setattr('common_release_layout.target_for', lambda *args: RELEASE_REPOSITORY)
    path = create(tmp_path / 'Jobs', 'rundows', '1.2.3')
    from common_release_layout import layout
    destination = layout('rundows', '1.2.3')
    record(path, 'draft', {'plan': {'app': 'rundows', 'version': '1.2.3',
                                   'tag': destination.tag,
                                   'repository': destination.release_repository}})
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


def test_retesting_invalidates_old_build_and_signature(job):
    for stage in ('source', 'test', 'build', 'sign'):
        record(job, stage, {'old': True})
    invalidate(job, 'test')
    assert set(state(job)['steps']) == {'source'}


def test_retesting_cannot_erase_remote_release_history(job):
    for stage in ('source', 'test', 'build', 'sign', 'draft', 'publish', 'remote_verify'):
        record(job, stage, {'old': True})
    before = state(job)
    with pytest.raises(ValueError, match='Uzak yayın'):
        invalidate(job, 'test')
    assert state(job) == before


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


def test_readonly_managed_file_is_removed_after_remote_verification(job):
    import stat
    file = job / 'source' / 'readonly.txt'
    file.write_text('owned source copy')
    file.chmod(stat.S_IREAD)
    record(job, 'remote_verify', proof())
    assert cleanup(job, proof(), app='rundows', version='1.2.3', remote_checker=lambda *a, **k: proof())
    assert not job.exists()


def test_failed_cleanup_does_not_write_completion_record(job, monkeypatch, capsys):
    import common_job_workspace
    record(job, 'remote_verify', proof())
    def locked(*args, **kwargs):
        raise PermissionError(13, 'synthetic locked file', str(job / 'source'))
    monkeypatch.setattr(common_job_workspace.shutil, 'rmtree', locked)
    with pytest.raises(PermissionError):
        cleanup(job, proof(), app='rundows', version='1.2.3', remote_checker=lambda *a, **k: proof())
    assert job.exists()
    assert not (job.parent / (job.name + '.completed.json')).exists()
    assert 'WORKSPACE_CLEANUP_DETAIL=' in capsys.readouterr().out


def test_owner_change_during_remote_check_blocks_removal(job):
    record(job, 'remote_verify', proof())
    def remote(*args, **kwargs):
        marker = job / '.job-owner.json'
        data = json.loads(marker.read_bytes())
        data['nonce'] = 'changed-during-remote-check'
        marker.write_text(json.dumps(data))
        return proof()
    with pytest.raises(ValueError, match='sahiplik'):
        cleanup(job, proof(), app='rundows', version='1.2.3', remote_checker=remote)
    assert job.exists()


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
