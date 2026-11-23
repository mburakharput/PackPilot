"""Bounded asynchronous source inspection with latest-request wins.

At most one worker per signal owner is active. While it is busy, rapid source
changes replace (rather than accumulate) queued inspections. No Qt widget is
accessed on a worker thread; the receiving UI slot still checks context/id.
"""
import threading
import weakref


def inspection_diagnostic(mode, exc=None):
    """Stable, non-secret diagnosis for a *source* inspection, not a build.

    Never put exception text, CLI stderr, URLs or credentials into UI logs.
    Follow exception causes only to recognize well-known public error types.
    """
    if mode != 'github':
        return ('LOCAL_READ', 'Kaynak okuma',
                'Yerel kaynak okunamadı. Dosya biçimini ve erişim izinlerini kontrol edin.')
    import subprocess
    from urllib.error import HTTPError, URLError
    causes = []
    cursor = exc
    while cursor is not None and len(causes) < 5:
        causes.append(cursor)
        cursor = getattr(cursor, '__cause__', None)
    # File-scoped manifest failures have explicit, stable diagnostic codes.
    # Avoid importing GitHub transport modules into non-GitHub inspections.
    for cause in causes:
        if type(cause).__name__ == 'ManifestReadError' and hasattr(cause, 'kind'):
            kind = cause.kind
            code = {'fetch': 'GH_MANIFEST_FETCH', 'parse': 'GH_MANIFEST_PARSE',
                    'decode': 'GH_MANIFEST_DECODE', 'size': 'GH_MANIFEST_SIZE',
                    'format': 'GH_MANIFEST_FORMAT', 'path': 'GH_MANIFEST_PATH'}.get(kind, 'GH_MANIFEST')
            path = cause.path
            return (code, 'Manifest okuma', f'Proje yapılandırması ({path}) okunamadı [{code}].')
    message = str(exc or '').casefold()
    if any(isinstance(x, (TimeoutError, subprocess.TimeoutExpired)) for x in causes) or any(
            key in message for key in ('zaman aşımı', 'timeout', 'deadline', 'timed out')):
        return ('GH_TIMEOUT', 'Zaman aşımı',
                'GitHub kaynak incelemesi zaman aşımına uğradı. Büyük depolarda kısmi sonuç korunabilir.')
    codes = [getattr(x, 'code', None) for x in causes if isinstance(x, HTTPError)]
    if 401 in codes:
        return ('GH_AUTH', 'Kimlik doğrulama', 'GitHub kimlik doğrulaması reddedildi (HTTP 401).')
    if 403 in codes:
        return ('GH_FORBIDDEN', 'Erişim / API sınırı',
                'GitHub erişimi reddedildi veya API sınırına ulaşıldı (HTTP 403).')
    if 404 in codes:
        return ('GH_NOT_FOUND', 'Depo veya dosya erişimi',
                'GitHub kaynağı bulunamadı ya da hesabın bu kaynağa erişim yetkisi yok (HTTP 404).')
    if any(isinstance(x, URLError) for x in causes):
        return ('GH_NETWORK', 'Ağ bağlantısı', 'GitHub API bağlantısı kurulamadı.')
    if 'ağacı eksik' in message or 'kök ağacı' in message or 'çok büyük' in message:
        return ('GH_TREE', 'Dosya envanteri', 'GitHub dosya ağacı alınamadı veya eksik döndü.')
    if 'commit sha' in message or 'varsayılan dal' in message or 'commit' in message:
        return ('GH_REVISION', 'Depo sürümü', 'GitHub dal veya commit bilgisi doğrulanamadı.')
    if 'manifest' in message or 'bilgi dosyası' in message or 'metadata' in message:
        return ('GH_MANIFEST', 'Manifest okuma', 'GitHub proje yapılandırması okunamadı.')
    if 'kimliği doğrulanamadı' in message or 'depo' in message and 'kimlik' in message:
        return ('GH_REPOSITORY', 'Depo erişimi', 'GitHub depo kimliği doğrulanamadı.')
    return ('GH_INSPECTION', 'Kaynak çözümleme',
            'GitHub kaynak incelemesi başarısız. Ayrıntı için hata kodunu bildirin.')


