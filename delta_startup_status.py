"""Read-only startup status for unfinished signed-resource delta transactions.

This module must never install, confirm health, clean backups, or initiate
rollback. A separately trusted Windows helper is required for those actions.
"""
from pathlib import Path
import os

from delta_recovery import inspect_recovery_transactions


def transaction_directory(*, local_appdata=None):
    """Dedicated per-user transaction directory, separate from Program Files.

    The path is not supplied by an untrusted release manifest or CLI switch.
    """
    if local_appdata is None:
        local_appdata = os.environ.get('LOCALAPPDATA')
    if not local_appdata:
        local_appdata = str(Path.home() / 'AppData' / 'Local')
    return Path(local_appdata) / 'PackPilot' / 'DeltaTransactions'


def startup_delta_status(installed_root, *, transaction_parent=None):
    """Get a fail-closed recovery summary without touching installed files.

    A missing work directory is normal for installations that have never used
    delta updates. Corrupt/unreadable records are blockers, not successes.
    """
    parent = Path(transaction_parent) if transaction_parent is not None else transaction_directory()
    if not parent.exists():
        return {'blocked': False, 'count': 0, 'message': '', 'entries': []}
    try:
        entries = inspect_recovery_transactions(parent, installed_root)
    except (OSError, ValueError, RuntimeError) as exc:
        return {'blocked': True, 'count': 0,
                'message': 'Hızlı güncelleme kurtarma kayıtları kontrol edilemedi. '
                           'Yeni hızlı kurulum durduruldu: ' + str(exc), 'entries': []}
    blockers = [item for item in entries if item['action'] != 'cleanup-eligible']
    if not blockers:
        return {'blocked': False, 'count': len(entries), 'message': '', 'entries': entries}
    categories = {item['action'] for item in blockers}
    if 'manual-inspection-required' in categories:
        detail = 'Geçersiz veya okunamayan işlem kaydı bulundu.'
    elif 'offline-recovery-required' in categories:
        detail = 'Yarım kalan güncelleme çevrimdışı kurtarma gerektiriyor.'
    elif 'await-health' in categories:
        detail = 'Önceki güncelleme açılış sağlık onayı bekliyor.'
    else:
        detail = 'Önceki hızlı güncelleme henüz uygulanmadı.'
    return {'blocked': True, 'count': len(blockers),
            'message': detail + ' Yedekler korunuyor; yeni hızlı güncelleme başlatılmayacak.',
            'entries': entries}
