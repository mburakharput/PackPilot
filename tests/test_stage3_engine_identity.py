"""Stage 3: one authoritative engine gate with job identity binding for all modes."""
import pytest
from common_job_workspace import create, record, validate
from job_lock import operation_scope
from packpilot_core.errors import RecoveryError, ValidationError
from packpilot_core.services.execution_engine import (
    UnifiedExecutionEngine, check_job_consistency, job_identity)

COMMIT = 'a' * 40


def _job(tmp_path, app='packpilot', version='1.3.29'):
    job = create(tmp_path / 'Jobs', app, version)
    record(job, 'source', {'commit': COMMIT})
    return job


def test_identity_comes_from_the_existing_ledger(tmp_path):
    job = _job(tmp_path)
    identity = job_identity(job)
    assert identity['app_id'] == 'packpilot'
    assert identity['target_version'] == '1.3.29'
    assert identity['commit'] == COMMIT
    assert identity['job_id'] == validate(job)[1]['id']


@pytest.mark.parametrize('mode', ['expert', 'automatic', 'release_center'])
def test_every_mode_binds_and_rejects_another_job(tmp_path, mode):
    first, second = _job(tmp_path), _job(tmp_path, version='1.3.30')
    engine = UnifiedExecutionEngine(None, mode=mode)
    engine.bind_identity(check_job_consistency(first))
    with pytest.raises(RecoveryError):
        engine.bind_identity(check_job_consistency(second))
    with pytest.raises(RecoveryError):
        engine.bind_identity({**check_job_consistency(first), 'app_id': 'izrota'})


def test_bound_identity_cannot_change_commit_or_lose_fields(tmp_path):
    job = _job(tmp_path)
    engine = UnifiedExecutionEngine(None, mode='expert')
    identity = job_identity(job)
    engine.bind_identity(identity)
    with pytest.raises(RecoveryError):
        engine.bind_identity({**identity, 'commit': 'b' * 40})
    with pytest.raises(RecoveryError):
        engine.bind_identity({**identity, 'commit': None})
    with pytest.raises(ValidationError):
        engine.bind_identity({**identity, 'app_id': ''})


@pytest.mark.parametrize('flag', ['pause', 'cancel'])
def test_paused_or_cancelled_engine_cannot_authorize(tmp_path, flag):
    job = _job(tmp_path)
    engine = UnifiedExecutionEngine(None, mode='automatic')
    getattr(engine, flag)()
    with operation_scope(job, operation='build'):
        with pytest.raises(RecoveryError):
            engine.authorize_stage(job, 'build')


def test_prerequisites_are_not_skippable(tmp_path):
    job = _job(tmp_path)
    engine = UnifiedExecutionEngine(None, mode='release_center')
    with operation_scope(job, operation='build'):
        with pytest.raises(ValueError):
            engine.authorize_stage(job, 'build')  # no test evidence


def test_mixed_commit_evidence_is_rejected(tmp_path):
    job = _job(tmp_path)
    record(job, 'test', {'commit': 'c' * 40, 'report': 'tests.xml', 'sha256': '0' * 64, 'tests': 1, 'recipe': {}})
    with pytest.raises(ValidationError):
        check_job_consistency(job)


def test_foreign_build_receipt_is_rejected(tmp_path):
    job = _job(tmp_path)
    record(job, 'test', {'commit': COMMIT, 'report': 'tests.xml', 'sha256': '0' * 64, 'tests': 1, 'recipe': {}})
    record(job, 'build', {'artifact': 'x.exe', 'receipt': {'app': 'izrota', 'version': '1.3.29'}})
    with pytest.raises(ValidationError):
        check_job_consistency(job)


def test_external_signature_requires_matching_job(tmp_path):
    job = _job(tmp_path)
    other = _job(tmp_path, version='1.3.31')
    exe = tmp_path / 'a.exe'
    exe.write_bytes(b'MZ')
    import hashlib
    digest = hashlib.sha256(b'MZ').hexdigest()
    engine = UnifiedExecutionEngine(None, mode='expert')
    engine.record_external_exe_signature(artifact_path=exe, artifact_sha256=digest,
                                         signature_verified=True, signer_fingerprint=digest, job=job)
    with pytest.raises(RecoveryError):
        engine.record_external_exe_signature(artifact_path=exe, artifact_sha256=digest,
                                             signature_verified=True, signer_fingerprint=digest, job=other)