def inspection_failure(mode, exc=None):
    return inspection_diagnostic(mode, exc)[2]

def inspect_source_safely(context, inspect_profile, field_names):
    """Use existing source evidence, enriching only when absent, off the UI thread."""
    try:
        result = inspect_profile(context[2], mode=context[1], include_icon=True)
        if (isinstance(result, dict) and context[1] == 'computer' and
                context[2] and '_source_intelligence' not in result):
            try:
                from pathlib import Path
                from source_intelligence import inspect_local_identity, inspect_zip_identity
                from zipfile import is_zipfile
                path = Path(context[2]).expanduser()
                if path.is_dir():
                    result['_source_intelligence'] = inspect_local_identity(path)
                elif path.is_file() and is_zipfile(path):
                    result['_source_intelligence'] = inspect_zip_identity(path)
            except (OSError, ValueError, TypeError, KeyError, UnicodeError, RuntimeError):
                result['_source_intelligence_status'] = 'unavailable'
        return result
    except Exception as exc:
        result = {key: '' for key in field_names}
        code, stage, description = inspection_diagnostic(context[1], exc)
        result['_inspection_error'] = description
        result['_inspection_code'] = code
        result['_inspection_stage'] = stage
        return result


def start_source_inspection(*, signals, shutdown, threads, threads_lock,
                            request_id, context, inspect_profile, field_names):
    """Queue only newest pending inspection; suppress all stale completions.

    Inspection itself is non-interruptible (read-only source adapters may block);
    superseded requests finish silently. No thread is spawned for each click.
    """
    signals_ref = weakref.ref(signals)
    with threads_lock:
        if shutdown.is_set():
            return False
        state = getattr(signals, '_packpilot_inspection_state', None)
        if state is None:
            state = {'latest': None, 'pending': None, 'active': False}
            setattr(signals, '_packpilot_inspection_state', state)
        job = (request_id, context, inspect_profile, tuple(field_names))
        state['latest'] = request_id
        state['pending'] = job
        if state['active']:
            return True
        state['active'] = True

        def inspect_in_background():
            # All decisions about queue ownership and worker retirement use
            # the same lock as submitters. Never clear a pending request in a
            # finally block after a new submitter has observed active=True.
            try:
                while True:
                    with threads_lock:
                        if shutdown.is_set():
                            state['pending'] = None
                            state['active'] = False
                            return
                        current = state['pending']
                        if current is None:
                            state['active'] = False
                            return
                        state['pending'] = None
                    rid, source_context, inspector, fields = current
                    detected = inspect_source_safely(source_context, inspector, fields)
                    # Qt signals can invoke synchronous handlers: do not emit
                    # while holding the queue lock (handlers may resubmit).
                    with threads_lock:
                        deliver = not shutdown.is_set() and state['latest'] == rid
                        owner = signals_ref() if deliver else None
                    if owner is not None:
                        try:
                            icon = detected.pop('_icon_bytes', None)
                            owner.completed.emit(rid, source_context, detected, icon)
                        except RuntimeError as exc:
                            if 'deleted' not in str(exc).lower():
                                raise
            finally:
                with threads_lock:
                    # In an unexpected worker failure, do not leave the UI
                    # believing a dead thread still owns the queue.
                    state['active'] = False
                    state['pending'] = None
                    threads.discard(threading.current_thread())

        worker = threading.Thread(target=inspect_in_background, daemon=True,
                                  name='packpilot-source-inspection')
        threads.add(worker)
        try:
            worker.start()
        except BaseException:
            state['active'] = False
            state['pending'] = None
            threads.discard(worker)
            raise
    return True
