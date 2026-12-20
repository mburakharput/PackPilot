"""Fail-closed application-startup acknowledgement of a resource delta.

This is a *health acknowledgement*, not a delta installation capability.  It
cannot promote a resource-only patch to a new application version: a real
runtime/version change is mandatory before the transaction may commit.
"""
from pathlib import Path

from delta_recovery import inspect_recovery_transactions
from delta_startup_status import transaction_directory
from delta_windows_bridge import confirm_startup_health
from secure_update import no_links


def acknowledge_ready_application(installed_root, runtime_version, *,
                                  app_visible=False, ui_initialized=False,
                                  transaction_parent=None):
    """Confirm at most one matching pending transaction after actual UI startup.

    A different process, development checkout, still-hidden window, missing
    runtime version or mismatching transaction version cannot give approval.
    Invalid and unrelated transactions are never deleted or repaired here.
    """
    root = no_links(installed_root)
    if not root.is_dir():
        raise ValueError('Kurulum klasörü bulunamadı')
    if not (app_visible and ui_initialized):
        return {'confirmed': False, 'reason': 'Arayüzün hazır olması bekleniyor'}
    if not isinstance(runtime_version, str) or not runtime_version.strip():
        return {'confirmed': False, 'reason': 'Çalışan uygulama sürümü doğrulanamadı'}
    parent = Path(transaction_parent) if transaction_parent is not None else transaction_directory()
    if not parent.exists():
        return {'confirmed': False, 'reason': 'Bekleyen güncelleme yok'}
    entries = inspect_recovery_transactions(parent, root)
    pending = [entry for entry in entries if entry['action'] == 'await-health']
    if not pending:
        return {'confirmed': False, 'reason': 'Sağlık onayı bekleyen güncelleme yok'}
    # No action when any other transaction is present.  Do not assume the
    # untrusted on-disk list is a trustworthy application update request.
    if len(pending) != 1 or len(entries) != 1:
        return {'confirmed': False, 'reason': 'Birden fazla veya geçersiz güncelleme kaydı var'}
    record = pending[0]
    if record['version'] != runtime_version:
        return {'confirmed': False, 'reason': 'Çalışan sürüm güncelleme hedefiyle eşleşmiyor'}
    # This double-checks the installed root and every installed file SHA-256
    # before deleting the rollback backup.
    confirm_startup_health(record['transaction'], installed_root=root,
                           observed_version=runtime_version, ui_ready=True)
    return {'confirmed': True, 'version': runtime_version}
