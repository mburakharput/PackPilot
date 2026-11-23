"""Persistent *offline* patch transaction and crash recovery exercise.

This is a disposable-copy test harness, NEVER an installed-app updater. It
never stops processes, elevates, signs, publishes or writes outside a newly
created session beneath an independent caller-controlled workspace.
"""
from __future__ import annotations

import hashlib
import json
import os
import shutil
import tempfile
import zipfile
from contextlib import contextmanager
from pathlib import Path

from secure_update import no_links
from self_binary_patch_bundle import verify_binary_patch_candidate
from self_binary_patch_rehearsal import _path, _sha, _save_json
from self_update_planner import _inventory

_PREFIX = 'packpilot-offline-tx-'


def _write_once(path: Path, data: bytes):
    with path.open('xb') as fh:
        fh.write(data)
        fh.flush()
        os.fsync(fh.fileno())


def _journal(session: Path, status: str, *, steps: int, count: int):
    path = session / 'journal.json'
    state = {'schema': 1, 'mode': 'offline-only', 'status': status,
             'applied_steps': steps, 'file_count': count,
             'installation_enabled': False, 'health_check': 'simulated-only'}
    # Atomic replacement with an independent temporary name in this session.
    temp = session / 'journal.pending'
    if temp.exists() or temp.is_symlink():
        raise ValueError('Beklenmeyen bekleyen günlük dosyası')
    _save_json(temp, state)
    os.replace(temp, path)


def _check_workspace(old_root, workspace):
    old, parent = no_links(old_root), no_links(workspace)
    if (not old.is_dir() or not parent.is_dir() or old == parent or
            old in parent.parents or parent in old.parents):
        raise ValueError('Prova çalışma alanı eski kaynak görüntüsünden bağımsız olmalı')
    return old, parent


def begin_offline_patch_transaction(*, archive: bytes, manifest: bytes, signature: bytes,
                                    pinned_public_key, old_root, workspace,
                                    interrupt_after: int | None = None,
                                    _offline_crash_hook=None):
    """Apply signed files to a persistent *copy*. Optional simulated crash.

    Returns a session path so a fresh process can inspect/recover it. Does not
    make any change to old_root or the installed application.
    """
    old, parent = _check_workspace(old_root, workspace)
    verified = verify_binary_patch_candidate(archive=archive, manifest=manifest,
        signature=signature, pinned_public_key=pinned_public_key, old_root=old)
    entries = json.loads(manifest)['files']
    if interrupt_after is not None and (type(interrupt_after) is not int or
                                        not 1 <= interrupt_after <= len(entries)):
        raise ValueError('Kesinti adımı geçersiz')
    session = Path(tempfile.mkdtemp(prefix=_PREFIX, dir=parent))
    try:
        original, sandbox = session / 'original', session / 'sandbox'
        original.mkdir()
        sandbox.mkdir()
        for name, info in _inventory(old).items():
            src = _path(old, name)
            a, b = _path(original, name), _path(sandbox, name)
            a.parent.mkdir(parents=True, exist_ok=True)
            b.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(src, a)
            if _sha(a) != info['sha256']:
                raise ValueError('İlk kopyalama sırasında kaynak değişti')
            shutil.copyfile(a, b)
        # Reverify old inventory against the signed manifest AFTER copying.
        verify_binary_patch_candidate(archive=archive, manifest=manifest,
            signature=signature, pinned_public_key=pinned_public_key, old_root=original)
        _write_once(session / 'candidate.zip', archive)
        _write_once(session / 'candidate.json', manifest)
        _write_once(session / 'candidate.sig', signature)
        _journal(session, 'prepared', steps=0, count=len(entries))
        with zipfile.ZipFile(session / 'candidate.zip') as zf:
            for index, entry in enumerate(entries, 1):
                name = entry['path']
                dst = _path(sandbox, name)
                if _sha(dst) != entry['old_sha256']:
                    raise ValueError('Prova kopyası güncelleme öncesinde değişti')
                temp = dst.with_name(dst.name + '.packpilot-new')
                if temp.exists() or temp.is_symlink():
                    raise ValueError('Geçici dosya çakışıyor')
                try:
                    _write_once(temp, zf.read(name))
                    if _sha(temp) != entry['new_sha256']:
                        raise ValueError('Yama dosyası doğrulanamadı')
                    os.replace(temp, dst)
                finally:
                    temp.unlink(missing_ok=True)
                _journal(session, 'applying', steps=index, count=len(entries))
                # Crash-injection hook is for disposable offline tests only. It is
                # called AFTER the atomic journal write and NEVER by the GUI.
                if interrupt_after == index and _offline_crash_hook is not None:
                    _offline_crash_hook(index)
                if interrupt_after == index:
                    # Simulates an abrupt process exit: no in-process rollback.
                    return {'status': 'interrupted', 'session': str(session),
                            'installation_enabled': False, **verified}
        for entry in entries:
            if _sha(_path(sandbox, entry['path'])) != entry['new_sha256']:
                raise ValueError('Son prova özeti uyuşmuyor')
        _journal(session, 'awaiting-simulated-health', steps=len(entries), count=len(entries))
        return {'status': 'awaiting-simulated-health', 'session': str(session),
                'installation_enabled': False, **verified}
    except BaseException:
        # Preserve any partially-written session for manual/recovery inspection.
        # Deleting it here would destroy rollback evidence.
        raise


