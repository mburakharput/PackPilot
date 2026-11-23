"""Signing contract fail-closed before project tests or installer build."""
from pathlib import Path
import pytest


def test_mismatch_blocks_tests_and_builds(tmp_path, monkeypatch):
    import common_job_source
    import common_recipe_audit
    import common_job_test
    import common_job_build
    import automatic_signing
    from managed_candidate_pipeline import prepare_candidate

    job = tmp_path / 'Jobs' / ('job-' + 'a' * 32)
    (job / 'source').mkdir(parents=True)
    monkeypatch.setattr(common_job_source, 'prepare', lambda *args: job)
    monkeypatch.setattr(common_recipe_audit, 'inspect_job', lambda path: {'ready_for_build': True})
    reached = []
    monkeypatch.setattr(common_job_test, 'execute', lambda *a, **k: reached.append('test'))
    monkeypatch.setattr(common_job_build, 'execute', lambda *a, **k: reached.append('build'))

    def reject(app, source, config, *, expected_version):
        assert app == 'mediasist'
        assert source == job / 'source'
        assert config == 'signing.json'
        assert expected_version == '2026.10.28.1'
        raise automatic_signing.SigningError('Updater release deposu kayıtlı yayın hedefiyle uyuşmuyor')

    monkeypatch.setattr(automatic_signing, 'verify_signing_readiness', reject)
    with pytest.raises(automatic_signing.SigningError, match='release deposu'):
        prepare_candidate(tmp_path / 'Jobs', 'mediasist', '2026.10.28.1',
                          signing_config='signing.json')
    assert reached == []


def test_unrequested_signing_keeps_regular_candidate_behavior(tmp_path, monkeypatch):
    import common_job_source
    import common_recipe_audit
    import common_job_test
    import common_job_build
    import automatic_signing
    from managed_candidate_pipeline import prepare_candidate

    job = tmp_path / 'Jobs' / ('job-' + 'b' * 32)
    (job / 'source').mkdir(parents=True)
    monkeypatch.setattr(common_job_source, 'prepare', lambda *a: job)
    monkeypatch.setattr(common_recipe_audit, 'inspect_job', lambda path: {'ready_for_build': False})
    monkeypatch.setattr(automatic_signing, 'verify_signing_readiness',
                        lambda *a, **k: (_ for _ in ()).throw(AssertionError('not requested')))
    with pytest.raises(ValueError, match='Derleme tarifi'):
        prepare_candidate(tmp_path / 'Jobs', 'mediasist', '2026.10.28.1')


def test_full_draft_passes_signing_config_to_builtin_candidate(tmp_path, monkeypatch):
    import managed_candidate_pipeline
    from managed_full_draft_pipeline import prepare_full_draft
    seen = []

    def candidate(jobs, app, version, *, signing_config=None):
        seen.append(('candidate', app, version, signing_config))
        return {'job': str(tmp_path / 'Jobs' / ('job-' + 'c' * 32))}

    def draft(job, config, trusted, *, app, authorized):
        seen.append(('draft', app, config, trusted, authorized))
        return {'draft': True, 'remote_verified': True, 'published': False}

    monkeypatch.setattr(managed_candidate_pipeline, 'prepare_candidate', candidate)
    prepare_full_draft(tmp_path / 'Jobs', 'mediasist', '2026.10.28.1', 'signing.json',
                       'trusted.pem', authorized=True, draft_builder=draft)
    assert seen == [('candidate', 'mediasist', '2026.10.28.1', 'signing.json'),
                    ('draft', 'mediasist', 'signing.json', 'trusted.pem', True)]
