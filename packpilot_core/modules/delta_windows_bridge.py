"""Windows-only offline delta application bridge (not wired to the GUI).

The caller must be a trusted, shipped helper, already authorized by the user,
with a transaction built from a verified Ed25519 delta manifest.  This module
never obtains approval from a command-line switch, downloads files, or patches
PackPilot executables or Python modules. The trusted launcher is not shipped in
this revision; do not invoke from the running app.
"""
from contextlib import contextmanager
from pathlib import Path
import os
import subprocess

from delta_transaction import (apply_transaction, rollback_transaction,
                               confirm_healthy_and_cleanup, cleanup_finished, _read)
from secure_update import no_links

def _windows():
    return os.name == 'nt'


WAIT_OBJECT_0 = 0
WAIT_TIMEOUT = 0x102
SYNCHRONIZE = 0x00100000


def wait_for_parent_exit(parent_pid, *, timeout_ms=120_000, kernel=None):
    """Pin the Windows process object before waiting; PID reuse is irrelevant.

    An absent or inaccessible process is deliberately not considered proof of
    shutdown.  The helper must have started while the parent was still alive.
    """
    if not _windows():
        raise RuntimeError('Hızlı güncelleme Windows işlemi gerektirir')
    if type(parent_pid) is not int or parent_pid <= 0 or parent_pid == os.getpid():
        raise ValueError('Beklenecek uygulama işlem kimliği geçersiz')
    if type(timeout_ms) is not int or not 1 <= timeout_ms <= 300_000:
        raise ValueError('Uygulama kapanma zaman aşımı geçersiz')
    if kernel is None:
        import ctypes
        from ctypes import wintypes
        kernel = ctypes.WinDLL('kernel32', use_last_error=True)
        kernel.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
        kernel.OpenProcess.restype = wintypes.HANDLE
        kernel.WaitForSingleObject.argtypes = [wintypes.HANDLE, wintypes.DWORD]
        kernel.WaitForSingleObject.restype = wintypes.DWORD
        kernel.CloseHandle.argtypes = [wintypes.HANDLE]
        kernel.CloseHandle.restype = wintypes.BOOL
    handle = kernel.OpenProcess(SYNCHRONIZE, False, parent_pid)
    if not handle:
        raise OSError('Uygulama işlemi güvenle izlenemiyor; delta uygulanmadı')
    try:
        outcome = kernel.WaitForSingleObject(handle, timeout_ms)
        if outcome == WAIT_TIMEOUT:
            raise TimeoutError('PackPilot kapanmadı; hızlı güncelleme uygulanmadı')
        if outcome != WAIT_OBJECT_0:
            raise OSError('Windows işlem bekleme doğrulaması başarısız')
        return True
    finally:
        kernel.CloseHandle(handle)


@contextmanager
def _exclusive_transaction_lock(tx):
    """Simple process-exclusion lock, held through the final file replacement.

    Does not grant administrative privileges. Uses Windows msvcrt locking; no
    unsupported POSIX fallback that might imply a verified Windows install.
    """
    if not _windows():
        raise RuntimeError('Windows işlem kilidi gerekli')
    import msvcrt
    path = no_links(Path(tx) / 'delta-install.lock')
    with path.open('a+b') as stream:
        stream.seek(0)
        stream.write(b'1')
        stream.flush()
        stream.seek(0)
        try:
            msvcrt.locking(stream.fileno(), msvcrt.LK_NBLCK, 1)
        except OSError as exc:
            raise RuntimeError('Bu hızlı güncelleme üzerinde başka bir işlem çalışıyor') from exc
        try:
            yield
        finally:
            stream.seek(0)
            msvcrt.locking(stream.fileno(), msvcrt.LK_UNLCK, 1)


def validate_restart_executable(transaction_dir, executable):
    """Only relaunch the already installed EXE, not an executable from staging."""
    _, data = _read(transaction_dir)
    root = no_links(data['installed_root'])
    target = no_links(executable)
    if target.parent != root or target.suffix.lower() != '.exe' or not target.is_file():
        raise ValueError('Yeniden başlatılacak EXE kurulumun güvenilir kökünde olmalı')
    if any(e['path'].casefold() == target.name.casefold() for e in data['files']):
        raise ValueError('Çalıştırılabilir dosya delta içinde olamaz')
    return target