@contextmanager
def _exclusive_recovery_lease(session, workspace):
    """Nonblocking, crash-released OS lock for one offline session.

    The lock file is persistent but the kernel lock is not; a killed recovery
    process cannot strand a permanent lock.  This does NOT grant install rights.
    """
    parent = no_links(workspace)
    tx = no_links(session)
    if (not parent.is_dir() or not tx.is_dir() or tx.parent != parent or
            not tx.name.startswith(_PREFIX)):
        raise ValueError('Güvenli bağımsız prova oturumu gerekli')
    lock_path = tx / 'recovery.lock'
    if lock_path.is_symlink():
        raise ValueError('Kurtarma kilit dosyası bağlantı olamaz')
    flags = os.O_RDWR | os.O_CREAT
    if hasattr(os, 'O_NOFOLLOW'):
        flags |= os.O_NOFOLLOW
    fd = os.open(lock_path, flags, 0o600)
    try:
        if not os.path.isfile(lock_path) or os.fstat(fd).st_nlink != 1:
            raise ValueError('Kurtarma kilit dosyası güvenli değil')
        if os.name == 'nt':
            import msvcrt
            os.lseek(fd, 0, os.SEEK_SET)
            if os.fstat(fd).st_size == 0:
                os.write(fd, b'1')
                os.fsync(fd)
            os.lseek(fd, 0, os.SEEK_SET)
            try:
                msvcrt.locking(fd, msvcrt.LK_NBLCK, 1)
            except OSError as exc:
                raise ValueError('Bu prova oturumu başka bir kurtarma işleminde') from exc
            try:
                yield
            finally:
                os.lseek(fd, 0, os.SEEK_SET)
                msvcrt.locking(fd, msvcrt.LK_UNLCK, 1)
        else:
            import fcntl
            try:
                fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError as exc:
                raise ValueError('Bu prova oturumu başka bir kurtarma işleminde') from exc
            try:
                yield
            finally:
                fcntl.flock(fd, fcntl.LOCK_UN)
    finally:
        os.close(fd)


def finish_offline_patch_transaction(*, session, workspace, pinned_public_key,
                                     simulated_health_ok: bool = False):
    """Serialize recovery attempts, including those from separate processes."""
    with _exclusive_recovery_lease(session, workspace):
        return _finish_offline_patch_transaction_unlocked(
            session=session, workspace=workspace,
            pinned_public_key=pinned_public_key,
            simulated_health_ok=simulated_health_ok)


