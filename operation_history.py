"""Read-only job history and explicitly verified artifact evidence.

Evidence entries attest to file bytes only; they do not attest signing or publication.
"""
import hashlib
import json
import os
import tempfile
import threading
from datetime import datetime, timezone
from pathlib import Path

from common_operation_queue import OperationQueue
from path_safety import resolve_existing


def _regular_path(path):
    raw = Path(path).expanduser()
    if any(p.is_symlink() or p.is_junction() for p in (raw, *raw.parents)):
        raise ValueError('Kanıt yolu bağlantı içeremez')
    result = resolve_existing(raw)
    if not result.is_file():
        raise ValueError('Kanıt düzenli bir dosya olmalı')
    return result

_LOCK = threading.RLock()


def _utc():
    return datetime.now(timezone.utc).isoformat()


class OperationHistory:
    def __init__(self, queue_path, evidence_path=None):
        self.queue = OperationQueue(queue_path)
        self.evidence_path = Path(evidence_path or str(queue_path) + '.evidence.json')

    def jobs(self, app=None):
        jobs = self.queue.list()
        if app is not None:
            jobs = [job for job in jobs if job['app'] == app]
        return sorted(jobs, key=lambda j: j.get('updated_at', ''), reverse=True)

    def _read(self):
        if not self.evidence_path.exists():
            return {'schema': 1, 'items': []}
        data = json.loads(self.evidence_path.read_text(encoding='utf-8'))
        if not isinstance(data, dict) or data.get('schema') != 1 or not isinstance(data.get('items'), list):
            raise ValueError('Kanıt kaydı biçimi geçersiz')
        return data

    def _write(self, data):
        self.evidence_path.parent.mkdir(parents=True, exist_ok=True)
        name = None
        try:
            with tempfile.NamedTemporaryFile(mode='w', encoding='utf-8', dir=self.evidence_path.parent,
                                             prefix='.evidence-', suffix='.tmp', delete=False) as stream:
                name = stream.name
                json.dump(data, stream, indent=2, ensure_ascii=False)
                stream.flush()
                os.fsync(stream.fileno())
            os.replace(name, self.evidence_path)
        finally:
            if name and os.path.exists(name):
                os.unlink(name)

    def evidence(self, job_id=None):
        with _LOCK:
            items = self._read()['items']
            return [dict(item) for item in items if job_id is None or item['job_id'] == job_id]

    def record_file(self, job_id, path):
        """Record the actual hash of an existing regular file for a completed job."""
        jobs = self.queue.list()
        job = next((item for item in jobs if item['id'] == job_id), None)
        if job is None or job['status'] != 'completed':
            raise ValueError('Kanıt yalnızca tamamlanan bir işleme eklenebilir')
        path = _regular_path(path)
        if not path.is_file() or path.is_symlink():
            raise ValueError('Kanıt düzenli bir dosya olmalı')
        stat_before = path.stat()
        digest = hashlib.sha256()
        with path.open('rb') as stream:
            for chunk in iter(lambda: stream.read(1024 * 1024), b''):
                digest.update(chunk)
        stat_after = path.stat()
        if (stat_before.st_size, stat_before.st_mtime_ns, stat_before.st_ino) != (stat_after.st_size, stat_after.st_mtime_ns, stat_after.st_ino):
            raise ValueError('Dosya okunurken değişti; kanıt kaydedilmedi')
        entry = {'job_id': job_id, 'app': job['app'], 'operation': job['operation'],
                 'attempt': job['attempt'], 'file': str(path), 'size': stat_after.st_size,
                 'sha256': digest.hexdigest(), 'recorded_at': _utc(),
                 'scope': 'sha256-only-not-signature-or-publication'}
        with _LOCK:
            data = self._read()
            data['items'].append(entry)
            self._write(data)
        return dict(entry)

    def verify_file(self, entry):
        try:
            path = _regular_path(entry['file'])
        except (OSError, ValueError):
            return False
        digest = hashlib.sha256()
        with path.open('rb') as stream:
            for chunk in iter(lambda: stream.read(1024 * 1024), b''):
                digest.update(chunk)
        return digest.hexdigest() == entry['sha256'] and path.stat().st_size == entry['size']
