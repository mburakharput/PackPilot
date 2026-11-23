"""Fail-closed acceptance gate for *future* live PackPilot binary installation.

This gate deliberately does not authorize current schema-1 candidates. It
produces machine-readable reasons why real installation remains blocked.
It never writes to the installation, starts/stops a process, or elevates.
"""
from __future__ import annotations

import json
import os
from pathlib import Path

from secure_update import no_links
from self_binary_patch_bundle import verify_binary_patch_candidate
from windows_binary_patch_preflight import classify_observations

_REQUIRED = frozenset({
    'signed_install_authorization', 'windows_process_identity_verified',
    'windows_process_exited', 'windows_file_locks_clear',
    'installed_application_identity_verified', 'installed_version_verified',
    'updater_authenticode_verified', 'transaction_recovery_verified',
    'real_application_health_protocol_verified', 'operator_approved',
})


def decide_install_acceptance(*, candidate, evidence):
    """Pure conservative decision. Never trust caller booleans as signature proof.

    A schema-1 signed candidate has installation_enabled=False. Evidence must
    be independently verified by a future Windows installer, not provided by
    the GUI or by this reporting function. This module returns a refusal.
    """
    if not isinstance(candidate, dict) or not isinstance(evidence, dict):
        raise ValueError('Kurulum kabul girdileri geçersiz')
    if candidate.get('installation_enabled') is not False:
        raise ValueError('Bilinmeyen veya değiştirilmiş yama sözleşmesi')
    if set(evidence) != _REQUIRED or any(type(v) is not bool for v in evidence.values()):
        raise ValueError('Eksik veya belirsiz Windows kabul kanıtları')
    missing = sorted(k for k, ok in evidence.items() if not ok)
    # Current candidate explicitly denies installation. Never convert a
    # verified inspection into authority by trusting frontend checkmarks.
    return {'schema': 1, 'status': 'blocked', 'installation_enabled': False,
            'reason': 'signed-candidate-not-authorized-for-installation',
            'missing_acceptance': missing, 'windows_live_install_accepted': False}


def inspect_live_install_barriers(*, archive, manifest, signature,
                                  pinned_public_key, installed_root,
                                  process_identity_verified=False,
                                  process_exited=False, lock_reports=None):
    """Read-only signed-candidate check against installed files.

    This is NOT an installation tool. It does not rely on untrusted user-entered
    process or Authenticode flags for authorization; these are diagnostics only.
    """
    if os.name != 'nt':
        raise OSError('Kurulu Windows kabul incelemesi yalnızca Windows üzerinde')
    root = no_links(installed_root)
    exe = root / 'PackPilot.exe'
    if not root.is_dir() or not exe.is_file() or exe.is_symlink():
        raise ValueError('PackPilot kurulum kimliği veya EXE eksik')
    checked = verify_binary_patch_candidate(
        archive=archive, manifest=manifest, signature=signature,
        pinned_public_key=pinned_public_key, old_root=root)
    observations = classify_observations(
        process_identity_verified=process_identity_verified,
        process_exited=process_exited, lock_reports=lock_reports)
    # The flags above are not sufficient to grant signed installation authority.
    evidence = {key: False for key in _REQUIRED}
    evidence['windows_process_identity_verified'] = process_identity_verified is True
    evidence['windows_process_exited'] = process_exited is True
    evidence['windows_file_locks_clear'] = observations['ready'] is True
    result = decide_install_acceptance(candidate=checked, evidence=evidence)
    return {**result, 'base_version': checked['base_version'],
            'target_version': checked['version'],
            'verified_changed_files': checked['file_count'],
            'lock_preflight': observations['reason']}
