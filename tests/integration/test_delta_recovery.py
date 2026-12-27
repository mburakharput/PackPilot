import hashlib
from pathlib import Path

import pytest

from delta_recovery import inspect_recovery_transactions, assert_no_incomplete_transaction
from delta_transaction import (prepare_transaction, apply_transaction, rollback_transaction,
                               _read, _state)


def _sha(data):
    return hashlib.sha256(data).hexdigest()


@pytest.fixture
def recovery(tmp_path):
    root, stage, work = (tmp_path / n for n in ('installed', 'staged', 'transactions'))
    for directory in (root, stage, work):
        directory.mkdir()
    for directory, content in ((root, b'old'), (stage, b'new')):
        (directory / 'themes').mkdir()
        (directory / 'themes' / 'base.css').write_bytes(content)
    doc = {'base_version': '1.3.24', 'version': '1.3.25', 'files': [
        {'path': 'themes/base.css', 'old_sha256': _sha(b'old'),
         'new_sha256': _sha(b'new'), 'size': 3}]}
    return root, stage, work, doc


def test_prepared_transaction_is_not_silently_ignored(recovery):
    root, stage, work, doc = recovery
    tx = prepare_transaction(doc, root, stage, work)
    entries = inspect_recovery_transactions(work, root)
    assert entries == [{'transaction': str(tx), 'state': 'prepared',
                        'base_version': '1.3.24', 'version': '1.3.25',
                        'action': 'prepared-not-applied'}]
    with pytest.raises(ValueError, match='tamamlanmamış'):
        assert_no_incomplete_transaction(work, root)
    assert (root / 'themes/base.css').read_bytes() == b'old'


def test_applied_transaction_waits_for_health(recovery):
    root, stage, work, doc = recovery
    tx = prepare_transaction(doc, root, stage, work)
    apply_transaction(tx, stopped=True, approved=True)
    assert inspect_recovery_transactions(work, root)[0]['action'] == 'await-health'
    with pytest.raises(ValueError, match='tamamlanmamış'):
        assert_no_incomplete_transaction(work, root)


def test_failed_transaction_is_not_cleaned(recovery):
    root, stage, work, doc = recovery
    tx = prepare_transaction(doc, root, stage, work)
    _, data = _read(tx)
    _state(tx, data, 'applying')
    assert inspect_recovery_transactions(work, root)[0]['action'] == 'offline-recovery-required'
    assert tx.exists()


def test_finished_transaction_allows_future_operation(recovery):
    root, stage, work, doc = recovery
    tx = prepare_transaction(doc, root, stage, work)
    apply_transaction(tx, stopped=True, approved=True)
    rollback_transaction(tx, stopped=True)
    assert inspect_recovery_transactions(work, root)[0]['action'] == 'cleanup-eligible'
    assert assert_no_incomplete_transaction(work, root)
    assert tx.exists()  # inspection never removes backups


def test_unrelated_directory_ignored(recovery):
    root, stage, work, doc = recovery
    (work / 'random-other').mkdir()
    assert inspect_recovery_transactions(work, root) == []


def test_malformed_transaction_is_blocking_not_trusted(recovery):
    root, stage, work, doc = recovery
    bad = work / 'packpilot-transaction-bad'
    bad.mkdir()
    (bad / 'transaction.json').write_text('{broken', encoding='utf-8')
    assert inspect_recovery_transactions(work, root)[0]['state'] == 'invalid'
    with pytest.raises(ValueError, match='tamamlanmamış'):
        assert_no_incomplete_transaction(work, root)


def test_other_install_not_mixed(recovery, tmp_path):
    root, stage, work, doc = recovery
    prepare_transaction(doc, root, stage, work)
    second = tmp_path / 'other-install'
    second.mkdir()
    assert inspect_recovery_transactions(work, second) == []


def test_reject_overlapping_work_and_install(recovery):
    root, stage, work, doc = recovery
    with pytest.raises(ValueError, match='ayrı'):
        inspect_recovery_transactions(root, root)


def test_reject_missing_directory(recovery, tmp_path):
    root, stage, work, doc = recovery
    with pytest.raises(ValueError, match='bulunamadı'):
        inspect_recovery_transactions(tmp_path / 'missing', root)


def test_reject_linked_transaction_directory(recovery, tmp_path):
    root, stage, work, doc = recovery
    external = tmp_path / 'external'
    external.mkdir()
    link = work / 'packpilot-transaction-link'
    try:
        link.symlink_to(external, target_is_directory=True)
    except OSError:
        pytest.skip('Links unavailable')
    entries = inspect_recovery_transactions(work, root)
    assert len(entries) == 1 and entries[0]['state'] == 'invalid'


def test_reject_oversized_inventory(recovery):
    root, stage, work, doc = recovery
    for i in range(129):
        (work / f'other-{i}').mkdir()
    with pytest.raises(ValueError, match='sınırı'):
        inspect_recovery_transactions(work, root)


def test_second_transaction_refused_until_prior_resolved(recovery):
    root, stage, work, doc = recovery
    first = prepare_transaction(doc, root, stage, work)
    with pytest.raises(ValueError, match='tamamlanmamış'):
        prepare_transaction(doc, root, stage, work)
    assert first.exists()
    assert len(list(work.iterdir())) == 1