def _finish_offline_patch_transaction_unlocked(*, session, workspace, pinned_public_key,
                                              simulated_health_ok: bool = False):
    """Re-verify immutable signed input, then commit or roll back the clone.

    Unknown state/tampered files cause a refusal without overwriting data.
    The only commit condition is an explicit SIMULATED test result.
    """
    parent = no_links(workspace)
    tx = no_links(session)
    if (not parent.is_dir() or not tx.is_dir() or tx.parent != parent or
            not tx.name.startswith(_PREFIX) or not isinstance(simulated_health_ok, bool)):
        raise ValueError('Güvenli bağımsız prova oturumu gerekli')
    status_file = _path(tx, 'journal.json')
    state = json.loads(status_file.read_text(encoding='utf-8'))
    if (not isinstance(state, dict) or set(state) != {'schema','mode','status',
            'applied_steps','file_count','installation_enabled','health_check'}
            or state['schema'] != 1 or state['mode'] != 'offline-only'
            or state['installation_enabled'] is not False
            or state['health_check'] != 'simulated-only'):
        raise ValueError('Prova işlem günlüğü geçersiz')
    if state['status'] in ('simulated-rollback', 'simulated-success'):
        return {'status': state['status'], 'session': str(tx), 'installation_enabled': False}
    if state['status'] not in ('prepared','applying','awaiting-simulated-health','rolling-back'):
        raise ValueError('Bilinmeyen işlem durumu')
    original, sandbox = _path(tx, 'original'), _path(tx, 'sandbox')
    manifest = _path(tx, 'candidate.json').read_bytes()
    archive = _path(tx, 'candidate.zip').read_bytes()
    signature = _path(tx, 'candidate.sig').read_bytes()
    verify_binary_patch_candidate(archive=archive, manifest=manifest,
        signature=signature, pinned_public_key=pinned_public_key, old_root=original)
    entries = json.loads(manifest)['files']
    if state['file_count'] != len(entries) or type(state['applied_steps']) is not int or not 0 <= state['applied_steps'] <= len(entries):
        raise ValueError('Prova adım bilgisi bozuk')
    # A completed clone is not a real process-health check. Never allow an
    # interrupted transaction to be promoted merely by passing True here.
    commit = simulated_health_ok and state['status'] == 'awaiting-simulated-health'
    for entry in entries:
        content = _path(sandbox, entry['path'])
        if not content.is_file() or _sha(content) not in (entry['old_sha256'], entry['new_sha256']):
            raise ValueError('Haricen değiştirilmiş dosya; geri alma güvenli değil')
        if commit and _sha(content) != entry['new_sha256']:
            raise ValueError('Yama tamamlanmamış; başarılı sayılamaz')
    if commit:
        _journal(tx, 'simulated-success', steps=len(entries), count=len(entries))
        result = 'simulated-success'
    else:
        _journal(tx, 'rolling-back', steps=state['applied_steps'], count=len(entries))
        for entry in entries:
            original_file = _path(original, entry['path'])
            destination = _path(sandbox, entry['path'])
            if _sha(original_file) != entry['old_sha256']:
                raise ValueError('Kurtarma temeli bozuldu')
            if _sha(destination) == entry['old_sha256']:
                continue
            temporary = destination.with_name(destination.name + '.packpilot-rollback')
            if temporary.exists() or temporary.is_symlink():
                raise ValueError('Kurtarma geçici dosyası çakışıyor')
            try:
                shutil.copyfile(original_file, temporary)
                if _sha(temporary) != entry['old_sha256']:
                    raise ValueError('Kurtarma kopyası bozuldu')
                os.replace(temporary, destination)
            finally:
                temporary.unlink(missing_ok=True)
        for entry in entries:
            if _sha(_path(sandbox, entry['path'])) != entry['old_sha256']:
                raise ValueError('Kurtarma sonrası doğrulama başarısız')
        _journal(tx, 'simulated-rollback', steps=0, count=len(entries))
        result = 'simulated-rollback'
    return {'status': result, 'session': str(tx), 'installation_enabled': False,
            'health_check': 'simulated-only'}
