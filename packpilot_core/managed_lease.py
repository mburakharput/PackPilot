"""Managed-operation lease and conservative interrupted-operation recovery.

A surviving marker is not proof that child processes exited. Never clear it
implicitly, and never replay an interrupted remote action.
"""
import hashlib
import json
import os
import stat
import uuid
from contextlib import contextmanager
from contextvars import ContextVar
from threading import get_ident
from functools import wraps
from pathlib import Path

from common_job_workspace import validate, invalidate
from path_safety import reject_reparse_path
from process_file_lock import exclusive_state_lock

LOCAL_RETRY = frozenset({'test', 'build', 'sign'})
GENERIC_RETRY = {'generic-build:source': 'source', 'generic-build:test': 'test',
                 'generic-build:build': 'test', 'generic-build:package': 'build'}

def _retry_stage(value, owner):
    if not value:
        return None
    op = value['operation']
    if owner['app'] == 'generic-project':
        return GENERIC_RETRY.get(op)
    return op if op in LOCAL_RETRY else None
MAX_MARKER = 4096
_HELD = ContextVar("managed_operation_leases", default=())


def _lease_path(path):
    # Keep the OS lock outside the disposable job (including during cleanup).
    return path.parent / ('.' + path.name + '.operation')


def _marker(path):
    return reject_reparse_path(path / '.operation.lock', allow_missing=True)


def _read_marker(path):
    target = _marker(path)
    try:
        info = target.lstat()
    except FileNotFoundError:
        return None, None
    if not stat.S_ISREG(info.st_mode) or info.st_size > MAX_MARKER or info.st_nlink != 1:
        raise ValueError('İş kilit kaydı normal bir dosya değil')
    with target.open('rb') as stream:
        opened = os.fstat(stream.fileno())
        if (opened.st_dev, opened.st_ino) != (info.st_dev, info.st_ino) or opened.st_nlink != 1:
            raise ValueError('İş kilit kaydı açılırken değişti')
        raw = stream.read(MAX_MARKER + 1)
        final = os.fstat(stream.fileno())
    current = _marker(path).lstat()
    if (final.st_dev, final.st_ino, final.st_size, final.st_mtime_ns, final.st_nlink) != (info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns, 1) or (current.st_dev, current.st_ino, current.st_size, current.st_mtime_ns, current.st_nlink) != (info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns, 1):
        raise ValueError('İş kilit kaydı okunurken değişti')
    if len(raw) > MAX_MARKER:
        raise ValueError('İş kilit kaydı çok büyük')
    return raw, hashlib.sha256(raw).hexdigest()


def _decode(raw, owner):
    try:
        value = json.loads(raw)
    except (ValueError, TypeError, UnicodeError):
        return None
    if (not isinstance(value, dict) or value.get('schema') != 1
            or value.get('owner') != owner or not isinstance(value.get('operation'), str)
            or type(value.get('pid')) is not int or value['pid'] <= 0
            or not isinstance(value.get('token'), str) or len(value['token']) != 32):
        return None
    return value


@contextmanager
def _lease(path):
    # Convert contention at acquisition only; don't disguise errors from work.
    from contextlib import ExitStack
    with ExitStack() as stack:
        try:
            stack.enter_context(exclusive_state_lock(_lease_path(path), timeout=0))
        except TimeoutError as exc:
            raise ValueError('Bu iş başka bir işlem tarafından kullanılıyor') from exc
        yield


@contextmanager
def locked(job, *, operation='unknown'):
    path, owner = validate(job)
    if not isinstance(operation, str) or not operation or len(operation) > 80:
        raise ValueError('İşlem kimliği geçersiz')
    with _lease(path):
        if validate(path)[1] != owner:
            raise ValueError('İş sahipliği değişti')
        target = _marker(path)
        data = {'schema': 1, 'owner': owner, 'operation': operation,
                'pid': os.getpid(), 'token': uuid.uuid4().hex}
        raw = json.dumps(data, sort_keys=True).encode('utf-8')
        try:
            with target.open('xb') as stream:
                stream.write(raw)
                stream.flush()
                os.fsync(stream.fileno())
        except FileExistsError as exc:
            raise ValueError('Bu iş kullanımda veya önceki işlem kesildi; iş kurtarma incelemesi gerekli') from exc
        held = {'raw': raw, 'active_operation': operation}
        token = _HELD.set((*_HELD.get(), (path, owner, held, os.getpid(), get_ident())))
        try:
            yield
        finally:
            _HELD.reset(token)
            if path.exists():
                # Do not delete another process's marker or a replaced owner.
                if validate(path)[1] == owner and _read_marker(path)[0] == held['raw']:
                    _marker(path).unlink()


@contextmanager
def operation_scope(job, *, operation):
    """Join a matching enclosing lease in this process/thread, or acquire one.

    This coordinates mutation; it does not replace evidence or user approval.
    """
    path, owner = validate(job)
    for held_path, held_owner, held, pid, thread in reversed(_HELD.get()):
        if held_path == path and pid == os.getpid() and thread == get_ident():
            if held_owner != owner or _read_marker(path)[0] != held['raw']:
                raise ValueError('Etkin iş sahipliği veya işlem kilidi değişti')
            active = held['active_operation']
            # Existing composite operations may call only their declared substeps.
            # Keep the durable outer marker conservative for crash recovery.
            allowed = {'draft': {'sign'}, 'publish': {'cleanup'}}
            if operation != active and operation not in allowed.get(active, set()):
                raise ValueError('Etkin iş kilidi bu işlem aşamasına ait değil')
            held['active_operation'] = operation
            try:
                yield
            finally:
                held['active_operation'] = active
            return
    with locked(path, operation=operation):
        yield


