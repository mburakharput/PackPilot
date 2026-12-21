"""r399: process-observed, signed-input-bound OFFLINE health rehearsal.

This is intentionally not an installed PackPilot application startup check. A
separate trusted Python probe verifies the patched disposable snapshot; only
its completed, challenge-bound response can authorize a simulated commit.
"""
from __future__ import annotations

import hashlib
import json
import os
import secrets
import subprocess
import sys
from pathlib import Path

from secure_update import no_links
from self_binary_patch_recovery import _check_workspace, _PREFIX
from self_binary_patch_bundle import verify_binary_patch_candidate
from self_binary_patch_rehearsal import _path, _sha

_PROBE = Path(__file__).resolve().parents[2] / 'tools' / 'offline_patch_health_probe.py'


def probe_disposable_snapshot(*, session, workspace, pinned_public_key, timeout=15):
    """Return challenge-bound process evidence, with no writing to an install."""
    parent = no_links(workspace)
    tx = no_links(session)
    pub = no_links(pinned_public_key)
    if (not parent.is_dir() or not tx.is_dir() or tx.parent != parent
            or not tx.name.startswith(_PREFIX) or not pub.is_file()
            or type(timeout) is not int or not 1 <= timeout <= 60):
        raise ValueError('Bağımsız sağlık provası yolu/zaman sınırı geçersiz')
    if not _PROBE.is_file() or _PROBE.is_symlink():
        raise ValueError('Sabit sağlık prova süreci bulunamadı')
    challenge = secrets.token_hex(32)
    try:
        proc = subprocess.run([sys.executable, str(_PROBE), '--session', str(tx),
             '--workspace', str(parent), '--pinned-public-key', str(pub),
             '--challenge', challenge], cwd=str(_PROBE.parent.parent),
             capture_output=True, encoding='utf-8', text=True, check=False,
             timeout=timeout, env={**os.environ, 'PYTHONIOENCODING': 'utf-8'})
    except subprocess.TimeoutExpired as exc:
        raise ValueError('Sağlık prova süreci zaman aşımına uğradı') from exc
    if proc.returncode != 0:
        raise ValueError('Sağlık prova süreci doğrulama yapamadı')
    try:
        receipt = json.loads(proc.stdout)
    except (TypeError, ValueError) as exc:
        raise ValueError('Sağlık prova sonucu geçersiz') from exc
    if (not isinstance(receipt, dict) or set(receipt) != {
            'schema', 'status', 'mode', 'challenge', 'session', 'manifest_sha256',
            'signature_sha256', 'file_count', 'observed_pid', 'installation_enabled'}
            or receipt['schema'] != 1 or receipt['status'] != 'verified'
            or receipt['mode'] != 'offline-process-probe' or receipt['challenge'] != challenge
            or receipt['session'] != str(tx) or receipt['installation_enabled'] is not False
            or type(receipt['observed_pid']) is not int or receipt['observed_pid'] <= 0
            or type(receipt['file_count']) is not int or receipt['file_count'] < 1):
        raise ValueError('Sağlık prova kanıtı oturumla eşleşmiyor')
    # Independently bind the receipt to the immutable signed payload bytes.
    if (receipt['manifest_sha256'] != hashlib.sha256(_path(tx, 'candidate.json').read_bytes()).hexdigest()
            or receipt['signature_sha256'] != hashlib.sha256(_path(tx, 'candidate.sig').read_bytes()).hexdigest()):
        raise ValueError('Sağlık kanıtı imzalı yama ile eşleşmiyor')
    return receipt


def inspect_disposable_snapshot(*, session, workspace, pinned_public_key, challenge):
    """Called only from the fixed child process; verifies all changed files."""
    parent = no_links(workspace)
    tx = no_links(session)
    pub = no_links(pinned_public_key)
    if (not parent.is_dir() or not tx.is_dir() or tx.parent != parent or
            not tx.name.startswith(_PREFIX) or not pub.is_file() or
            not isinstance(challenge, str) or len(challenge) != 64 or
            any(c not in '0123456789abcdef' for c in challenge)):
        raise ValueError('Sağlık provası için geçersiz kanıt girdisi')
    state = json.loads(_path(tx, 'journal.json').read_text(encoding='utf-8'))
    if (state.get('mode') != 'offline-only' or state.get('status') != 'awaiting-simulated-health'
            or state.get('installation_enabled') is not False
            or state.get('health_check') != 'simulated-only'):
        raise ValueError('Kurtarılabilir tamamlanmış prova yok')
    manifest = _path(tx, 'candidate.json').read_bytes()
    signature = _path(tx, 'candidate.sig').read_bytes()
    archive = _path(tx, 'candidate.zip').read_bytes()
    verify_binary_patch_candidate(archive=archive, manifest=manifest,
        signature=signature, pinned_public_key=pub, old_root=_path(tx, 'original'))
    entries = json.loads(manifest)['files']
    if state.get('file_count') != len(entries) or state.get('applied_steps') != len(entries):
        raise ValueError('Sağlık provası dosya sayısı uyuşmuyor')
    for entry in entries:
        if _sha(_path(_path(tx, 'sandbox'), entry['path'])) != entry['new_sha256']:
            raise ValueError('Yeni sürüm kopyası bütünlüğünü kaybetmiş')
    return {'schema': 1, 'status': 'verified', 'mode': 'offline-process-probe',
            'challenge': challenge, 'session': str(tx),
            'manifest_sha256': hashlib.sha256(manifest).hexdigest(),
            'signature_sha256': hashlib.sha256(signature).hexdigest(),
            'file_count': len(entries), 'observed_pid': os.getpid(),
            'installation_enabled': False}


def decide_external_offline_health(*, session, workspace, pinned_public_key, timeout=15):
    """Observe a real child process; fail closed to rollback on any rejection.

    Returns only simulated-success/simulated-rollback. The signed inputs and
    sandbox hashes are reverified by the recovery worker before committing.
    """
    from external_binary_patch_worker import recover_external_offline_patch
    try:
        proof = probe_disposable_snapshot(session=session, workspace=workspace,
            pinned_public_key=pinned_public_key, timeout=timeout)
    except (ValueError, OSError):
        result = recover_external_offline_patch(session=session, workspace=workspace,
            pinned_public_key=pinned_public_key, simulated_health_ok=False)
        return {**result, 'health_evidence': 'failed-process-probe',
                'installation_enabled': False}
    result = recover_external_offline_patch(session=session, workspace=workspace,
        pinned_public_key=pinned_public_key, simulated_health_ok=True)
    return {**result, 'health_evidence': 'offline-process-probe',
            'health_process_id': proof['observed_pid'], 'installation_enabled': False}
