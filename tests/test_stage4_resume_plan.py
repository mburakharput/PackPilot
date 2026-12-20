"""Stage 4: per-stage resume plan, stale-evidence drop and interruption guards."""
import pytest
from common_job_workspace import create, record, state
from job_lock import locked
from packpilot_core.managed_workflow import recovery_plan
from packpilot_core.services import job_review

COMMIT = 'a' * 40


def _report(recorded, verified, **extra):
    return {'recorded_steps': recorded, 'verified_steps': verified, **extra}


def test_plan_marks_stale_missing_and_reusable_stages():
    plan = recovery_plan(_report(['source', 'test', 'build'], ['source', 'test']))
    assert plan['stages'] == {'source': 'verified', 'test': 'verified', 'build': 'stale', 'sign': 'missing'}
    assert plan['reusable_stages'] == ['source', 'test']
    assert plan['rerun_from'] == 'build'
    assert plan['stale_stages'] == ['build']
    assert plan['execution_authorized'] is False


def test_later_success_never_turns_gap_green():
    plan = recovery_plan(_report(['source', 'test', 'build', 'sign'], ['source', 'build', 'sign']))
    assert plan['reusable_stages'] == ['source']
    assert plan['stages']['build'] == 'stale' and plan['stages']['sign'] == 'stale'
    assert plan['rerun_from'] == 'test'


def test_remote_records_require_remote_review():
    plan = recovery_plan(_report(['source', 'test', 'build', 'sign', 'draft'], ['source']))
    assert plan['stages']['draft'] == 'remote-review-required'
    assert plan['next_action'] == 'remote-review'


def _job(tmp_path, monkeypatch, verified):
    job = create(tmp_path / 'Jobs', 'packpilot', '1.3.29')
    record(job, 'source', {'commit': COMMIT})
    record(job, 'test', {'commit': COMMIT, 'report': 'tests.xml', 'sha256': '0' * 64, 'tests': 1, 'recipe': {}})
    import managed_job_evidence

    def fake(path, *, app=None, trusted_key=None):
        from common_job_workspace import validate
        p, owner = validate(path)
        return {'app': owner['app'], 'version': owner['version'], 'path': str(p),
                'recorded_steps': tuple(state(p)['steps']), 'verified_steps': list(verified),
                'issues': ['değişti'], 'remote_verification_required': False}
    monkeypatch.setattr(managed_job_evidence, 'inspect_job', fake)
    return job


def test_drop_stale_keeps_valid_earlier_stage(tmp_path, monkeypatch):
    job = _job(tmp_path, monkeypatch, ['source'])
    result = job_review.drop_stale_evidence(job)
    assert result == {'dropped_from': 'test', 'kept': ['source']}
    assert list(state(job)['steps']) == ['source']


def test_drop_stale_is_noop_when_everything_verifies(tmp_path, monkeypatch):
    job = _job(tmp_path, monkeypatch, ['source', 'test'])
    assert job_review.drop_stale_evidence(job)['dropped_from'] is None
    assert list(state(job)['steps']) == ['source', 'test']


def test_drop_stale_refused_while_another_instance_holds_the_job(tmp_path, monkeypatch):
    job = _job(tmp_path, monkeypatch, ['source'])
    with locked(job, operation='build'):
        with pytest.raises(Exception):
            job_review.drop_stale_evidence(job)
    assert list(state(job)['steps']) == ['source', 'test']


def test_drop_stale_never_removes_remote_records(tmp_path, monkeypatch):
    job = _job(tmp_path, monkeypatch, ['source'])
    record(job, 'draft', {'id': 1})
    with pytest.raises(ValueError):
        job_review.drop_stale_evidence(job)
    assert 'draft' in state(job)['steps']
