import json
from pathlib import Path
import pytest

pytestmark = pytest.mark.usefixtures("registered_test_apps")

from tests.integration.test_transfer_inbox import kwargs
from transfer_quarantine import quarantine_transfer, TransferQuarantineError


def _stage(tmp_path):
    source = tmp_path / 'incoming'
    source.mkdir()
    params = kwargs(source)
    target = tmp_path / 'secure'
    target.mkdir()
    return params, target


def test_stages_verified_inbox_without_granting_trust(tmp_path):
    args, target = _stage(tmp_path)
    result = quarantine_transfer(inbox=args.pop('folder'), quarantine_parent=target, **args)
    staged = Path(result['quarantine_folder'])
    assert staged.is_dir()
    assert {f.name for f in staged.iterdir()} == {'transfer.json', 'test.xml', 'program.zip'}
    assert result['quarantined'] and not result['signing_allowed']
    assert not result['trusted_transport_verified']


def test_rejects_wrong_digest_without_persisting_file(tmp_path):
    args, target = _stage(tmp_path)
    args['trusted_artifact_sha256'] = '0'*64
    with pytest.raises(TransferQuarantineError):
        quarantine_transfer(inbox=args.pop('folder'), quarantine_parent=target, **args)
    assert list(target.iterdir()) == []


def test_disallows_target_under_inbox(tmp_path):
    args, _ = _stage(tmp_path)
    target = args['folder'] / 'quarantine'
    target.mkdir()
    with pytest.raises(TransferQuarantineError):
        quarantine_transfer(inbox=args.pop('folder'), quarantine_parent=target, **args)


def test_disallows_source_under_target(tmp_path):
    args, _ = _stage(tmp_path)
    with pytest.raises(TransferQuarantineError):
        quarantine_transfer(inbox=args.pop('folder'), quarantine_parent=tmp_path, **args)


def test_disallows_symlink_target(tmp_path):
    args, target = _stage(tmp_path)
    link = tmp_path / 'link'
    link.symlink_to(target, target_is_directory=True)
    with pytest.raises(TransferQuarantineError):
        quarantine_transfer(inbox=args.pop('folder'), quarantine_parent=link, **args)


def test_rejects_extra_input_file(tmp_path):
    args, target = _stage(tmp_path)
    (args['folder'] / 'extra.key').write_text('secret')
    with pytest.raises(TransferQuarantineError):
        quarantine_transfer(inbox=args.pop('folder'), quarantine_parent=target, **args)
    assert list(target.iterdir()) == []
