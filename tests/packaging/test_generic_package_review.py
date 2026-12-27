"""Shared package review: arbitrary versions, projects, formats, and safety gates."""
import hashlib, json, zipfile
from pathlib import Path
import pytest

@pytest.fixture(autouse=True)
def registered_review_fixtures(registered_test_apps, monkeypatch):
    import project_registry, github_sync, actions_setup_review
    registry = project_registry.registry_path()
    # Use the source name carried by the provenance; not a global catalogue.
    monkeypatch.setitem(github_sync.REPOSITORIES, "rundows", "test-owner/RunDows")
    project_registry.save_project(registry, {"id": "rundows", "name": "rundows",
        "repository": "test-owner/RunDows", "kind": "windows",
        "source_type": "github", "enabled": True}, replace=True)
    project_registry.save_project(registry, {"id": "izrota", "name": "izrota",
        "repository": "test-owner/izrota", "kind": "extension",
        "source_type": "github", "enabled": True}, replace=True)
    monkeypatch.setattr(actions_setup_review, "registry_path", lambda *args, **kwargs: registry)

from unittest.mock import patch
from actions_setup_review import stage_setup


def produce(tmp_path, *, app, app_name, version, name, kind='windows', broken=False):
    content=b'MZ package sample for offline review'
    digest=hashlib.sha256(content).hexdigest()
    archive=tmp_path/'candidate.zip'
    provenance={'app':app_name,'version':version,'commit':'b'*40,'sha256':'0'*64 if broken else digest}
    if kind=='extension': provenance['package']=name
    with zipfile.ZipFile(archive,'w') as z:
        z.writestr(name,content)
        z.writestr('build-provenance.json',json.dumps(provenance))
    report=tmp_path/'inspection.json'
    report.write_text(json.dumps({'application':app,'artifact_sha256':hashlib.sha256(archive.read_bytes()).hexdigest(),
        'trusted_source_verified':True,'provenance_commit_verified':True,'github_digest_verified':True,
        'published':False,'provenance_commit_relation':'verified_pr_merge','run_id':99,'commit':'a'*40,
        'provenance_commit':'b'*40}))
    return archive,report


def test_run_dows_generic_windows(tmp_path):
    archive,report=produce(tmp_path,app='rundows',app_name='RunDows',version='10.2.7',name='RunDows-10.2.7-Setup-x64.exe')
    result=stage_setup('rundows',archive,report,tmp_path/'review')
    assert result['version']=='10.2.7' and result['package_type']=='windows_setup'
    assert result['release_eligible'] is False


def test_extension_bundle_generic(tmp_path):
    archive,report=produce(tmp_path,app='izrota',app_name='izrota',version='2.8.3',name='izrota-2.8.3.crx',kind='extension')
    result=stage_setup('izrota',archive,report,tmp_path/'review')
    assert result['package_type']=='extension' and result['signature_verified'] is False


def test_extension_requires_declared_package(tmp_path):
    archive,report=produce(tmp_path,app='izrota',app_name='izrota',version='2.8.3',name='izrota-2.8.3.crx',kind='extension')
    with zipfile.ZipFile(archive,'r') as z:
        entries={n:z.read(n) for n in z.namelist()}
    obj=json.loads(entries['build-provenance.json']);obj.pop('package');entries['build-provenance.json']=json.dumps(obj).encode()
    with zipfile.ZipFile(archive,'w') as z:
        for n,v in entries.items():z.writestr(n,v)
    d=json.loads(report.read_text());d['artifact_sha256']=hashlib.sha256(archive.read_bytes()).hexdigest();report.write_text(json.dumps(d))
    with pytest.raises(ValueError,match='dosya adı'):stage_setup('izrota',archive,report,tmp_path/'review')


def test_generic_rejects_bad_checksum(tmp_path):
    archive,report=produce(tmp_path,app='rundows',app_name='RunDows',version='10.2.7',name='RunDows-10.2.7-Setup-x64.exe',broken=True)
    with pytest.raises(ValueError,match='SHA-256'):stage_setup('rundows',archive,report,tmp_path/'review')


def test_new_project_uses_registry(tmp_path):
    custom={'id':'new-test','kind':'windows','name':'NewTest','enabled':True}
    archive,report=produce(tmp_path,app='new-test',app_name='NewTest',version='3.4.5',name='NewTest-3.4.5-Setup-x64.exe')
    with patch('github_sync.repositories',return_value={'new-test':'owner/NewTest'}),patch('actions_setup_review.repositories',return_value={'new-test':'owner/NewTest'}),patch('project_registry.load',return_value=[custom]):
        result=stage_setup('new-test',archive,report,tmp_path/'review')
    assert result['setup_integrity_verified'] and not result['release_eligible']
