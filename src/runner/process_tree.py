"""Terminate only the explicitly owned, freshly spawned local process group.

This is an escape hatch after user approval.  Normal cancellation remains
cooperative and must never silently kill signing, installs or remote actions.
"""
import os
import signal
import subprocess


def popen_group_options():
    """Ensure the launcher has its own local process group/session."""
    if os.name == 'nt':
        return {'creationflags': subprocess.CREATE_NEW_PROCESS_GROUP}
    return {'start_new_session': True}


def force_stop_owned_tree(process):
    """Force-kill an owned process tree; never fall back to unrelated PIDs."""
    if process is None or process.poll() is not None:
        return False
    if os.name == 'nt':
        result = subprocess.run(['taskkill', '/PID', str(process.pid), '/T', '/F'],
                                capture_output=True, timeout=12, check=False)
        if result.returncode != 0 and process.poll() is None:
            raise OSError('Alt süreç ağacı sonlandırılamadı: ' +
                          result.stderr.decode('oem', errors='replace').strip())
    else:
        try:
            os.killpg(process.pid, signal.SIGKILL)
        except ProcessLookupError:
            return False
    return True


class _WindowsTestJob:
    """Keep test descendants in one Windows lifetime, including orphaned children."""

    def __init__(self, process):
        import ctypes
        from ctypes import wintypes

        class BasicLimits(ctypes.Structure):
            _fields_ = [('process_time', ctypes.c_longlong), ('job_time', ctypes.c_longlong),
                        ('flags', wintypes.DWORD), ('minimum_working_set', ctypes.c_size_t),
                        ('maximum_working_set', ctypes.c_size_t), ('active_processes', wintypes.DWORD),
                        ('affinity', ctypes.c_size_t), ('priority', wintypes.DWORD),
                        ('scheduling', wintypes.DWORD)]

        class IoCounters(ctypes.Structure):
            _fields_ = [(name, ctypes.c_ulonglong) for name in
                        ('read_ops', 'write_ops', 'other_ops', 'read_bytes', 'write_bytes', 'other_bytes')]

        class ExtendedLimits(ctypes.Structure):
            _fields_ = [('basic', BasicLimits), ('io', IoCounters),
                        ('process_memory', ctypes.c_size_t), ('job_memory', ctypes.c_size_t),
                        ('peak_process_memory', ctypes.c_size_t), ('peak_job_memory', ctypes.c_size_t)]

        self.kernel = ctypes.WinDLL('kernel32', use_last_error=True)
        self.kernel.CreateJobObjectW.argtypes = (ctypes.c_void_p, wintypes.LPCWSTR)
        self.kernel.CreateJobObjectW.restype = wintypes.HANDLE
        self.kernel.SetInformationJobObject.argtypes = (wintypes.HANDLE, ctypes.c_int,
                                                       ctypes.c_void_p, wintypes.DWORD)
        self.kernel.AssignProcessToJobObject.argtypes = (wintypes.HANDLE, wintypes.HANDLE)
        self.kernel.TerminateJobObject.argtypes = (wintypes.HANDLE, wintypes.UINT)
        self.kernel.CloseHandle.argtypes = (wintypes.HANDLE,)
        self.handle = self.kernel.CreateJobObjectW(None, None)
        if not self.handle:
            raise ctypes.WinError(ctypes.get_last_error())
        limits = ExtendedLimits()
        limits.basic.flags = 0x2000  # JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE
        if (not self.kernel.SetInformationJobObject(self.handle, 9, ctypes.byref(limits), ctypes.sizeof(limits))
                or not self.kernel.AssignProcessToJobObject(self.handle, int(process._handle))):
            error = ctypes.get_last_error()
            self.close()
            raise ctypes.WinError(error)

    def terminate(self):
        if not self.kernel.TerminateJobObject(self.handle, 1):
            import ctypes
            raise ctypes.WinError(ctypes.get_last_error())

    def close(self):
        if self.handle:
            self.kernel.CloseHandle(self.handle)
            self.handle = None


