"""Isolated, offline EXE/DLL patch rehearsal. NEVER edits the installed app.

This module is a test harness, not an updater. Every writable destination is a
fresh temporary directory beneath a caller-provided independent workspace.
No process stop, installation rights or release authorization is provided.
"""
from __future__ import annotations

import hashlib
import io
import json
import os
import shutil
import tempfile
import zipfile
from pathlib import Path, PurePosixPath

from secure_update import no_links
from self_binary_patch_bundle import verify_binary_patch_candidate
from self_update_planner import _inventory
from delta_update import safe_relative_path


def _sha(path):
    with Path(path).open('rb') as fh:
        return hashlib.file_digest(fh, 'sha256').hexdigest()


def _path(root, name):
    safe_relative_path(name)
    return no_links(Path(root).joinpath(*PurePosixPath(name).parts))


def _save_json(path, state):
    temporary = path.with_suffix('.tmp')
    with temporary.open('x', encoding='utf-8') as fh:
        json.dump(state, fh, ensure_ascii=False, sort_keys=True)
        fh.flush()
        os.fsync(fh.fileno())
    os.replace(temporary, path)


def rehearse_binary_patch_candidate(*, archive, manifest, signature, pinned_public_key,
                                    old_root, workspace, simulate_failure_at=None,
                                    simulate_health_failure=False):
    """Exercise signed EXE/DLL swap + rollback *inside a disposable clone only*.

    Caller owns the source snapshot and workspace. A report is returned; all
    rehearsal files and journals are removed on exit. Health is simulated, not
    evidence that the real Windows application launched successfully.
    """
    old, parent = no_links(old_root), no_links(workspace)
    if (not old.is_dir() or not parent.is_dir() or old == parent
            or old in parent.parents or parent in old.parents):
        raise ValueError('Deneme klasörü kaynak kurulum görüntüsünden bağımsız olmalı')
    proof = verify_binary_patch_candidate(archive=archive, manifest=manifest,
        signature=signature, pinned_public_key=pinned_public_key, old_root=old)
    doc = json.loads(manifest)
    changed = doc['files']
    # An independent copy is always used; never perform writes to old_root.
    with tempfile.TemporaryDirectory(prefix='packpilot-patch-rehearsal-', dir=parent) as temporary:
        tx = Path(temporary)
        sandbox = tx / 'sandbox'
        backup = tx / 'backup'
        stage = tx / 'stage'
        sandbox.mkdir()
        backup.mkdir()
        stage.mkdir()
        source_inventory = _inventory(old)
        for rel in source_inventory:
            origin = _path(old, rel)
            target = _path(sandbox, rel)
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(origin, target)
            if _sha(target) != source_inventory[rel]['sha256']:
                raise ValueError('Kaynak kopyası doğrulaması başarısız')
        state = {'schema': 1, 'mode': 'offline-rehearsal-only', 'status': 'prepared',
                 'base_version': proof['base_version'], 'version': proof['version'],
                 'files': [e['path'] for e in changed]}
        journal = tx / 'journal.json'
        _save_json(journal, state)
        with zipfile.ZipFile(io.BytesIO(archive)) as zf:
            for entry in changed:
                rel = entry['path']
                data = zf.read(rel)
                dst = _path(stage, rel)
                dst.parent.mkdir(parents=True, exist_ok=True)
                with dst.open('xb') as fh:
                    fh.write(data)
                if _sha(dst) != entry['new_sha256']:
                    raise ValueError('Hazırlanan yeni dosya doğrulanamadı')
                backup_path = _path(backup, rel)
                backup_path.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(_path(sandbox, rel), backup_path)
                if _sha(backup_path) != entry['old_sha256']:
                    raise ValueError('Yedek dosya doğrulanamadı')
        state['status'] = 'applying'
        journal.unlink()
        _save_json(journal, state)
        try:
            for index, entry in enumerate(changed, 1):
                if simulate_failure_at == index:
                    raise OSError('Simüle edilen uygulama kesintisi')
                rel = entry['path']
                dest = _path(sandbox, rel)
                if _sha(dest) != entry['old_sha256']:
                    raise ValueError('Kopyadaki eski dosya değişti')
                staged = _path(stage, rel)
                temp_file = dest.with_name(dest.name + '.packpilot-rehearsal-new')
                if temp_file.exists() or temp_file.is_symlink():
                    raise ValueError('Deneme geçici dosyası çakışıyor')
                try:
                    shutil.copyfile(staged, temp_file)
                    if _sha(temp_file) != entry['new_sha256']:
                        raise ValueError('Deneme yeni dosya özeti değişti')
                    os.replace(temp_file, dest)
                finally:
                    temp_file.unlink(missing_ok=True)
            if simulate_health_failure:
                raise RuntimeError('Simüle edilen sağlık kontrolü başarısız')
            for entry in changed:
                if _sha(_path(sandbox, entry['path'])) != entry['new_sha256']:
                    raise ValueError('Deneme uygulaması son doğrulaması başarısız')
            state['status'] = 'simulated-success'
            result = 'simulated-success'
        except (OSError, RuntimeError, ValueError):
            state['status'] = 'rolling-back'
            journal.unlink()
            _save_json(journal, state)
            for entry in changed:
                dest = _path(sandbox, entry['path'])
                current = _sha(dest)
                if current not in (entry['old_sha256'], entry['new_sha256']):
                    raise ValueError('Deneme kopyası haricen değişti; güvenli geri alma mümkün değil')
                original = _path(backup, entry['path'])
                if _sha(original) != entry['old_sha256']:
                    raise ValueError('Yedek geçersiz; geri alma durduruldu')
                os.replace(original, dest)
            for entry in changed:
                if _sha(_path(sandbox, entry['path'])) != entry['old_sha256']:
                    raise ValueError('Geri alma doğrulaması başarısız')
            state['status'] = 'simulated-rollback'
            result = 'simulated-rollback'
        journal.unlink()
        _save_json(journal, state)
        # Source clone is disposable; no installation is ever edited.
        return {'status': result, 'file_count': len(changed), 'base_version': proof['base_version'],
                'version': proof['version'], 'installation_enabled': False,
                'health_test': 'simulated-only'}
