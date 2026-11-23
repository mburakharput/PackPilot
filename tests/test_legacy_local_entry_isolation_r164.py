"""Managed projects must not create historic candidate jobs or use catalog recipes."""
from pathlib import Path
import pytest
import workflow
import local_delivery
from project_registry import save_project


def _register(tmp_path, app):
    state = tmp_path / 'local-state'
    state.mkdir()
    save_project(state / 'projects.json', {
        'id': app, 'name': 'Registered ' + app,
        'repository': 'example/' + app, 'kind': 'windows',
    })


@pytest.mark.parametrize('app', ['izrota', 'kapcatch', 'new-python-app'])
def test_local_candidate_rejects_registered_before_creating_job(tmp_path, monkeypatch, app):
    _register(tmp_path, app)
    monkeypatch.setattr(workflow, 'registry_path', lambda: tmp_path / 'local-state' / 'projects.json')
    jobs = tmp_path / 'jobs'
    source = tmp_path / 'source'
    source.mkdir()
    (source / 'entry.py').write_text('print(1)\n', encoding='utf-8')
    with pytest.raises(ValueError, match='genel teknoloji tabanlı'):
        local_delivery.prepare(jobs, app, '1.0.0', source, source / 'entry.py')
    assert not jobs.exists()


def test_legacy_entry_rejection_occurs_before_any_catalog_or_build_import():
    source = Path(local_delivery.__file__).read_text(encoding='utf-8')
    section = source.split('def prepare(', 1)[1].split('\ndef upload(', 1)[0]
    assert section.index('_reject_registered_legacy_route(app)') < section.index('from catalog import VERIFIED_BUILD')
    assert section.index('_reject_registered_legacy_route(app)') < section.index('path = create(jobs, app, version)')


@pytest.mark.parametrize('app', ['izrota', 'kapcatch'])
def test_old_auto_draft_rejects_registered_before_sign_or_publish(tmp_path, monkeypatch, app):
    _register(tmp_path, app)
    monkeypatch.setattr(workflow, 'registry_path', lambda: tmp_path / 'local-state' / 'projects.json')
    from automatic_draft_pipeline import prepare
    jobs = tmp_path / 'jobs'
    with pytest.raises(ValueError, match='genel teknoloji tabanlı'):
        prepare(jobs, app, '1.0.0', tmp_path / 'signing.json',
                tmp_path / 'trust.pem', authorized=True)
    assert not jobs.exists()


def test_unregistered_legacy_delivery_without_verified_recipe_cannot_create_job(tmp_path, monkeypatch):
    monkeypatch.setattr(workflow, 'registry_path', lambda: tmp_path / 'empty.json')
    source = tmp_path / 'source'
    source.mkdir()
    entry = source / 'manifest.json'
    entry.write_text('{"manifest_version":3,"version":"1.2.3"}', encoding='utf-8')
    jobs = tmp_path / 'jobs'
    with pytest.raises(ValueError, match='doğrulanmış derleme tarifi yok'):
        local_delivery.prepare(jobs, 'e-okul-yardimcisi', '1.2.3', source, entry)
    assert not jobs.exists()
