import hashlib
import json
import zipfile
from pathlib import Path

import pytest
pytestmark = pytest.mark.usefixtures('registered_sample_projects')

from actions_setup_review import stage_setup


def fixture(tmp_path, *, corrupt=False, version='2026.11.02.1'):
    data=b'MZ-setup-content'
    sha=hashlib.sha256(data).hexdigest()
    archive=tmp_path/'candidate.zip'
    provenance={'app':'Mizansen','version':version,'commit':'b'*40,'sha256':sha}
    with zipfile.ZipFile(archive,'w') as out:
        out.writestr(f'Mizansen-{version}-Setup-x64.exe',b'wrong' if corrupt else data)
        out.writestr('build-provenance.json',json.dumps(provenance))
    digest=hashlib.sha256(archive.read_bytes()).hexdigest()
    report=tmp_path/'inspection.json'
    report.write_text(json.dumps({'application':'mizansen','published':False,'run_id':66,
                'commit':'a'*40,'provenance_commit':'b'*40,'artifact_sha256':digest,
                'trusted_source_verified':True,'provenance_commit_verified':True,
                'github_digest_verified':True,'provenance_commit_relation':'verified_pr_merge'}))
    return archive,report


def test_review_stages_installer_without_signing(tmp_path):
    archive,report=fixture(tmp_path)
    result=stage_setup('mizansen',archive,report,tmp_path/'staged')
    assert result['setup_integrity_verified'] is True
    assert result['release_eligible'] is False
    assert result['managed_job_evidence_created'] is False
    assert (tmp_path/'staged'/'build-provenance.json').is_file()
    assert (tmp_path/'staged'/'Mizansen-2026.11.02.1-Setup-x64.exe').is_file()


def test_review_rejects_changed_installer(tmp_path):
    archive,report=fixture(tmp_path,corrupt=True)
    with pytest.raises(ValueError,match='SHA-256'):
        stage_setup('mizansen',archive,report,tmp_path/'staged')
    assert not (tmp_path/'staged').exists()


def test_review_accepts_new_version_without_hardcoding(tmp_path):
    archive,report=fixture(tmp_path,version='2026.11.03.1')
    result=stage_setup('mizansen',archive,report,tmp_path/'staged')
    assert result['version']=='2026.11.03.1'


def test_review_rejects_undocumented_source(tmp_path):
    archive,report=fixture(tmp_path)
    d=json.loads(report.read_text());d['trusted_source_verified']=False
    report.write_text(json.dumps(d))
    with pytest.raises(ValueError,match='doğrulanmış'):
        stage_setup('mizansen',archive,report,tmp_path/'staged')


def test_review_uses_incremented_folder_without_overwrite(tmp_path):
    archive,report=fixture(tmp_path)
    dest=tmp_path/'staged';dest.mkdir()
    (dest/'important.txt').write_text('keep me')
    result=stage_setup('mizansen',archive,report,dest)
    assert result['directory']==str(tmp_path/'staged-2')
    assert (dest/'important.txt').read_text()=='keep me'
    result2=stage_setup('mizansen',archive,report,dest)
    assert result2['directory']==str(tmp_path/'staged-3')

def test_review_rejects_symlink_destination(tmp_path):
    archive,report=fixture(tmp_path)
    target=tmp_path/'target';target.mkdir()
    link=tmp_path/'staged'
    try:
        link.symlink_to(target, target_is_directory=True)
    except (OSError,NotImplementedError):
        pytest.skip('symlink unavailable')
    with pytest.raises(ValueError,match='bağlantı'):
        stage_setup('mizansen',archive,report,link)


def test_review_uses_matching_verified_receipt_instead_of_stale_selected_one(tmp_path):
    archive, report = fixture(tmp_path)
    verified = json.loads(report.read_text())
    stale = {**verified, 'trusted_source_verified': False, 'provenance_commit_verified': False}
    report.write_text(json.dumps(stale))
    (tmp_path / 'mizansen-actions-66-inspection.json').write_text(json.dumps(verified))
    result = stage_setup('mizansen', archive, report, tmp_path / 'staged')
    assert result['setup_integrity_verified'] is True
    assert result['release_eligible'] is False


def test_review_rejects_receipt_for_different_zip(tmp_path):
    archive, report = fixture(tmp_path)
    data = json.loads(report.read_text())
    data['artifact_sha256'] = '0' * 64
    report.write_text(json.dumps(data))
    with pytest.raises(ValueError, match='doğrulanmış'):
        stage_setup('mizansen', archive, report, tmp_path / 'staged')


def test_review_writes_non_authorizing_cross_project_evidence_inventory(tmp_path):
    archive, report = fixture(tmp_path)
    result = stage_setup('mizansen', archive, report, tmp_path / 'staged')
    evidence = json.loads((tmp_path / 'staged' / 'evidence-index.json').read_text())
    assert result['evidence_index'] == 'evidence-index.json'
    assert evidence['artifact_sha256'] == hashlib.sha256(archive.read_bytes()).hexdigest()
    assert evidence['package_sha256'] == result['installer_sha256']
    assert evidence['app'] == 'mizansen'
    assert evidence['files'][0]['name'] == 'build-provenance.json'
    assert evidence['managed_job_evidence_created'] is False
    assert evidence['independent_build_attestation_verified'] is False
    assert evidence['release_eligible'] is False

def test_evidence_inventory_does_not_create_managed_job(tmp_path):
    archive, report = fixture(tmp_path)
    result = stage_setup('mizansen', archive, report, tmp_path / 'review')
    folder = Path(result['directory'])
    assert not (folder / 'job-state.json').exists()
    assert not (folder / '.job-owner.json').exists()
