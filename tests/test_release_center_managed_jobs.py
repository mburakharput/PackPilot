from pathlib import Path
from common_job_workspace import create, record
from release_center_jobs import list_managed_jobs
from release_session_bridge import adopt_job


def test_lists_only_owned_matching_jobs(tmp_path, monkeypatch):
    # This workflow test must not load an operator's persisted publication
    # repository ID or call GitHub as a side effect of creating a fake job.
    monkeypatch.setattr(Path, 'home', lambda: tmp_path)
    import project_registry
    from recovery_storage import write
    registry = tmp_path / 'projects.json'
    write(registry, {'schema': 1, 'projects': [dict(id='rundows', name='RunDows',
        repository='mburakharput/RunDows', source_type='github', kind='windows', enabled=True)]})
    monkeypatch.setattr(project_registry, 'registry_path', lambda: registry)
    import github_sync
    monkeypatch.setattr(github_sync, 'registry_path', lambda: registry)
    jobs = tmp_path / 'Jobs'
    good = create(jobs, 'packpilot', '1.3.3')
    wrong = create(jobs, 'rundows', '0.9.31')
    record(good, 'source', {'verified': True})
    results = list_managed_jobs(jobs, 'packpilot')
    assert len(results) == 1
    assert results[0]['path'] == str(good)
    assert results[0]['stage'] == 'Kanıt doğrulaması gerekli'
    assert results[0]['steps'] == ()
    assert results[0]['recorded_steps'] == ('source',)
    assert str(wrong) not in {x['path'] for x in results}


def test_rejects_tampered_ledger(tmp_path):
    jobs = tmp_path / 'Jobs'
    good = create(jobs, 'packpilot', '1.3.3')
    (jobs / (good.name + '.owner.json')).unlink()
    assert list_managed_jobs(jobs, 'packpilot') == []


def test_adoption_clears_trust_on_job_change(tmp_path):
    jobs = tmp_path / 'Jobs'
    a = create(jobs, 'packpilot', '1.3.3')
    b = create(jobs, 'packpilot', '1.3.4')
    session = {'app':'packpilot','job':str(a),'trusted_key':'old.pem'}
    selected = adopt_job(session, b, 'packpilot')
    assert selected['job'] == str(b)
    assert selected['trusted_key'] is None


def test_ui_uses_same_existing_publish_functions():
    from ui_contract_sources import read_release_center_contract
    src = read_release_center_contract(Path(__file__).resolve().parents[1])
    assert "self.host._create_release_draft" in src
    assert "self.host._verify_release_draft" in src
    assert "self.host._publish_release_job" in src
    assert 'def _adopt_previous_job(self):' in src
    assert "adopt_job(self.host._release_session, candidate, app)" in src
