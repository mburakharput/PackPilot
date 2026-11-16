import json
import pytest
from support_report import build, save


def test_report_excludes_arbitrary_secrets_and_paths():
    secrets = ['ghp_ABC123TOPSECRET', 'password=verysecret', 'C:/Users/private/project',
               '-----BEGIN ' + 'PRIVATE KEY-----', 'totally-unrecognizable-secret']
    report = build('1.3.22', 'generic-project', 1,
                   [*secrets, 'WinError 5: ' + secrets[0], 'App.ts(7): error TS2339'])
    serialized = json.dumps(report)
    assert not any(secret in serialized for secret in secrets)
    assert report['error_codes'] == ['TS2339', 'WINERROR 5']
    assert report['release_authorized'] is False


def test_plain_invalid_application_name_is_not_exported():
    assert build('1.3.22', 'secret token/name', 1)['application'] == 'custom-project'


def test_support_export_cannot_overwrite_existing_file(tmp_path):
    target = tmp_path / 'report.json'
    report = build('1.3.22', 'generic-project', 1)
    save(target, report)
    assert json.loads(target.read_text()) == report
    with pytest.raises(FileExistsError):
        save(target, report)


def test_bad_job_does_not_become_verified_evidence(tmp_path):
    report = build('1.3.22', 'generic-project', 0, job=tmp_path)
    assert report['evidence_status'] == 'verification-failed'
    assert report['verified_steps'] == []
