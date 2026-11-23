import hashlib
from pathlib import Path

from delta_health import acknowledge_ready_application
from delta_transaction import apply_transaction, prepare_transaction


def sha(data):
    return hashlib.sha256(data).hexdigest()


def fixture(tmp_path):
    root, staged, parent = (tmp_path / x for x in ('installed', 'staged', 'tx'))
    for path in (root, staged):
        (path / 'themes').mkdir(parents=True)
    parent.mkdir()
    (root / 'themes' / 'one.css').write_bytes(b'old')
    (staged / 'themes' / 'one.css').write_bytes(b'new')
    manifest = {'base_version': '1.0', 'version': '1.1', 'files': [{
        'path': 'themes/one.css', 'old_sha256': sha(b'old'),
        'new_sha256': sha(b'new'), 'size': 3}]}
    tx = prepare_transaction(manifest, root, staged, parent)
    apply_transaction(tx, stopped=True, approved=True)
    return root, parent, tx


def test_confirm_after_real_ui_and_matching_runtime_version(tmp_path):
    root, parent, tx = fixture(tmp_path)
    outcome = acknowledge_ready_application(root, '1.1', app_visible=True,
          ui_initialized=True, transaction_parent=parent)
    assert outcome['confirmed'] is True
    assert not tx.exists()
    assert (root / 'themes' / 'one.css').read_bytes() == b'new'


def test_wrong_runtime_version_preserves_rollback_backup(tmp_path):
    root, parent, tx = fixture(tmp_path)
    result = acknowledge_ready_application(root, '1.0', app_visible=True,
          ui_initialized=True, transaction_parent=parent)
    assert not result['confirmed']
    assert tx.exists() and (tx / 'backup' / 'themes' / 'one.css').read_bytes() == b'old'


def test_hidden_window_never_confirms(tmp_path):
    root, parent, tx = fixture(tmp_path)
    result = acknowledge_ready_application(root, '1.1', app_visible=False,
          ui_initialized=True, transaction_parent=parent)
    assert not result['confirmed'] and tx.exists()


def test_corrupt_other_transaction_blocks_confirmation(tmp_path):
    root, parent, tx = fixture(tmp_path)
    bad = parent / 'packpilot-transaction-corrupt'
    bad.mkdir()
    (bad / 'transaction.json').write_text('{bad', encoding='utf-8')
    result = acknowledge_ready_application(root, '1.1', app_visible=True,
          ui_initialized=True, transaction_parent=parent)
    assert not result['confirmed'] and tx.exists()


def test_installed_tampering_cannot_confirm(tmp_path):
    root, parent, tx = fixture(tmp_path)
    (root / 'themes' / 'one.css').write_bytes(b'tampered')
    import pytest
    with pytest.raises(ValueError):
        acknowledge_ready_application(root, '1.1', app_visible=True,
            ui_initialized=True, transaction_parent=parent)
    assert tx.exists()


def test_no_pending_transaction_is_safe(tmp_path):
    root = tmp_path / 'installed'
    root.mkdir()
    result = acknowledge_ready_application(root, '1.0', app_visible=True,
          ui_initialized=True, transaction_parent=tmp_path / 'nonexistent')
    assert not result['confirmed']


def test_main_only_acknowledges_in_frozen_gui_lifecycle():
    source = (Path(__file__).resolve().parents[1] / 'main.py').read_text(encoding='utf-8')
    assert "if getattr(sys, 'frozen', False):" in source
    assert 'QTimer.singleShot(1500, _acknowledge_delta_after_ui_ready)' in source
    assert 'window.isVisible()' in source
    assert 'window.centralWidget() is not None' in source
