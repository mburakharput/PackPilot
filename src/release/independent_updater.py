"""Independent Windows installer launcher with a pinned local trust policy.

This helper is source-mode only until shipped as a separately signed executable.
It never downloads a key, kills Package Pilotage, or weakens verification.
"""
import sys as _pp_sys; from pathlib import Path as _pp_Path
_pp_mod = str(_pp_Path(__file__).resolve().parents[2] / 'packpilot_core' / 'modules')
if _pp_mod not in _pp_sys.path: _pp_sys.path.insert(0, _pp_mod)
import argparse
import ctypes
from ctypes import wintypes
import os
from pathlib import Path
import subprocess
from contextlib import contextmanager
import json
import re

from secure_update import verify_staged, no_links


def install(directory, parent_pid, *, approved=False, ready_file=None, ready_token=None):
    if not approved:
        raise ValueError('Güncellemeyi kurmak için ayrı açık onay gerekli')
    if os.name != 'nt':
        raise ValueError('Bağımsız güncelleyici yalnızca Windows içindir')
    if type(parent_pid) is not int or parent_pid <= 0 or parent_pid == os.getpid():
        raise ValueError('Beklenecek uygulama işlem kimliği geçersiz')
    root = Path(__file__).resolve().parents[2]
    policy = root / 'update-policy.json'
    _vp = root / 'metadata' / 'VERSION.txt'
    current = (_vp if _vp.is_file() else root / 'VERSION.txt').read_text(encoding='utf-8').strip()
    if ready_file is not None:
        if (not isinstance(ready_token, str) or not re.fullmatch(r'[0-9a-f]{32}', ready_token)
                or Path(ready_file).absolute() != Path(directory).absolute() / ('update-handshake-' + ready_token + '.json')):
            raise ValueError('Güncelleyici hazır bildirimi hedefi geçersiz')
        verify_staged(policy, current, directory)
    kernel = ctypes.WinDLL('kernel32', use_last_error=True)
    kernel.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
    kernel.OpenProcess.restype = wintypes.HANDLE
    kernel.WaitForSingleObject.argtypes = [wintypes.HANDLE, wintypes.DWORD]
    kernel.WaitForSingleObject.restype = wintypes.DWORD
    kernel.CloseHandle.argtypes = [wintypes.HANDLE]
    kernel.CloseHandle.restype = wintypes.BOOL
    process = kernel.OpenProcess(0x00100000, False, parent_pid)  # SYNCHRONIZE
    if not process:
        raise OSError('Uygulama işlemi güvenle beklenemedi; kurulum başlamadı')
    try:
        if ready_file is not None:
            target = no_links(ready_file)
            with target.open('x', encoding='utf-8') as stream:
                json.dump({'schema': 1, 'token': ready_token, 'parent_pid': parent_pid,
                           'updater_pid': os.getpid()}, stream)
        # Open the handle while the parent still exists; PID reuse cannot change it.
        if kernel.WaitForSingleObject(process, 120000) != 0:
            raise TimeoutError('Uygulama kapanmadı; kurulum başlamadı')
    finally:
        kernel.CloseHandle(process)
    artifact = verify_staged(policy, current, directory)
    with locked_artifact(artifact, kernel=kernel):
        verify_staged(policy, current, directory)
        from windows_pe_structure import validate_pe_structure
        validate_pe_structure(artifact)
        # No shell, elevated command strings, silent flags, or untrusted arguments.
        result = subprocess.run([str(artifact)], cwd=str(artifact.parent), check=False)
        if result.returncode != 0:
            raise RuntimeError('Windows kurulum işlemi başarısız veya iptal edildi')


from windows_file_locks import locked_artifact


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--directory', required=True)
    parser.add_argument('--wait-pid', required=True, type=int)
    parser.add_argument('--approve-install', action='store_true')
    parser.add_argument('--ready-file')
    parser.add_argument('--ready-token')
    args = parser.parse_args(argv)
    try:
        install(args.directory, args.wait_pid, approved=args.approve_install,
                ready_file=args.ready_file, ready_token=args.ready_token)
        return 0
    except Exception as exc:
        print('GÜNCELLEME DURDURULDU: ' + str(exc), flush=True)
        return 1


if __name__ == '__main__':
    raise SystemExit(main())
