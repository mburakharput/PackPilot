"""Fail-closed, read-only recovery inventory for offline PackPilot delta operations.

This module intentionally never claims a pending transaction is installed, and
never deletes backups. A trusted Windows updater can display this inventory and
select an explicit recovery action after the installed process has exited.
"""
from pathlib import Path

from delta_transaction import _read
from secure_update import no_links

MAX_TRANSACTION_SCAN = 128


def inspect_recovery_transactions(transaction_parent, installed_root):
    """Inspect only direct transaction children for one exact installation.

    Unknown, malformed and linked entries are reported rather than followed.
    The return value is informational only, not an install/rollback capability.
    """
    parent = no_links(transaction_parent)
    root = no_links(installed_root)
    if not parent.is_dir() or not root.is_dir():
        raise ValueError('Kurtarma veya kurulum klasörü bulunamadı')
    if parent == root or parent in root.parents or root in parent.parents:
        raise ValueError('Kurtarma klasörü kurulumdan ayrı olmalı')
    children = sorted(parent.iterdir(), key=lambda item: item.name.casefold())
    if len(children) > MAX_TRANSACTION_SCAN:
        raise ValueError('Kurtarma işlem sayısı güvenli sınırı aşıyor')
    results = []
    for child in children:
        if not child.name.startswith('packpilot-transaction-'):
            continue
        try:
            safe_child = no_links(child)
            if not safe_child.is_dir() or safe_child.parent != parent:
                raise ValueError('Güvenli işlem klasörü değil')
            tx, data = _read(safe_child)
            if no_links(data['installed_root']) != root:
                # Never expose a different installation's pending transaction.
                continue
            state = data['state']
            action = ('await-health' if state == 'pending_health' else
                      'offline-recovery-required' if state in ('applying', 'rollback') else
                      'cleanup-eligible' if state in ('committed', 'rolled_back') else
                      'prepared-not-applied')
            results.append({'transaction': str(tx), 'state': state,
                            'base_version': data['base_version'],
                            'version': data['version'], 'action': action})
        except (OSError, ValueError, KeyError, TypeError, RuntimeError):
            results.append({'transaction': str(child), 'state': 'invalid',
                            'action': 'manual-inspection-required'})
    return results


def assert_no_incomplete_transaction(transaction_parent, installed_root):
    """Prevent a second install while any unresolved transaction exists."""
    entries = inspect_recovery_transactions(transaction_parent, installed_root)
    blockers = [e for e in entries if e['action'] != 'cleanup-eligible']
    if blockers:
        raise ValueError('Önceki hızlı güncelleme tamamlanmamış; yeni işlem engellendi')
    return True
