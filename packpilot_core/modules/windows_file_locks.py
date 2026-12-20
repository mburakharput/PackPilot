"""Read-only Restart Manager observations. Never requests process shutdown."""
import os
from pathlib import Path


def inspect_locks(path):
    if os.name != 'nt' or not path or not Path(path).is_file():
        return {'status': 'not-determined', 'processes': []}
    import ctypes
    from ctypes import wintypes as w

    class UniqueProcess(ctypes.Structure):
        _fields_ = [('pid', w.DWORD), ('started', w.FILETIME)]

    class ProcessInfo(ctypes.Structure):
        _fields_ = [('process', UniqueProcess), ('name', w.WCHAR * 256),
                    ('service', w.WCHAR * 64), ('type', ctypes.c_int),
                    ('status', w.ULONG), ('session', w.DWORD), ('restartable', w.BOOL)]

    api = ctypes.WinDLL('rstrtmgr')
    api.RmStartSession.argtypes = [ctypes.POINTER(w.DWORD), w.DWORD, w.LPWSTR]
    api.RmRegisterResources.argtypes = [w.DWORD, w.UINT, ctypes.POINTER(w.LPCWSTR),
                                      w.UINT, ctypes.c_void_p, w.UINT, ctypes.c_void_p]
    api.RmGetList.argtypes = [w.DWORD, ctypes.POINTER(w.UINT), ctypes.POINTER(w.UINT),
                            ctypes.POINTER(ProcessInfo), ctypes.POINTER(w.DWORD)]
    api.RmEndSession.argtypes = [w.DWORD]
    handle = w.DWORD()
    code = api.RmStartSession(ctypes.byref(handle), 0, ctypes.create_unicode_buffer(33))
    if code:
        return {'status': 'unavailable', 'code': code, 'processes': []}
    try:
        files = (w.LPCWSTR * 1)(str(Path(path).absolute()))
        code = api.RmRegisterResources(handle, 1, files, 0, None, 0, None)
        if code:
            return {'status': 'unavailable', 'code': code, 'processes': []}
        needed, count, reboot = w.UINT(), w.UINT(), w.DWORD()
        code = api.RmGetList(handle, ctypes.byref(needed), ctypes.byref(count), None, ctypes.byref(reboot))
        if code == 0:
            return {'status': 'no-lock-owner-reported', 'processes': []}
        if code != 234 or needed.value > 256:
            return {'status': 'unavailable', 'code': code, 'processes': []}
        count.value = needed.value
        entries = (ProcessInfo * count.value)()
        code = api.RmGetList(handle, ctypes.byref(needed), ctypes.byref(count), entries, ctypes.byref(reboot))
        if code:
            return {'status': 'unavailable', 'code': code, 'processes': []}
        return {'status': 'observed', 'processes': [dict(pid=p.process.pid, name=p.name,
                service=p.service) for p in entries[:count.value]]}
    finally:
        api.RmEndSession(handle)


from contextlib import contextmanager
import ctypes
from ctypes import wintypes
from secure_update import no_links


@contextmanager
def locked_artifact(artifact, *, kernel=None):
    """Hold the launch path and its ancestors against write/delete replacement."""
    if os.name != 'nt':
        raise ValueError('Windows dosya kilidi gerekli')
    artifact = no_links(artifact)
    kernel = kernel or ctypes.WinDLL('kernel32', use_last_error=True)
    kernel.CloseHandle.argtypes = [wintypes.HANDLE]
    kernel.CloseHandle.restype = wintypes.BOOL
    kernel.CreateFileW.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD,
                                  wintypes.LPVOID, wintypes.DWORD, wintypes.DWORD, wintypes.HANDLE]
    kernel.CreateFileW.restype = wintypes.HANDLE
    handles = []
    try:
        # Lock ancestors as well: locking only the EXE does not prevent a
        # directory rename/junction replacement from changing the launch path.
        for directory_path in reversed(artifact.parents):
            handle = kernel.CreateFileW(str(directory_path), 0x80, 1, None, 3,
                                        0x02000000 | 0x00200000, None)
            if handle == ctypes.c_void_p(-1).value:
                raise OSError('Güncelleme klasörü değişikliğe karşı kilitlenemedi')
            handles.append(handle)
            no_links(directory_path)
        handle = kernel.CreateFileW(str(artifact), 0x80000000, 1, None, 3, 0x80, None)
        if handle == ctypes.c_void_p(-1).value:
            raise OSError('Güncelleme dosyası değişikliğe karşı kilitlenemedi')
        handles.append(handle)
        yield
    finally:
        for handle in reversed(handles):
            kernel.CloseHandle(handle)

