"""r409: end-to-end *isolated* acceptance with a cryptographically bound permit.

Never installs or writes to an existing application's files.  A signed permit
is necessary to run this acceptance exercise, but does not authorize a live
Windows installation.  Every mutation occurs in a fresh independent clone.
"""
from __future__ import annotations

import hashlib
from pathlib import Path

from binary_patch_install_permit import verify_signed_install_permit
from external_binary_patch_worker import run_external_offline_patch, recover_external_offline_patch
from secure_update import no_links
from self_binary_patch_bundle import verify_binary_patch_candidate


def _file_bytes(value, *, limit: int) -> bytes:
    path = no_links(value)
    if not path.is_file() or path.stat().st_size > limit:
        raise ValueError('İmzalı yama kabul girdisi eksik veya fazla büyük')
    return path.read_bytes()


def run_permit_bound_offline_acceptance(*, archive, manifest, signature,
                                        permit, permit_signature, pinned_public_key,
                                        old_snapshot, workspace, interrupt_after=None,
                                        health_ok=False, timeout=90):
    """Verify permit AND candidate, then run external clone apply/recovery.

    Returns an evidence report, never a live installation authorization.
    Caller can inspect session evidence after completion. Failure to obtain a
    passing simulated health result *always* triggers offline rollback.
    """
    if type(health_ok) is not bool:
        raise ValueError('Sağlık prova onayı geçersiz')
    old = no_links(old_snapshot)
    work = no_links(workspace)
    inputs = tuple(no_links(p) for p in (
        archive, manifest, signature, permit, permit_signature, pinned_public_key))
    if (not old.is_dir() or not work.is_dir() or old == work or
            old in work.parents or work in old.parents):
        raise ValueError('Prova çalışma alanı ayrı olmalı')
    for path in inputs:
        if (not path.is_file() or path == old or old in path.parents or
                path == work or work in path.parents):
            raise ValueError('Prova girdileri çalışma alanlarından ayrı olmalı')
    sizes = (512 * 1024 * 1024, 1024 * 1024, 8192, 8192, 8192, 8192)
    a, m, s, p, ps, _ = (_file_bytes(path, limit=lim)
                         for path, lim in zip(inputs, sizes))
    trusted = inputs[-1]
    permit_proof = verify_signed_install_permit(
        permit=p, permit_signature=ps, archive=a, manifest=m,
        signature=s, pinned_public_key=trusted)
    candidate_proof = verify_binary_patch_candidate(
        archive=a, manifest=m, signature=s,
        pinned_public_key=trusted, old_root=old)
    if (permit_proof['base_version'] != candidate_proof['base_version'] or
            permit_proof['version'] != candidate_proof['version'] or
            permit_proof['installation_enabled'] is not False):
        raise ValueError('Yama ve izin belgesi uyuşmuyor')

    result = run_external_offline_patch(
        archive=inputs[0], manifest=inputs[1], signature=inputs[2],
        pinned_public_key=trusted, old_snapshot=old, workspace=work,
        interrupt_after=interrupt_after, timeout=timeout)
    session = no_links(result['session'])
    # Health is deliberately simulated: do not promote interrupted copies.
    recovery = recover_external_offline_patch(
        session=session, workspace=work, pinned_public_key=trusted,
        simulated_health_ok=(health_ok and result['status'] == 'awaiting-simulated-health'),
        timeout=timeout)
    expected = ('simulated-success' if health_ok and result['status'] ==
                'awaiting-simulated-health' else 'simulated-rollback')
    if recovery['status'] != expected:
        raise ValueError('Yama provası beklenmeyen sonuç verdi')
    return {
        'schema': 1,
        'status': recovery['status'],
        'base_version': candidate_proof['base_version'],
        'version': candidate_proof['version'],
        'file_count': candidate_proof['file_count'],
        'patch_archive_sha256': hashlib.sha256(a).hexdigest(),
        'permit_signature_verified': True,
        'external_process_verified': True,
        'session': str(session),
        'health': 'simulated-only',
        'installation_enabled': False,
        'windows_live_install_accepted': False,
        'publication_authorized': False,
    }
