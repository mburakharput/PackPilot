"""Common job delivery must be name-independent and fail closed."""
import copy
from pathlib import Path
import pytest

import common_job_build
from build_receipt import sha256
from project_registry import save_project
import workflow


def sample(tmp_path, *, name='Arac', app='org.example.arac'):
    source = tmp_path / 'source'
    source.mkdir()
    file = source / f'{name}-1.2.3-Setup-x64.exe'
    payload = bytearray(192)
    payload[:2] = b'MZ'
    payload[0x3c:0x40] = (128).to_bytes(4, 'little')
    payload[128:132] = b'PE\x00\x00'
    file.write_bytes(payload)
    evidence = {'schema': 2, 'artifact': file.name, 'sha256': sha256(file), 'version': '1.2.3',
                'delivery': {'app_id': app, 'name': name, 'version': '1.2.3',
                             'format': 'setup', 'architecture': 'x64'},
                'signed': False, 'published': False}
    return file, evidence


@pytest.mark.parametrize('name,app', [('Kapcatch','kapcatch'),('ParaNoya','paranoya'),('Arac','org.example.arac')])
def test_schema2_staging_same_for_every_name(tmp_path, name, app):
    file, evidence = sample(tmp_path, name=name, app=app)
    artifact, result = common_job_build.stage_generic_candidate(
        file, tmp_path / 'out', app, '1.2.3', evidence, authorized=True)
    assert artifact.is_file() and result['schema'] == 2
    assert result['delivery']['app_id'] == app


@pytest.mark.parametrize('change', ['unapproved', 'schema', 'app', 'version', 'sha', 'signed', 'published'])
def test_generic_stage_rejects_bad_evidence_before_writing(tmp_path, change):
    file, evidence = sample(tmp_path)
    evidence = copy.deepcopy(evidence)
    app, version, authorized = 'org.example.arac', '1.2.3', True
    if change == 'unapproved': authorized = False
    elif change == 'schema': evidence['schema'] = 1
    elif change == 'app': app = 'other'
    elif change == 'version': version = '2.0.0'
    elif change == 'sha': evidence['sha256'] = 'f' * 64
    elif change == 'signed': evidence['signed'] = True
    elif change == 'published': evidence['published'] = True
    with pytest.raises(ValueError):
        common_job_build.stage_generic_candidate(file, tmp_path / 'out', app, version,
                                                 evidence, authorized=authorized)
    assert not (tmp_path / 'out').exists()


def test_registered_legacy_common_job_rejected_before_execution(tmp_path, monkeypatch):
    state = tmp_path / 'local-state'
    state.mkdir()
    save_project(state / 'projects.json', {'id': 'kapcatch', 'name': 'Kapcatch',
                 'repository': 'example/kapcatch', 'kind': 'windows'})
    monkeypatch.setattr(workflow, 'registry_path', lambda: state / 'projects.json')
    job = tmp_path / 'Jobs' / 'job-123'
    job.mkdir(parents=True)
    from recovery_storage import write
    write(job / '.job-owner.json', {'app':'kapcatch', 'version':'1.2.3'})
    with pytest.raises(ValueError, match='genel teknoloji tabanlı'):
        common_job_build.execute(job, authorized=True)
    assert not (job / 'job-state.json').exists()


def test_registered_workflow_delivery_uses_same_schema2_path(tmp_path, monkeypatch):
    source, evidence = sample(tmp_path, name='Kapcatch', app='kapcatch')
    registry = tmp_path / 'local-state'
    registry.mkdir()
    save_project(registry / 'projects.json', {'id':'kapcatch', 'name':'Kapcatch',
                 'repository':'example/kapcatch','kind':'windows'})
    monkeypatch.setattr(workflow, 'registry_path', lambda: registry / 'projects.json')
    artifact, result = workflow.registered_deliver_candidate(
        source, 'kapcatch', '1.2.3', tmp_path / 'out', evidence, authorized=True)
    assert artifact.name == source.name and result['schema'] == 2
    assert not result.get('signed') and not result.get('published')


def test_unregistered_workflow_delivery_rejects_without_output(tmp_path, monkeypatch):
    source, evidence = sample(tmp_path)
    monkeypatch.setattr(workflow, 'ROOT', tmp_path)
    with pytest.raises(ValueError, match='Uygulama kaydı bulunamadı'):
        workflow.registered_deliver_candidate(
            source, 'org.example.arac', '1.2.3', tmp_path / 'out', evidence, authorized=True)
    assert not (tmp_path / 'out').exists()
