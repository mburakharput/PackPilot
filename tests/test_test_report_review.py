import hashlib

import pytest

from github_sync import REPOSITORIES
from test_report_review import review_junit_report, TestReportError

APP = 'gh-test-owner-test-app'
COMMIT = 'a' * 40
GOOD = b'<testsuite tests="2" failures="0" errors="0" skipped="0"><testcase name="one"/><testcase name="two"/></testsuite>'


def inspect(tmp_path, data=GOOD, **changes):
    path = tmp_path / 'junit.xml'
    path.write_bytes(data)
    kwargs = dict(app=APP, commit=COMMIT, run_id=42, report_path=path,
                  expected_sha256=hashlib.sha256(data).hexdigest())
    kwargs.update(changes)
    return review_junit_report(**kwargs)


def test_valid_report_still_cannot_authorize_signing(tmp_path):
    result = inspect(tmp_path)
    assert result['tests_passed'] == 2
    assert not result['source_authenticity_verified']
    assert not result['signing_allowed']


@pytest.mark.parametrize('data', [
    b'<testsuite tests="1" failures="0" errors="0" skipped="0"><testcase><failure/></testcase></testsuite>',
    b'<testsuite tests="2" failures="0" errors="0" skipped="0"><testcase/></testsuite>',
    b'<testsuite tests="0" failures="0" errors="0" skipped="0"/>',
    b'<!DOCTYPE x [<!ENTITY p "hi">]><testsuite tests="1" failures="0" errors="0" skipped="0"><testcase/></testsuite>',
    b'<testsuite tests="1" failures="0" errors="0" skipped="1"><testcase><skipped/></testcase></testsuite>',
    b'<root/>',
])
def test_reject_untrusted_xml_content(tmp_path, data):
    with pytest.raises(TestReportError):
        inspect(tmp_path, data)


def test_reject_wrong_digest(tmp_path):
    with pytest.raises(TestReportError):
        inspect(tmp_path, expected_sha256='0' * 64)


def test_reject_symlink(tmp_path):
    target = tmp_path / 'real.xml'
    target.write_bytes(GOOD)
    path = tmp_path / 'link.xml'
    path.symlink_to(target)
    with pytest.raises(TestReportError):
        inspect(tmp_path, report_path=path)


def test_reject_wrong_identity(tmp_path):
    with pytest.raises(TestReportError):
        inspect(tmp_path, commit='BAD')


def test_reject_empty_minimum(tmp_path):
    with pytest.raises(TestReportError):
        inspect(tmp_path, min_tests=0)


@pytest.fixture(autouse=True)
def example_repository(monkeypatch):
    monkeypatch.setitem(REPOSITORIES, APP, 'test-owner/test-app')
