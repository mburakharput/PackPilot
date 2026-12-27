import json
import pytest
from tests.windows.test_common_windows_test_center import receipt_for
from windows_test_workspace import create_session, read_session, verify_session, describe, resume_package_session


def test_session_file_is_bound_to_receipt(tmp_path):
    artifact, receipt = receipt_for(tmp_path)
    source = tmp_path / 'receipt.json'
    source.write_text(json.dumps(receipt))
    destination = tmp_path / 'session.json'
    session = create_session(artifact, source, destination)
    assert read_session(destination)['artifact_sha256'] == receipt['sha256']
    assert len(session['checklist']) == 6
    assert 'Temiz kurulum' in describe(session)
    assert session['publish_allowed'] is False


def test_session_refuses_overwrite(tmp_path):
    artifact, receipt = receipt_for(tmp_path)
    source = tmp_path / 'receipt.json'
    source.write_text(json.dumps(receipt))
    target = tmp_path / 'session.json'
    create_session(artifact, source, target)
    with pytest.raises(FileExistsError):
        create_session(artifact, source, target)


def test_package_session_reuses_bound_record(tmp_path):
    artifact, receipt = receipt_for(tmp_path)
    source = tmp_path / 'receipt.json'
    source.write_text(json.dumps(receipt))
    session, target = resume_package_session(artifact, source)
    assert resume_package_session(artifact, source) == (session, target)
    assert session['publish_allowed'] is False
    target.write_text(json.dumps({**session, 'version': '9.9.9'}))
    with pytest.raises(ValueError, match='bu pakete ait değil'):
        resume_package_session(artifact, source)


def test_rejects_promoted_session(tmp_path):
    artifact, receipt = receipt_for(tmp_path)
    source = tmp_path / 'receipt.json'
    source.write_text(json.dumps(receipt))
    target = tmp_path / 'session.json'
    session = create_session(artifact, source, target)
    session['publish_allowed'] = True
    target.write_text(json.dumps(session))
    with pytest.raises(ValueError):
        read_session(target)


def test_rejects_missing_signed_evidence(tmp_path):
    artifact, receipt = receipt_for(tmp_path)
    source = tmp_path / 'receipt.json'
    source.write_text(json.dumps(receipt))
    with pytest.raises(ValueError):
        verify_session(artifact, source, tmp_path/'missing.json', tmp_path/'missing.sig', tmp_path/'missing.pub')
