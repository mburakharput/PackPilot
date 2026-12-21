import hashlib

from delta_startup_status import startup_delta_status, transaction_directory
from delta_transaction import prepare_transaction, apply_transaction


def sha(data):
    return hashlib.sha256(data).hexdigest()


def dirs(tmp_path):
    root, stage, txs = (tmp_path / name for name in ('installed', 'staging', 'transactions'))
    for path in (root, stage, txs):
        (path / 'themes').mkdir(parents=True) if path != txs else path.mkdir()
    (root / 'themes' / 'base.css').write_bytes(b'old')
    (stage / 'themes' / 'base.css').write_bytes(b'new')
    manifest = {'base_version': '1.3.24', 'version': '1.3.25', 'files': [
        {'path': 'themes/base.css', 'old_sha256': sha(b'old'),
         'new_sha256': sha(b'new'), 'size': 3}]}
    return root, stage, txs, manifest


def test_no_delta_folder_is_normal(tmp_path):
    root = tmp_path / 'installed'
    root.mkdir()
    result = startup_delta_status(root, transaction_parent=tmp_path / 'absent')
    assert result['blocked'] is False and result['count'] == 0


def test_prepared_transaction_blocks(tmp_path):
    root, stage, txs, doc = dirs(tmp_path)
    tx = prepare_transaction(doc, root, stage, txs)
    result = startup_delta_status(root, transaction_parent=txs)
    assert result['blocked'] and result['count'] == 1
    assert 'uygulanmadı' in result['message']
    assert tx.exists()


def test_pending_health_does_not_delete_backups(tmp_path):
    root, stage, txs, doc = dirs(tmp_path)
    tx = prepare_transaction(doc, root, stage, txs)
    apply_transaction(tx, stopped=True, approved=True)
    result = startup_delta_status(root, transaction_parent=txs)
    assert result['blocked'] and 'sağlık onayı' in result['message']
    assert (tx / 'backup' / 'themes' / 'base.css').read_bytes() == b'old'
    assert (root / 'themes' / 'base.css').read_bytes() == b'new'


def test_malformed_record_blocks(tmp_path):
    root, stage, txs, doc = dirs(tmp_path)
    bad = txs / 'packpilot-transaction-bad'
    bad.mkdir()
    (bad / 'transaction.json').write_text('{broken', encoding='utf-8')
    result = startup_delta_status(root, transaction_parent=txs)
    assert result['blocked'] and 'Geçersiz' in result['message']


def test_broken_recovery_directory_fails_closed(tmp_path):
    root = tmp_path / 'installed'
    root.mkdir()
    not_dir = tmp_path / 'work'
    not_dir.write_text('bad')
    assert startup_delta_status(root, transaction_parent=not_dir)['blocked']


def test_transaction_parent_not_inside_install(tmp_path):
    path = transaction_directory(local_appdata=str(tmp_path))
    assert path == tmp_path / 'PackPilot' / 'DeltaTransactions'


def test_ui_has_async_read_only_status_and_never_auto_commits():
    from pathlib import Path
    source = (Path(__file__).resolve().parents[1] / 'src/ui/app_update_panel.py').read_text(encoding='utf-8')
    assert 'class DeltaStartupWorker' in source
    assert 'self.delta_recovery_blocked' in source
    assert 'self.delta_recovery_notice' in source
    assert 'confirm_startup_health(' not in source
    assert 'apply_after_shutdown(' not in source
