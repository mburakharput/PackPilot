import hashlib
import json

import pytest

pytestmark = pytest.mark.usefixtures("registered_test_apps")

from github_sync import REPOSITORIES
from report_transfer import ReportTransferError, prepare_transfer, receive_transfer

XML = b'<testsuite tests="1" failures="0" errors="0" skipped="0"><testcase name="ok"/></testsuite>'


def setup(tmp_path):
    app = next(iter(REPOSITORIES))
    report = tmp_path / 'test.xml'
    report.write_bytes(XML)
    artifact = tmp_path / 'program.zip'
    artifact.write_bytes(b'example artifact')
    manifest = prepare_transfer(app=app, commit='a' * 40, run_id=42,
                                report_path=report, artifact_path=artifact)
    path = tmp_path / 'transfer.json'
    path.write_text(json.dumps(manifest), encoding='utf-8')
    return {'manifest_path': path, 'report_path': report, 'artifact_path': artifact,
            'trusted_report_sha256': hashlib.sha256(XML).hexdigest(),
            'trusted_artifact_sha256': hashlib.sha256(b'example artifact').hexdigest()}


def test_valid_transfer_still_cannot_sign(tmp_path):
    result = receive_transfer(**setup(tmp_path))
    assert result['tests_passed'] == 1
    assert not result['signing_allowed']
    assert not result['source_authenticity_verified']


def test_untrusted_manifest_digest_cannot_authorize(tmp_path):
    args = setup(tmp_path)
    args['trusted_report_sha256'] = '0' * 64
    with pytest.raises(ReportTransferError):
        receive_transfer(**args)


def test_report_tamper_rejected(tmp_path):
    args = setup(tmp_path)
    args['report_path'].write_bytes(XML + b' ')
    with pytest.raises(ValueError):
        receive_transfer(**args)


def test_artifact_tamper_rejected(tmp_path):
    args = setup(tmp_path)
    args['artifact_path'].write_bytes(b'changed')
    with pytest.raises(ReportTransferError):
        receive_transfer(**args)


def test_privilege_smuggling_rejected(tmp_path):
    args = setup(tmp_path)
    manifest = json.loads(args['manifest_path'].read_text())
    manifest['signing_allowed'] = True
    args['manifest_path'].write_text(json.dumps(manifest))
    with pytest.raises(ReportTransferError):
        receive_transfer(**args)


def test_wrong_commit_rejected_on_generation(tmp_path):
    args = setup(tmp_path)
    with pytest.raises(ReportTransferError):
        prepare_transfer(app=next(iter(REPOSITORIES)), commit='bad', run_id=42,
                         report_path=args['report_path'], artifact_path=args['artifact_path'])


def test_symlink_report_rejected(tmp_path):
    args = setup(tmp_path)
    link = tmp_path / 'linked.xml'
    link.symlink_to(args['report_path'])
    with pytest.raises(ReportTransferError):
        prepare_transfer(app=next(iter(REPOSITORIES)), commit='a' * 40, run_id=42,
                         report_path=link, artifact_path=args['artifact_path'])


def test_untrusted_manifest_must_be_explicit(tmp_path):
    args = setup(tmp_path)
    manifest = json.loads(args['manifest_path'].read_text())
    manifest['untrusted_transfer'] = False
    args['manifest_path'].write_text(json.dumps(manifest))
    with pytest.raises(ReportTransferError):
        receive_transfer(**args)
