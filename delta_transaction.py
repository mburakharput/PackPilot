"""Offline, fail-closed delta transaction engine for external resource files.

This is NOT an executable self-updater: call only from a trusted process after
PackPilot has stopped, with already signed/verified manifest and staged files.
Release integration is intentionally disabled until Windows packaging tests.
"""
import hashlib
import json
import os
import shutil
import tempfile
from pathlib import Path, PurePosixPath

from delta_update import check_installed_base, safe_relative_path, MAX_FILE_BYTES
from secure_update import no_links

JOURNAL = 'transaction.json'


def _digest(file):
    with Path(file).open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def _json_atomic(path, value):
    temp = path.with_name(path.name + '.new')
    try:
        with temp.open('x', encoding='utf-8') as stream:
            json.dump(value, stream, ensure_ascii=False, sort_keys=True)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temp, path)
    finally:
        temp.unlink(missing_ok=True)


def _resolve(root, relative):
    safe_relative_path(relative)
    return no_links(root.joinpath(*PurePosixPath(relative).parts))


def _validate_scope(manifest):
    # Never patch executable modules, binaries, policies, or updater code.
    # Resource paths must be covered by an explicit allowlist, not a suffix.
    for entry in manifest['files']:
        path = PurePosixPath(safe_relative_path(entry['path']))
        if (len(path.parts) < 2 or path.parts[0] not in ('resources', 'translations', 'themes')
                or path.suffix.lower() not in ('.txt', '.json', '.css', '.svg', '.png', '.jpg', '.jpeg', '.ico', '.qm', '.qss', '.webp')):
            raise ValueError('Hızlı güncelleme yalnızca ayrı kaynak dosyalarında etkin')


def prepare_transaction(manifest, installed_root, verified_staging, transaction_parent):
    """Validate old+new hashes and persist a complete backup before modification.

    The returned transaction directory contains a private backup and metadata.
    Only a verified manifest/staging pair from delta_update should be supplied.
    """
    _validate_scope(manifest)
    root = no_links(installed_root)
    staged = no_links(verified_staging)
    parent = no_links(transaction_parent)
    if not root.is_dir() or not staged.is_dir() or not parent.is_dir():
        raise ValueError('Güncelleme klasörü bulunamadı')
    if root == staged or root == parent or root in staged.parents or root in parent.parents or parent in root.parents:
        raise ValueError('Güncelleme çalışma alanı kurulumdan ayrı olmalı')
    # Never create a second delta while a prior transaction awaits health or
    # offline recovery. Lazy import avoids a module initialization cycle.
    from delta_recovery import assert_no_incomplete_transaction
    assert_no_incomplete_transaction(parent, root)
    check_installed_base(manifest, root)
    for entry in manifest['files']:
        source = _resolve(staged, entry['path'])
        if not source.is_file() or source.stat().st_size != entry['size'] or _digest(source) != entry['new_sha256']:
            raise ValueError('Hazırlanan delta dosyası doğrulanamadı')
    tx = Path(tempfile.mkdtemp(prefix='packpilot-transaction-', dir=parent))
    try:
        backup = tx / 'backup'
        # Freeze both sides of the transaction under our own private directory.
        # The download/extraction directory may be removed after preparation;
        # the Windows offline helper must never depend on that transient path.
        persistent_stage = tx / 'staged'
        for entry in manifest['files']:
            original = _resolve(root, entry['path'])
            dest = _resolve(backup, entry['path'])
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(original, dest)
            if _digest(dest) != entry['old_sha256']:
                raise ValueError('Güncelleme yedeği doğrulanamadı')
            transient_source = _resolve(staged, entry['path'])
            persistent_source = _resolve(persistent_stage, entry['path'])
            persistent_source.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(transient_source, persistent_source)
            if (persistent_source.stat().st_size != entry['size'] or
                    _digest(persistent_source) != entry['new_sha256']):
                raise ValueError('Kalıcı güncelleme dosyası doğrulanamadı')
        _json_atomic(tx / JOURNAL, {'schema': 1, 'state': 'prepared', 'installed_root': str(root),
                                    'staged_root': str(persistent_stage), 'files': manifest['files'],
                                    'base_version': manifest['base_version'], 'version': manifest['version']})
        return tx
    except BaseException:
        shutil.rmtree(tx, ignore_errors=True)
        raise