def advance_generic_phase(job, phase):
    """Update the durable phase under the same OS lease; never reacquire it."""
    path, owner = validate(job, app='generic-project')
    allowed = {'generic-build:source': ('generic-build:test',),
               'generic-build:test': ('generic-build:build', 'generic-build:package'),
               'generic-build:build': ('generic-build:package',)}
    for held_path, held_owner, held, pid, thread in reversed(_HELD.get()):
        if held_path != path or pid != os.getpid() or thread != get_ident():
            continue
        raw = held['raw']
        value = _decode(raw, owner)
        if held_owner != owner or _read_marker(path)[0] != raw or not value:
            raise ValueError('Etkin iş sahipliği veya işlem kilidi değişti')
        if phase not in allowed.get(value['operation'], ()):
            raise ValueError('Genel derleme aşama geçişi geçersiz')
        value['operation'] = phase
        new = json.dumps(value, sort_keys=True).encode('utf-8')
        from packpilot_core.storage import atomic_write_bytes
        atomic_write_bytes(_marker(path), new, max_bytes=MAX_MARKER)
        held['raw'] = new
        held['active_operation'] = phase
        return
    raise ValueError('Genel derleme aşaması için etkin işlem kilidi gerekli')


def leased_stage(operation):
    """Protect mutation entry points, including direct callers outside CLI."""
    def decorate(function):
        @wraps(function)
        def run(path, *args, **kwargs):
            with operation_scope(path, operation=operation):
                return function(path, *args, **kwargs)
        return run
    return decorate


def operation_status(job):
    """Observe marker without granting permission or starting a process."""
    path, owner = validate(job)
    raw, digest = _read_marker(path)
    value = _decode(raw, owner) if raw is not None else None
    return {'marker_present': raw is not None, 'marker_sha256': digest,
            'operation': value['operation'] if value else None,
            'local_retry_candidate': bool(_retry_stage(value, owner)),
            'execution_authorized': False}


def local_recovery_arguments(job, *, app, version=None):
    """Read-only UI preparation; no lock removal or process-stop assertion."""
    from common_job_workspace import state
    path, _ = validate(job, app, version)
    status = operation_status(path)
    if not status['local_retry_candidate']:
        raise ValueError('Yalnız kesilen yerel test/derleme/imzalama işlemleri kurtarılabilir')
    if any(step in state(path)['steps'] for step in ('draft', 'publish', 'remote_verify')):
        raise ValueError('Uzak yayın durumu ayrıca incelenmeli')
    return ['--job', str(path), '--app', app, '--marker-sha256', status['marker_sha256'],
            *(['--version', version] if version else [])]


def recover_local(job, marker_sha256, *, processes_stopped=False):
    """Explicit recovery only for a new-format interrupted test/build/sign marker.

    Operator must independently confirm the entire previous process tree has
    stopped. Revoke the interrupted and downstream receipts before unlocking.
    No work is started, no artifact is deleted, no release is touched.
    """
    if processes_stopped is not True:
        raise ValueError('Önceki işlemin tüm alt süreçlerinin durduğu açıkça onaylanmalı')
    path, owner = validate(job)
    with _lease(path):
        if validate(path)[1] != owner:
            raise ValueError('İş sahipliği değişti')
        raw, digest = _read_marker(path)
        value = _decode(raw, owner) if raw is not None else None
        retry = _retry_stage(value, owner)
        if (not value or digest != marker_sha256 or retry is None):
            raise ValueError('Kilit değişti veya yerel test/derleme/imzalama kurtarması desteklenmiyor')
        from common_job_workspace import state
        if any(s in state(path)['steps'] for s in ('draft', 'publish', 'remote_verify')):
            raise ValueError('Uzak yayın durumu ayrıca incelenmeli; kilit kaldırılmadı')
        invalidate(path, retry)
        if validate(path)[1] != owner or _read_marker(path)[0] != raw:
            raise ValueError('İş sahipliği veya kilit değişti')
        _marker(path).unlink()
        return {'recovered': True, 'retry_stage': retry,
                **({'interrupted_operation': value['operation'], 'new_build_required': True}
                   if owner['app'] == 'generic-project' else {}),
                'execution_authorized': False, 'publication_authorized': False}


def assert_held(path, owner, *, operation=None):
    """Only the process and thread holding this exact marker may enter a gate."""
    for current, identity, held, pid, thread in reversed(_HELD.get()):
        if (current == path and identity == owner and pid == os.getpid()
                and thread == get_ident() and _read_marker(path)[0] == held['raw']):
            if operation is not None and held['active_operation'] != operation:
                raise ValueError('Etkin iş kilidi bu işlem aşamasına ait değil')
            return
    raise ValueError('Etkin iş kilidi gerekli veya kilit değişti')


@contextmanager
def review_scope(job):
    """Exclude cooperating writers during a read-only proof review.

    No mutation marker is created and no recovery is attempted. An existing
    marker must be reported without inspecting files that could be changing.
    """
    path, owner = validate(job)
    if operation_status(path)['marker_present']:
        yield False
        return
    with _lease(path):
        if validate(path)[1] != owner:
            raise ValueError('İş sahipliği değişti')
        yield True
