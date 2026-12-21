"""r398: subprocess boundary for signed binary patch *offline acceptance*.

All writable files are created by the existing transaction harness in its
independent workspace. This module deliberately provides no live-install mode.
A successful subprocess exit is NOT a Windows installer acceptance.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

from secure_update import no_links
from self_binary_patch_recovery import _check_workspace, _PREFIX

_WORKER = Path(__file__).resolve().parents[2] / 'tools' / 'offline_patch_transaction.py'


def _run_worker(args: list[str], *, timeout: int = 90) -> dict:
    if type(timeout) is not int or not 1 <= timeout <= 300:
        raise ValueError('Harici çalışan zaman sınırı geçersiz')
    # No shell, no elevation, no access to launch arbitrary scripts.
    if not _WORKER.is_file() or _WORKER.is_symlink():
        raise ValueError('Sabit harici prova aracı bulunamadı')
    try:
        result = subprocess.run([sys.executable, str(_WORKER), *args], cwd=str(_WORKER.parent.parent),
                                text=True, encoding='utf-8', capture_output=True,
                                timeout=timeout, check=False,
                                env={**os.environ, 'PYTHONIOENCODING': 'utf-8'})
    except subprocess.TimeoutExpired as exc:
        raise ValueError('Harici prova işlemi zaman aşımına uğradı; kurtarma gerekli olabilir') from exc
    if result.returncode != 0:
        # Don't echo child stderr: it might contain sensitive local paths.
        raise ValueError('Harici prova işlemi reddedildi veya tamamlanamadı')
    try:
        document = json.loads(result.stdout)
    except (ValueError, TypeError) as exc:
        raise ValueError('Harici çalışan geçerli sonuç döndürmedi') from exc
    if (not isinstance(document, dict) or document.get('installation_enabled') is not False
            or not isinstance(document.get('status'), str)):
        raise ValueError('Harici çalışan kurulum yetkisi sözleşmesini ihlal etti')
    return document


def run_external_offline_patch(*, archive, manifest, signature, pinned_public_key,
                               old_snapshot, workspace, interrupt_after=None, timeout=90):
    """Launch a separate process, applying only to a disposable copy."""
    old, work = _check_workspace(old_snapshot, workspace)
    paths = [no_links(p) for p in (archive, manifest, signature, pinned_public_key)]
    if not all(p.is_file() for p in paths):
        raise ValueError('İmzalı yama girdi dosyaları eksik')
    for path in paths:
        if path == old or path in old.parents or path == work or work in path.parents:
            raise ValueError('Yama girdi dosyaları bağımsız olmalı')
    args = ['begin', '--archive', str(paths[0]), '--manifest', str(paths[1]),
            '--signature', str(paths[2]), '--pinned-public-key', str(paths[3]),
            '--old-snapshot', str(old), '--workspace', str(work)]
    if interrupt_after is not None:
        if type(interrupt_after) is not int or interrupt_after < 1:
            raise ValueError('Kesinti adımı geçersiz')
        args.extend(['--interrupt-after', str(interrupt_after)])
    result = _run_worker(args, timeout=timeout)
    if result['status'] not in ('interrupted', 'awaiting-simulated-health'):
        raise ValueError('Harici prova sonucu beklenmedik durumda')
    session = no_links(result.get('session'))
    if session.parent != work or not session.name.startswith(_PREFIX):
        raise ValueError('Harici prova oturumu çalışma alanı dışında')
    return result


def recover_external_offline_patch(*, session, workspace, pinned_public_key,
                                   simulated_health_ok=False, timeout=90):
    """Recover/commit a previous offline copy in a fresh operating-system process."""
    work, tx, pub = (no_links(p) for p in (workspace, session, pinned_public_key))
    if (not work.is_dir() or not tx.is_dir() or tx.parent != work or
            not tx.name.startswith(_PREFIX) or not pub.is_file() or
            type(simulated_health_ok) is not bool):
        raise ValueError('Kurtarma girdi yolları güvenli değil')
    args = ['recover', '--session', str(tx), '--workspace', str(work),
            '--pinned-public-key', str(pub)]
    if simulated_health_ok:
        args.append('--simulated-health-ok')
    result = _run_worker(args, timeout=timeout)
    if result['status'] not in ('simulated-success', 'simulated-rollback'):
        raise ValueError('Harici kurtarma sonucu geçersiz')
    return result
