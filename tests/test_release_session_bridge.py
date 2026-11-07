from pathlib import Path
import pytest
from common_job_workspace import create
from release_session_bridge import adopt_job, job_from_worker_line


def test_created_line():
    assert job_from_worker_line('JOB_CREATED=C:/Jobs/job-abc') == 'C:/Jobs/job-abc'
    assert job_from_worker_line('unrelated output') is None


def test_adopt_and_keep_trusted_key_for_same_job(tmp_path):
    job = create(tmp_path / 'Jobs', 'mizansen', '1.2.3')
    session = adopt_job({'app': None, 'job': None, 'trusted_key': 'old.pem'}, job, 'mizansen')
    assert session == {'app': 'mizansen', 'job': str(job), 'trusted_key': None}
    session['trusted_key'] = 'validated.pem'
    assert adopt_job(session, job, 'mizansen')['trusted_key'] == 'validated.pem'


def test_other_application_rejected_without_mutation(tmp_path):
    job = create(tmp_path / 'Jobs', 'mizansen', '1.2.3')
    session = {'app': 'playlist-studio', 'job': 'other', 'trusted_key': 'old.pem'}
    with pytest.raises(ValueError):
        adopt_job(session, job, 'playlist-studio')
    assert session['job'] == 'other'


def test_tampered_ownership_rejected(tmp_path):
    job = create(tmp_path / 'Jobs', 'mizansen', '1.2.3')
    (job / '.job-owner.json').write_text('{}', encoding='utf-8')
    with pytest.raises(ValueError):
        adopt_job({}, job, 'mizansen')
