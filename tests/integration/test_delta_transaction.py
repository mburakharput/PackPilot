import hashlib
import os
from pathlib import Path
from unittest import mock

import pytest

from delta_transaction import (prepare_transaction, apply_transaction, rollback_transaction,
                               confirm_healthy_and_cleanup, cleanup_finished)


def sha(data):
    return hashlib.sha256(data).hexdigest()


@pytest.fixture
def sandbox(tmp_path):
    root, stage, transactions = (tmp_path / p for p in ('installed', 'staging', 'transactions'))
    for folder in (root, stage, transactions):
        folder.mkdir()
    files = []
    for name in ('resources/one.txt', 'themes/two.css'):
        old, new = ('old:' + name).encode(), ('new:' + name).encode()
        for folder, value in ((root, old), (stage, new)):
            path = folder / name
            path.parent.mkdir(parents=True)
            path.write_bytes(value)
        files.append(dict(path=name, old_sha256=sha(old), new_sha256=sha(new), size=len(new)))
    return root, stage, transactions, dict(base_version='1.3.24', version='1.3.25', files=files)


def test_success_requires_health_and_cleans(sandbox):
    root, stage, parent, manifest = sandbox
    tx = prepare_transaction(manifest, root, stage, parent)
    with pytest.raises(ValueError, match='onayı'):
        apply_transaction(tx, stopped=True)
    apply_transaction(tx, stopped=True, approved=True)
    assert (root/'resources/one.txt').read_bytes().startswith(b'new:')
    with pytest.raises(ValueError, match='sağlık'):
        confirm_healthy_and_cleanup(tx, observed_version='1.3.25')
    assert tx.exists()
    with pytest.raises(ValueError, match='sürüm'):
        confirm_healthy_and_cleanup(tx, observed_version='1.3.26', healthy=True)
    assert confirm_healthy_and_cleanup(tx, observed_version='1.3.25', healthy=True)
    assert not tx.exists()


def test_partial_write_failure_rolls_back(sandbox):
    root, stage, parent, manifest = sandbox
    tx = prepare_transaction(manifest, root, stage, parent)
    from delta_transaction import _replace
    calls = 0
    def partial(src, dest, digest):
        nonlocal calls
        calls += 1
        if calls == 2:
            raise OSError('simulated disk error')
        return _replace(src, dest, digest)
    with mock.patch('delta_transaction._replace', side_effect=partial):
        with pytest.raises(OSError):
            apply_transaction(tx, stopped=True, approved=True)
    for e in manifest['files']:
        assert sha((root/e['path']).read_bytes()) == e['old_sha256']
    assert tx.exists()
    cleanup_finished(tx)
    assert not tx.exists()


def test_manual_rollback_after_crash(sandbox):
    root, stage, parent, manifest = sandbox
    tx = prepare_transaction(manifest, root, stage, parent)
    apply_transaction(tx, stopped=True, approved=True)
    with pytest.raises(ValueError, match='kapalı'):
        rollback_transaction(tx)
    rollback_transaction(tx, stopped=True)
    for e in manifest['files']:
        assert sha((root/e['path']).read_bytes()) == e['old_sha256']
    cleanup_finished(tx)


def test_never_patch_python_or_executable(sandbox):
    root, stage, parent, manifest = sandbox
    for name in ('main.py', 'PackPilot.exe', 'update-policy.json', 'lib/engine.py'):
        manifest['files'][0]['path'] = name
        with pytest.raises(ValueError, match='ayrı kaynak'):
            prepare_transaction(manifest, root, stage, parent)


def test_base_modified_prevents_backup(sandbox):
    root, stage, parent, manifest = sandbox
    (root/'resources/one.txt').write_text('changed')
    with pytest.raises(ValueError, match='değişmiş'):
        prepare_transaction(manifest, root, stage, parent)
    assert not list(parent.iterdir())


def test_stage_modified_prevents_backup(sandbox):
    root, stage, parent, manifest = sandbox
    (stage/'resources/one.txt').write_text('tampered')
    with pytest.raises(ValueError, match='doğrulanamadı'):
        prepare_transaction(manifest, root, stage, parent)


def test_no_cleanup_before_success(sandbox):
    root, stage, parent, manifest = sandbox
    tx = prepare_transaction(manifest, root, stage, parent)
    with pytest.raises(ValueError, match='Tamamlanmamış'):
        cleanup_finished(tx)
    assert tx.exists()


def test_link_to_external_rejected(sandbox, tmp_path):
    root, stage, parent, manifest = sandbox
    (stage/'resources/one.txt').unlink()
    outside = tmp_path/'outside.txt'
    outside.write_text('some text')
    try:
        (stage/'resources/one.txt').symlink_to(outside)
    except OSError:
        pytest.skip('symlink creation restricted')
    with pytest.raises(ValueError, match='bağlantı'):
        prepare_transaction(manifest, root, stage, parent)


def test_external_modified_file_aborts_rollback(sandbox):
    root, stage, parent, manifest = sandbox
    tx = prepare_transaction(manifest, root, stage, parent)
    apply_transaction(tx, stopped=True, approved=True)
    (root/'resources/one.txt').write_text('external')
    with pytest.raises(ValueError, match='haricen'):
        rollback_transaction(tx, stopped=True)
    assert tx.exists()