def _read(tx):
    tx = no_links(tx)
    data = json.loads((tx / JOURNAL).read_text(encoding='utf-8'))
    if (not isinstance(data, dict) or set(data) != {'schema', 'state', 'installed_root', 'staged_root', 'files', 'base_version', 'version'}
            or data['schema'] != 1 or data['state'] not in ('prepared', 'applying', 'pending_health', 'rollback', 'committed', 'rolled_back')
            or not isinstance(data['files'], list) or not data['files']):
        raise ValueError('Güncelleme işlem kaydı geçersiz')
    _validate_scope(data)
    if len({e['path'].casefold() for e in data['files']}) != len(data['files']):
        raise ValueError('Güncelleme dosya çakışması')
    for entry in data['files']:
        if set(entry) != {'path', 'old_sha256', 'new_sha256', 'size'} or any(not isinstance(entry[h], str) or len(entry[h]) != 64 for h in ('old_sha256', 'new_sha256')):
            raise ValueError('Güncelleme dosya kaydı geçersiz')
    return tx, data


def _state(tx, data, status):
    data['state'] = status
    _json_atomic(tx / JOURNAL, data)


def _replace(src, dest, expected_sha):
    if _digest(src) != expected_sha:
        raise ValueError('Güncelleme dosya özeti değişti')
    no_links(dest)
    temp = dest.with_name(dest.name + '.packpilot-new')
    if temp.exists() or temp.is_symlink():
        raise ValueError('Geçici hedef dosya zaten mevcut')
    try:
        shutil.copyfile(src, temp)
        if _digest(temp) != expected_sha:
            raise ValueError('Güncelleme geçici dosya doğrulaması başarısız')
        os.replace(temp, dest)
    finally:
        temp.unlink(missing_ok=True)


def apply_transaction(transaction_dir, *, stopped=False, approved=False):
    """Apply a prepared transaction. Caller MUST provide real process-stop proof.

    No process-stop proof is acquired here; this is an offline primitive, and it
    must never be wired directly to a running GUI.
    """
    if not (stopped and approved):
        raise ValueError('Kapalı uygulama ve açık güncelleme onayı gerekli')
    tx, data = _read(transaction_dir)
    if data['state'] != 'prepared':
        raise ValueError('Güncelleme işlem durumu uygun değil')
    root, staged = no_links(data['installed_root']), no_links(data['staged_root'])
    check_installed_base(data, root)
    for entry in data['files']:
        backup = _resolve(tx / 'backup', entry['path'])
        source = _resolve(staged, entry['path'])
        if _digest(backup) != entry['old_sha256'] or _digest(source) != entry['new_sha256']:
            raise ValueError('Yedek veya yeni dosya bütünlüğü değişti')
    _state(tx, data, 'applying')
    try:
        for entry in data['files']:
            _replace(_resolve(staged, entry['path']), _resolve(root, entry['path']), entry['new_sha256'])
        _state(tx, data, 'pending_health')
    except BaseException:
        rollback_transaction(tx, stopped=True)
        raise
    return tx


def rollback_transaction(transaction_dir, *, stopped=False):
    if not stopped:
        raise ValueError('Geri alma için uygulama kapalı olmalı')
    tx, data = _read(transaction_dir)
    if data['state'] not in ('applying', 'pending_health', 'rollback'):
        raise ValueError('Geri alınabilecek işlem yok')
    root = no_links(data['installed_root'])
    _state(tx, data, 'rollback')
    for entry in data['files']:
        dest = _resolve(root, entry['path'])
        current = _digest(dest)
        if current not in (entry['old_sha256'], entry['new_sha256']):
            raise ValueError('Kurulu dosya haricen değişmiş; geri alma durduruldu')
        backup = _resolve(tx / 'backup', entry['path'])
        _replace(backup, dest, entry['old_sha256'])
    _state(tx, data, 'rolled_back')
    return tx


def confirm_healthy_and_cleanup(transaction_dir, *, observed_version, healthy=False):
    """Explicit app health handshake required before deletion of backups."""
    if not healthy:
        raise ValueError('Yeni uygulama sağlık kontrolü başarısız')
    tx, data = _read(transaction_dir)
    if data['state'] != 'pending_health' or observed_version != data['version']:
        raise ValueError('Güncelleme sürüm onayı veya işlem durumu uyuşmuyor')
    root = no_links(data['installed_root'])
    for entry in data['files']:
        if _digest(_resolve(root, entry['path'])) != entry['new_sha256']:
            raise ValueError('Kurulu güncelleme dosyası doğrulanamadı')
    _state(tx, data, 'committed')
    # Cleanup failure leaves a committed record; next startup can clean it.
    shutil.rmtree(tx)
    return True


def cleanup_finished(transaction_dir):
    tx, data = _read(transaction_dir)
    if data['state'] not in ('committed', 'rolled_back'):
        raise ValueError('Tamamlanmamış işlemin yedeği silinemez')
    shutil.rmtree(tx)
    return True