def apply_after_shutdown(transaction_dir, parent_pid, installed_executable, *,
                         approved=False, timeout_ms=120_000, kernel=None,
                         restart=subprocess.Popen):
    """Apply after pinned parent exit; restart installed app; await app health.

    Important: not an update entry point exposed to the UI or release channel.
    The trusted launcher must independently verify the signed delta and caller
    authorization before invoking this function. The healthy app, not this
    helper, must later call ``confirm_startup_health``.
    """
    if not approved:
        raise ValueError('Hızlı güncelleme için açık kullanıcı onayı gerekli')
    if not _windows():
        raise RuntimeError('Hızlı güncelleme yalnızca Windows üzerinde uygulanır')
    tx, data = _read(transaction_dir)
    exe = validate_restart_executable(tx, installed_executable)
    # Pin a real process handle before any modification.
    wait_for_parent_exit(parent_pid, timeout_ms=timeout_ms, kernel=kernel)
    with _exclusive_transaction_lock(tx):
        # apply_transaction also checks current installed hashes and the stage.
        apply_transaction(tx, stopped=True, approved=True)
        try:
            child = restart([str(exe)], cwd=str(no_links(data['installed_root'])),
                            close_fds=True)
            if child is None or type(child.pid) is not int or child.pid <= 0:
                raise RuntimeError('Yeniden başlatma doğrulanamadı')
        except Exception:
            rollback_transaction(tx, stopped=True)
            raise
    return {'state': 'pending_health', 'pid': child.pid, 'transaction': str(tx),
            'version': data['version']}


def confirm_startup_health(transaction_dir, *, installed_root, observed_version,
                           ui_ready=False):
    """Called by trusted app after initialization, never by the update helper.

    Prevent a different installation's startup from acknowledging the update.
    Readiness must be supplied by PackPilot's actual startup lifecycle.
    """
    tx, data = _read(transaction_dir)
    if no_links(installed_root) != no_links(data['installed_root']):
        raise ValueError('Sağlık onayı farklı bir kurulumdan geldi')
    return confirm_healthy_and_cleanup(tx, observed_version=observed_version,
                                       healthy=ui_ready)


def recover_failed_startup(transaction_dir, parent_pid, *, kernel=None):
    """Rollback a pending health transaction only after parent process exits."""
    tx, data = _read(transaction_dir)
    if data['state'] not in ('applying', 'pending_health', 'rollback'):
        raise ValueError('Kurtarılacak hızlı güncelleme yok')
    wait_for_parent_exit(parent_pid, kernel=kernel)
    with _exclusive_transaction_lock(tx):
        rollback_transaction(tx, stopped=True)
    return True


def monitor_restarted_application(transaction_dir, child_pid, *, kernel=None,
                                  timeout_ms=120_000):
    """Observe the restarted process, without ever touching files while it runs.

    Intended for a trusted, already-running offline Windows helper.  The app
    can confirm health and remove the transaction while it is running.  If the
    child exits *before* that confirmation, roll back offline.  A timeout is
    NOT shutdown proof and leaves all backups intact for manual recovery.
    This helper does not grant install approval or ship a new updater EXE.
    """
    if not _windows():
        raise RuntimeError('Hızlı güncelleme izleme Windows gerektirir')
    tx = no_links(transaction_dir)
    # An existing, valid pending-health journal is mandatory on entry.
    _, initial = _read(tx)
    if initial['state'] != 'pending_health':
        raise ValueError('Sağlık onayı bekleyen güncelleme bulunamadı')
    # wait_for_parent_exit pins a process HANDLE and refuses a vanished PID,
    # inaccessible process or timeout. No rollback if still running.
    wait_for_parent_exit(child_pid, timeout_ms=timeout_ms, kernel=kernel)
    # A successful startup may already have removed this directory.  Do not
    # create/reopen a lock file inside a non-existent transaction.
    if not tx.exists():
        return {'state': 'health_confirmed', 'rolled_back': False}
    with _exclusive_transaction_lock(tx):
        # The healthy app may have atomically committed and removed the tx.
        # That absence is safe only after we observed a valid pending record
        # *before* waiting.  The next launch still checks installed hashes.
        if not tx.exists():
            return {'state': 'health_confirmed', 'rolled_back': False}
        _, current = _read(tx)
        if (current['installed_root'] != initial['installed_root'] or
                current['base_version'] != initial['base_version'] or
                current['version'] != initial['version'] or
                current['files'] != initial['files']):
            raise ValueError('Güncelleme kaydı izleme sırasında değişti')
        if current['state'] == 'committed':
            cleanup_finished(tx)
            return {'state': 'health_confirmed', 'rolled_back': False}
        if current['state'] != 'pending_health':
            raise ValueError('Beklenmeyen güncelleme durumu; yedekler korundu')
        rollback_transaction(tx, stopped=True)
        return {'state': 'rolled_back', 'rolled_back': True}
