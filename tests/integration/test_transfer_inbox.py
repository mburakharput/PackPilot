import pytest

pytestmark = pytest.mark.usefixtures("registered_test_apps")

from tests.integration.test_report_transfer import setup
from transfer_inbox import TransferInboxError, inspect_inbox


def kwargs(tmp_path):
    data = setup(tmp_path)
    import json
    m = json.loads(data['manifest_path'].read_text())
    return dict(folder=tmp_path, app=m['app'], commit=m['commit'], run_id=m['run_id'],
                trusted_report_sha256=data['trusted_report_sha256'],
                trusted_artifact_sha256=data['trusted_artifact_sha256'])


def test_valid_inbox_remains_untrusted(tmp_path):
    result = inspect_inbox(**kwargs(tmp_path))
    assert result['inbox_inspected']
    assert result['tests_passed'] == 1
    assert not result['signing_allowed']
    assert not result['trusted_transport_verified']


def test_wrong_expected_commit(tmp_path):
    args = kwargs(tmp_path)
    args['commit'] = 'b' * 40
    with pytest.raises(TransferInboxError):
        inspect_inbox(**args)


def test_wrong_expected_run(tmp_path):
    args = kwargs(tmp_path)
    args['run_id'] += 1
    with pytest.raises(TransferInboxError):
        inspect_inbox(**args)


def test_unexpected_extra_file(tmp_path):
    args = kwargs(tmp_path)
    (tmp_path / 'private.key').write_text('bad')
    with pytest.raises(TransferInboxError):
        inspect_inbox(**args)


def test_symlink_file(tmp_path):
    args = kwargs(tmp_path)
    (tmp_path / 'program.zip').unlink()
    (tmp_path / 'program.zip').symlink_to(tmp_path / 'test.xml')
    with pytest.raises(TransferInboxError):
        inspect_inbox(**args)


def test_symlink_directory(tmp_path):
    args = kwargs(tmp_path)
    alias = tmp_path.parent / 'alias'
    alias.symlink_to(tmp_path, target_is_directory=True)
    args['folder'] = alias
    with pytest.raises(TransferInboxError):
        inspect_inbox(**args)


def test_wrong_independent_digest(tmp_path):
    args = kwargs(tmp_path)
    args['trusted_artifact_sha256'] = '0' * 64
    with pytest.raises(TransferInboxError):
        inspect_inbox(**args)


def test_subdirectory_rejected(tmp_path):
    args = kwargs(tmp_path)
    (tmp_path / 'extra').mkdir()
    with pytest.raises(TransferInboxError):
        inspect_inbox(**args)
