"""Optional asynchronous, deduplicated source inspection facade.

Does not start on import, alter files, execute source commands or contact GitHub.
The UI owns scheduling and supplies validated local or ZIP paths. Results are
in-memory only and scoped to explicit source fingerprints; no secret storage.
"""
from __future__ import annotations
from concurrent.futures import ThreadPoolExecutor, Future
from threading import RLock
import os

from source_intelligence import (inspect_local_identity, inspect_zip_identity,
    inspect_local_component_identity, inspect_zip_component_identity)
from local_source_prepare import _path_has_link_component
from path_safety import resolve_existing


class SourceIntelligenceWorker:
    """Read-only bounded worker; callers opt in and poll returned Futures.

    ZIP observations are cached by archive metadata. Local directories are
    intentionally re-inspected on each submission: a nested manifest may change
    without changing the top-level directory stat. This avoids stale identities
    without performing any recursive scan on the caller/UI thread.
    """
    def __init__(self, max_workers=2, max_cache=32):
        if not isinstance(max_workers, int) or not 1 <= max_workers <= 4:
            raise ValueError('worker bound must be 1..4')
        if not isinstance(max_cache, int) or not 1 <= max_cache <= 256:
            raise ValueError('cache bound must be 1..256')
        self._pool = ThreadPoolExecutor(max_workers=max_workers, thread_name_prefix='source-intelligence')
        self._lock = RLock()
        self._cache = {}
        self._inflight = {}
        self._max_cache = max_cache
        self._closed = False

    def submit(self, source, *, kind='local', component=None, refresh=False):
        if kind not in ('local', 'zip'):
            raise ValueError('Only local source directories or ZIP archives supported')
        if _path_has_link_component(source):
            raise ValueError('Kaynak yolu bağlantı içeriyor')
        path = resolve_existing(source)
        if kind == 'local' and not path.is_dir():
            raise ValueError('Expected project directory')
        if kind == 'zip' and not path.is_file():
            raise ValueError('Expected archive file')
        # Validate the selection before scheduling, including cache hits.
        if component is not None:
            from pathlib import PurePosixPath
            if (not isinstance(component, str) or not component or len(component) > 240
                    or '\\' in component or ':' in component or '\x00' in component
                    or PurePosixPath(component).is_absolute()
                    or any(part in ('.', '..') for part in component.split('/'))
                    or PurePosixPath(component).as_posix() != component):
                raise ValueError('Geçersiz uygulama bileşeni yolu')
        # Do not cross-pollute local/ZIP observations.
        st = path.stat()
        key = (kind, str(path), component, st.st_mtime_ns, st.st_size)
        # A nested file edit may leave directory mtime/size unchanged. Local
        # sources must not reuse cached (or still-in-flight) snapshots.
        cacheable = kind == 'zip'
        with self._lock:
            if self._closed:
                raise RuntimeError('Worker is closed')
            if cacheable and not refresh and key in self._cache:
                fut = Future()
                fut.set_result(self._cache[key])
                return fut
            if cacheable and not refresh and key in self._inflight:
                return self._inflight[key]
            if component is None:
                worker = inspect_local_identity if kind == 'local' else inspect_zip_identity
                fut = self._pool.submit(worker, path)
            else:
                worker = (inspect_local_component_identity if kind == 'local'
                          else inspect_zip_component_identity)
                fut = self._pool.submit(worker, path, component)
            if cacheable:
                self._inflight[key] = fut
                fut.add_done_callback(lambda finished, k=key: self._store(k, finished))
            return fut

    def _store(self, key, future):
        with self._lock:
            if self._inflight.get(key) is future:
                del self._inflight[key]
            if future.cancelled() or future.exception() is not None or self._closed:
                return
            self._cache[key] = future.result()
            if len(self._cache) > self._max_cache:
                oldest = next(iter(self._cache))
                del self._cache[oldest]

    def close(self):
        with self._lock:
            self._closed = True
            self._cache.clear()
        self._pool.shutdown(wait=True, cancel_futures=True)

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.close()