def run_owned_command(command, *, timeout, check=False, capture_output=False, cancelled=None, **options):
    """On a test deadline, stop its owned process group before its parent exits."""
    import warnings
    import time

    if capture_output:
        if 'stdout' in options or 'stderr' in options:
            raise ValueError('capture_output ayrı stdout/stderr ile kullanılamaz')
        options.update(stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    process = subprocess.Popen(command, **popen_group_options(), **options)
    job = None
    if os.name == 'nt' and hasattr(process, '_handle'):
        try:
            job = _WindowsTestJob(process)
        except OSError as exc:
            warnings.warn(f'Windows test süreç grubu oluşturulamadı: {exc}', RuntimeWarning)
    drained = False
    try:
        try:
            started = time.monotonic()
            while True:
                if cancelled is not None and cancelled():
                    if job is not None:
                        job.terminate()
                    else:
                        force_stop_owned_tree(process)
                    process.wait(timeout=10)
                    raise InterruptedError('İptal edilen paketleme alt süreçleri kapatıldı.')
                remaining = None if timeout is None else timeout - (time.monotonic() - started)
                if remaining is not None and remaining <= 0:
                    raise subprocess.TimeoutExpired(command, timeout)
                try:
                    poll_interval = min(0.25, remaining) if remaining is not None else 0.25
                    stdout, stderr = process.communicate(timeout=poll_interval if cancelled is not None else remaining)
                    drained = True
                    break
                except subprocess.TimeoutExpired:
                    if timeout is not None and (cancelled is None or time.monotonic() - started >= timeout):
                        raise
        except subprocess.TimeoutExpired as deadline:
            try:
                if job is not None:
                    job.terminate()
                else:
                    force_stop_owned_tree(process)
            except (OSError, subprocess.SubprocessError) as exc:
                warnings.warn(f'Test alt süreçleri kapatılamadı: {exc}', RuntimeWarning)
            if process.poll() is None:
                process.kill()
            process.wait(timeout=10)
            try:
                process.communicate(timeout=5)
                drained = True
            except subprocess.TimeoutExpired:
                warnings.warn('Test alt süreçleri çıktı kanalını açık tutuyor; çalışma klasörü korunabilir.',
                              RuntimeWarning)
            raise subprocess.TimeoutExpired(command, timeout, deadline.output, deadline.stderr) from deadline
        result = subprocess.CompletedProcess(command, process.returncode, stdout, stderr)
        if check:
            result.check_returncode()
        return result
    finally:
        if job is not None:
            job.close()
        if process.poll() is None:
            process.kill()
            process.wait(timeout=10)
        # A pipe may still be owned by a blocked subprocess reader thread.
        if drained:
            for stream in (process.stdin, process.stdout, process.stderr):
                if stream is not None:
                    stream.close()


def run_owned_command_streaming(command, *, timeout, on_line, check=True, cancelled=None, echo=True, **options):
    """Forward child logs live and keep the same owned-process cancellation policy.

    A reader thread is necessary: waiting for an entire compiler command before
    reading its PIPE prevents verified intermediate milestones from reaching UI.
    """
    import threading
    import time
    import warnings

    if 'stdout' in options or 'stderr' in options or 'text' in options:
        raise ValueError('Streaming owns stdout/stderr/text options')
    process = subprocess.Popen(command, **popen_group_options(), stdout=subprocess.PIPE,
                               stderr=subprocess.STDOUT, text=True, errors='replace',
                               bufsize=1, **options)
    job = None
    if os.name == 'nt' and hasattr(process, '_handle'):
        try:
            job = _WindowsTestJob(process)
        except OSError as exc:
            warnings.warn(f'Windows süreç grubu oluşturulamadı: {exc}', RuntimeWarning)
    def reader():
        for line in process.stdout:
            if echo:
                print(line, end='' if line.endswith('\n') else '\n', flush=True)
            try:
                on_line(line.rstrip('\r\n'))
            except Exception as exc:
                # Telemetry must never turn a successful build into a failure.
                warnings.warn(f'Derleme ilerleme kaydı işlenemedi: {exc}', RuntimeWarning)

    thread = threading.Thread(target=reader, name='pilotage-build-log', daemon=True)
    thread.start()
    try:
        started = time.monotonic()
        while process.poll() is None:
            if cancelled is not None and cancelled():
                if job is not None:
                    job.terminate()
                else:
                    force_stop_owned_tree(process)
                process.wait(timeout=10)
                raise InterruptedError('İptal edilen paketleme alt süreçleri kapatıldı.')
            remaining = None if timeout is None else timeout - (time.monotonic() - started)
            if remaining is not None and remaining <= 0:
                raise subprocess.TimeoutExpired(command, timeout)
            try:
                process.wait(timeout=min(.25, remaining) if remaining is not None else .25)
            except subprocess.TimeoutExpired:
                pass
        thread.join(timeout=10)
        if thread.is_alive():
            warnings.warn('Alt sürecin çıktı kanalı açık kaldı.', RuntimeWarning)
        result = subprocess.CompletedProcess(command, process.returncode)
        if check:
            result.check_returncode()
        return result
    except subprocess.TimeoutExpired:
        try:
            if job is not None:
                job.terminate()
            else:
                force_stop_owned_tree(process)
        finally:
            if process.poll() is None:
                process.kill()
            process.wait(timeout=10)
        raise
    finally:
        if process.poll() is None:
            process.kill()
            process.wait(timeout=10)
        if job is not None:
            job.close()
        thread.join(timeout=1)
        if not thread.is_alive():
            process.stdout.close()
