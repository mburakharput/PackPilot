"""The off-line bridge must not rely on the temporary GitHub extraction path."""
import hashlib
import shutil

import pytest

from delta_transaction import (prepare_transaction, apply_transaction,
                               confirm_healthy_and_cleanup, rollback_transaction, _read)
from delta_recovery import inspect_recovery_transactions


def _sha(data):
    return hashlib.sha256(data).hexdigest()


@pytest.fixture
def transaction(tmp_path):
    root, stage, jobs = (tmp_path / folder for folder in ('installed', 'download', 'jobs'))
    for folder in (root, stage, jobs):
        folder.mkdir()
    for folder, content in ((root, b'before'), (stage, b'after!')):
        (folder / 'themes').mkdir()
        (folder / 'themes' / 'visual.css').write_bytes(content)
    manifest = {'base_version': '1.3.24', 'version': '1.3.25', 'files': [{
        'path': 'themes/visual.css', 'old_sha256': _sha(b'before'),
        'new_sha256': _sha(b'after!'), 'size': 6,
    }]}
    tx = prepare_transaction(manifest, root, stage, jobs)
    return root, stage, jobs, tx


def test_offline_apply_survives_download_cleanup(transaction):
    root, stage, jobs, tx = transaction
    _, record = _read(tx)
    assert record['staged_root'] == str(tx / 'staged')
    shutil.rmtree(stage)
    apply_transaction(tx, stopped=True, approved=True)
    assert (root / 'themes' / 'visual.css').read_bytes() == b'after!'
    assert inspect_recovery_transactions(jobs, root)[0]['action'] == 'await-health'
    confirm_healthy_and_cleanup(tx, observed_version='1.3.25', healthy=True)
    assert not tx.exists()


def test_rollback_survives_download_cleanup(transaction):
    root, stage, jobs, tx = transaction
    shutil.rmtree(stage)
    apply_transaction(tx, stopped=True, approved=True)
    rollback_transaction(tx, stopped=True)
    assert (root / 'themes' / 'visual.css').read_bytes() == b'before'
    assert (tx / 'backup' / 'themes' / 'visual.css').exists()


def test_tampered_persistent_stage_fails_closed(transaction):
    root, stage, jobs, tx = transaction
    (tx / 'staged' / 'themes' / 'visual.css').write_bytes(b'evil!!')
    shutil.rmtree(stage)
    with pytest.raises(ValueError, match='bütünlüğü'):
        apply_transaction(tx, stopped=True, approved=True)
    assert (root / 'themes' / 'visual.css').read_bytes() == b'before'
    assert tx.exists()


def test_source_stage_is_not_dependent_or_destroyed(transaction):
    root, stage, jobs, tx = transaction
    assert (stage / 'themes' / 'visual.css').read_bytes() == b'after!'
    assert (tx / 'staged' / 'themes' / 'visual.css').read_bytes() == b'after!'
    assert tx.parent == jobs
