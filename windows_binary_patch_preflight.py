"""Read-only Windows preflight for a signed PackPilot binary-patch candidate.

A successful preflight is NOT an authorization to install.  The installer,
Authenticode checks, elevated file replacement and post-boot health acceptance
remain separately gated.  This helper never kills a process or writes a file.
"""
from __future__ import annotations

import ctypes
import os
from ctypes import wintypes
from pathlib import Path

from secure_update import no_links
from self_binary_patch_bundle import verify_binary_patch_candidate
from windows_file_locks import inspect_locks


def classify_observations(*, process_identity_verified, process_exited, lock_reports):
    """Conservative, platform-independent verdict; unknown observations block."""
    if process_identity_verified is not True:
        return {'ready': False, 'reason': 'process-identity-not-verified'}
    if process_exited is not True:
        return {'ready': False, 'reason': 'application-still-running-or-unknown'}
    if not isinstance(lock_reports, list) or not lock_reports:
        return {'ready': False, 'reason': 'lock-observations-missing'}
    for observation in lock_reports:
        if not isinstance(observation, dict) or observation.get('status') != 'no-lock-owner-reported' or observation.get('processes') != []:
            return {'ready': False, 'reason': 'file-lock-unresolved'}
    return {'ready': True, 'reason': 'read-only-preflight-passed'}


def observe_known_process_exit(pid: int, expected_exe, *, wait_seconds=0):
    """Pin a process HANDLE before waiting, preventing a recycled PID bypass."""
    if os.name != 'nt':
        raise OSError('Bu doğrulama yalnızca Windows üzerinde çalışır')
    if type(pid) is not int or pid <= 0 or pid == os.getpid():
        raise ValueError('Uygulama PID bilgisi geçersiz')
    if type(wait_seconds) is not int or not 0 <= wait_seconds <= 120:
        raise ValueError('Bekleme süresi 0-120 saniye olmalı')
    expected = no_links(expected_exe)
    if not expected.is_file() or expected.suffix.lower() != '.exe':
        raise ValueError('Beklenen uygulama EXE dosyası bulunamadı')
    kernel = ctypes.WinDLL('kernel32', use_last_error=True)
    access = 0x1000 | 0x00100000  # PROCESS_QUERY_LIMITED_INFORMATION | SYNCHRONIZE
    kernel.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
    kernel.OpenProcess.restype = wintypes.HANDLE
    kernel.QueryFullProcessImageNameW.argtypes = [wintypes.HANDLE, wintypes.DWORD, wintypes.LPWSTR, ctypes.POINTER(wintypes.DWORD)]
    kernel.QueryFullProcessImageNameW.restype = wintypes.BOOL
    kernel.WaitForSingleObject.argtypes = [wintypes.HANDLE, wintypes.DWORD]
    kernel.WaitForSingleObject.restype = wintypes.DWORD
    kernel.CloseHandle.argtypes = [wintypes.HANDLE]
    kernel.CloseHandle.restype = wintypes.BOOL
    handle = kernel.OpenProcess(access, False, pid)
    if not handle:
        raise OSError('Kaynak uygulama işlemi güvenle açılamadı; kapalı olduğu varsayılamaz')
    try:
        length = wintypes.DWORD(32768)
        buffer = ctypes.create_unicode_buffer(length.value)
        if not kernel.QueryFullProcessImageNameW(handle, 0, buffer, ctypes.byref(length)):
            raise OSError('Uygulama işlem yolu doğrulanamadı')
        observed = os.path.normcase(os.path.normpath(buffer.value))
        expected_path = os.path.normcase(os.path.normpath(str(expected.absolute())))
        if observed != expected_path:
            raise ValueError('İşlem kimliği kurulu PackPilot EXE ile uyuşmuyor')
        result = kernel.WaitForSingleObject(handle, wait_seconds * 1000)
        if result not in (0, 0x102):
            raise OSError('Uygulama işlem durumu güvenle belirlenemedi')
        return {'identity_verified': True, 'exited': result == 0}
    finally:
        kernel.CloseHandle(handle)


def inspect_binary_patch_preflight(*, archive, manifest, signature, pinned_public_key,
                                   installed_root, app_pid, expected_exe, wait_seconds=0):
    """All inputs observed read-only; NEVER applies or authorizes a patch."""
    if os.name != 'nt':
        raise OSError('Gerçek Windows ön kontrolü yalnızca Windows üzerinde çalışır')
    root = no_links(installed_root)
    expected = no_links(expected_exe)
    if not root.is_dir() or expected.parent != root or expected.name.casefold() != 'packpilot.exe':
        raise ValueError('PackPilot kurulum yolu doğrulanamadı')
    process = observe_known_process_exit(app_pid, expected, wait_seconds=wait_seconds)
    if not process['exited']:
        return {'ready': False, 'reason': 'application-still-running-or-unknown',
                'installation_enabled': False}
    verify_binary_patch_candidate(archive=archive, manifest=manifest, signature=signature,
                                  pinned_public_key=pinned_public_key, old_root=root)
    import json
    paths = [entry['path'] for entry in json.loads(manifest)['files']]
    observations = [inspect_locks(root / path) for path in paths]
    verdict = classify_observations(process_identity_verified=process['identity_verified'],
                                   process_exited=process['exited'], lock_reports=observations)
    return {**verdict, 'checked_files': len(paths), 'installation_enabled': False,
            'windows_install_accepted': False}
