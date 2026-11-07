"""Application-agnostic, durable queue for local packaging operations.

The queue stores *identifiers*, never shell commands or secrets. Execution must
be dispatched through a caller-owned, trusted operation registry.
"""
from __future__ import annotations

import json
import os
import re
import tempfile
import threading
import uuid
from datetime import datetime, timezone
from pathlib import Path

STATUSES = frozenset({'queued', 'running', 'failed', 'completed', 'cancelled', 'interrupted'})
_TERMINAL = frozenset({'failed', 'completed', 'cancelled', 'interrupted'})
_LOCK = threading.RLock()


def _now():
    return datetime.now(timezone.utc).isoformat()


def _string(value, label):
    if not isinstance(value, str) or not value.strip() or len(value) > 128:
        raise ValueError(f'Geçersiz {label}')
    return value.strip()


class OperationQueue:
    def __init__(self, path):
        self.path = Path(path)

    def _read(self):
        if not self.path.exists():
            return {'schema': 1, 'jobs': []}
        data = json.loads(self.path.read_text(encoding='utf-8'))
        if (not isinstance(data, dict) or data.get('schema') != 1
                or not isinstance(data.get('jobs'), list)):
            raise ValueError('Kuyruk kayıt biçimi geçersiz')
        for job in data['jobs']:
            if not isinstance(job, dict) or job.get('status') not in STATUSES:
                raise ValueError('Kuyruk içeriği geçersiz')
        return data

    def _write(self, data):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        temp_name = None
        try:
            with tempfile.NamedTemporaryFile(mode='w', encoding='utf-8',
                                             dir=self.path.parent, prefix='.queue-',
                                             suffix='.tmp', delete=False) as stream:
                temp_name = stream.name
                json.dump(data, stream, ensure_ascii=False, indent=2)
                stream.flush()
                os.fsync(stream.fileno())
            os.replace(temp_name, self.path)
        finally:
            if temp_name and os.path.exists(temp_name):
                os.unlink(temp_name)

    def _modify(self, change):
        with _LOCK:
            data = self._read()
            result = change(data['jobs'])
            self._write(data)
            return result

    def list(self):
        with _LOCK:
            return json.loads(json.dumps(self._read()['jobs']))

    def submit(self, app, operation, stages):
        app, operation = _string(app, 'uygulama'), _string(operation, 'işlem')
        if (not isinstance(stages, (tuple, list)) or not stages
                or any(not isinstance(s, str) or not s.strip() or len(s) > 128 for s in stages)):
            raise ValueError('İşlem aşamaları geçersiz')
        if len(set(stages)) != len(stages):
            raise ValueError('Aşama kimlikleri benzersiz olmalı')
        job = {'id': uuid.uuid4().hex, 'app': app, 'operation': operation,
               'stages': list(stages), 'status': 'queued', 'current': None,
               'completed': [], 'attempt': 0, 'error': None, 'progress': 0, 'detail': '', 'updated_at': _now()}
        self._modify(lambda jobs: jobs.append(job))
        return job['id']

    def record_external_result(self, app, operation, success, stages, detail='', error=None, *,
                               cancelled=False, source_evidence=None, signing_evidence=None):
        """Log a completed main-workflow job without consuming queued work.

        This method records an observed subprocess result; it never executes a
        queued operation or grants signing/publishing permissions.
        """
        app, operation = _string(app, 'uygulama'), _string(operation, 'işlem')
        if type(success) is not bool or type(cancelled) is not bool or success and cancelled:
            raise ValueError('Harici işlem sonucu geçersiz')
        if not isinstance(stages, (tuple, list)) or not stages or any(not isinstance(x, str) or not x for x in stages):
            raise ValueError('Geçersiz aşama listesi')
        if len(detail) > 240:
            detail = detail[:240]
        job = {'id': uuid.uuid4().hex, 'app': app, 'operation': operation,
               'stages': list(stages), 'status': 'completed' if success else 'cancelled' if cancelled else 'failed',
               'current': None, 'completed': list(stages) if success else [],
               'attempt': 1, 'error': None if success else str(error or ('İşlem durduruldu' if cancelled else 'İşlem başarısız'))[:500],
               'progress': 100 if success else 0, 'detail': detail, 'updated_at': _now()}
        if source_evidence is not None:
            if (not isinstance(source_evidence, dict) or source_evidence.get('app') != app
                    or source_evidence.get('source_type') != 'local'
                    or not isinstance(source_evidence.get('project_root'), str)
                    or not isinstance(source_evidence.get('entrypoint'), str)
                    or not isinstance(source_evidence.get('technology'), dict)
                    or not isinstance(source_evidence.get('source_sha256'), str)
                    or not re.fullmatch(r'[0-9a-f]{64}', source_evidence['source_sha256'])
                    or type(source_evidence.get('commit_verified')) is not bool):
                raise ValueError('Yerel kaynak kanıtı geçersiz veya uygulamayla uyuşmuyor')
            commit = source_evidence.get('commit_sha')
            if commit is not None and (not isinstance(commit, str) or not re.fullmatch(r'[0-9a-f]{40}', commit)):
                raise ValueError('Yerel Git commit SHA biçimi geçersiz')
            if source_evidence['commit_verified'] and commit is None:
                raise ValueError('Doğrulanmış yerel Git commit’i eksik')
            job['source_evidence'] = json.loads(json.dumps(source_evidence))
        if signing_evidence is not None:
            if (not isinstance(signing_evidence, dict) or signing_evidence.get('app') != app
                    or signing_evidence.get('status') not in {'verified', 'unsupported', 'skipped'}
                    or signing_evidence.get('published') is not False):
                raise ValueError('İmza kanıtı geçersiz veya uygulamayla uyuşmuyor')
            if signing_evidence['status'] == 'verified':
                fingerprint = signing_evidence.get('trusted_key_fingerprint')
                if (not re.fullmatch(r'[0-9a-f]{64}', str(fingerprint or ''))
                        or signing_evidence.get('package_signature_verified') is not True
                        or signing_evidence.get('manifest_signature_verified') is not True
                        or signing_evidence.get('signed_receipt_signature_verified') is not True
                        or not isinstance(signing_evidence.get('artifact_sha256'), str)
                        or not re.fullmatch(r'[0-9a-f]{64}', signing_evidence['artifact_sha256'])):
                    raise ValueError('Bağımsız doğrulama işaretleri eksik')
            job['signing_evidence'] = json.loads(json.dumps(signing_evidence))
        self._modify(lambda jobs: jobs.append(job))
        return job['id']

    @staticmethod
    def _get(jobs, job_id):
        return next((j for j in jobs if j['id'] == job_id), None)

    def start_next(self):
        def start(jobs):
            if any(j['status'] == 'running' for j in jobs):
                return None
            job = next((j for j in jobs if j['status'] == 'queued'), None)
            if job is None:
                return None
            job.update(status='running', attempt=job['attempt'] + 1,
                       current=job['stages'][0], completed=[], progress=0, detail='', error=None, updated_at=_now())
            return json.loads(json.dumps(job))
        return self._modify(start)

    def advance(self, job_id, stage, success, error=None):
        def update(jobs):
            job = self._get(jobs, job_id)
            if job is None or job['status'] != 'running' or job['current'] != stage:
                raise ValueError('Aşama sırası veya işlem durumu geçersiz')
            if success:
                job['completed'].append(stage)
                if len(job['completed']) == len(job['stages']):
                    job.update(status='completed', current=None, progress=100, detail='Tamamlandı')
                else:
                    job['current'] = job['stages'][len(job['completed'])]
            else:
                job.update(status='failed', current=None,
                           error=str(error or 'Aşama başarısız')[:500])
            job['updated_at'] = _now()
            return json.loads(json.dumps(job))
        return self._modify(update)

    def update_progress(self, job_id, percent, detail):
        """Record trustworthy workflow milestones while the job is running.

        Percentages represent completed checkpoints, not elapsed-time estimates.
        """
        if type(percent) is not int or not 0 <= percent <= 99:
            raise ValueError('Geçersiz ilerleme yüzdesi')
        if not isinstance(detail, str) or len(detail) > 240:
            raise ValueError('Geçersiz aşama açıklaması')
        def update(jobs):
            job = self._get(jobs, job_id)
            if job is None or job['status'] != 'running':
                raise ValueError('Yalnızca çalışan işlem güncellenebilir')
            if percent < job.get('progress', 0):
                raise ValueError('İlerleme geriye alınamaz')
            job.update(progress=percent, detail=detail, updated_at=_now())
        self._modify(update)

    def cancel_queued(self, job_id):
        def cancel(jobs):
            job = self._get(jobs, job_id)
            if job is None or job['status'] != 'queued':
                raise ValueError('Yalnızca bekleyen işler iptal edilebilir')
            job.update(status='cancelled', updated_at=_now())
        self._modify(cancel)

    def recover_interrupted(self):
        """After restart, running jobs become blocked; never auto-resume side effects."""
        def recover(jobs):
            count = 0
            for job in jobs:
                if job['status'] == 'running':
                    job.update(status='interrupted', current=None,
                               error='Beklenmeyen kapanış: işlemin çıktıları ayrıca doğrulanmalı',
                               updated_at=_now())
                    count += 1
            return count
        return self._modify(recover)

    def retry_from_start(self, job_id, *, evidence_checked=False):
        """Explicit retry, with evidence check; NEVER skip earlier side-effecting stages."""
        if evidence_checked is not True:
            raise ValueError('Yeniden denemeden önce üretilmiş çıktılar doğrulanmalı')
        def retry(jobs):
            job = self._get(jobs, job_id)
            if job is None or job['status'] not in {'failed', 'interrupted'}:
                raise ValueError('Yalnızca başarısız veya kesilen işlem yeniden denenebilir')
            job.update(status='queued', completed=[], current=None, progress=0, detail='', error=None, updated_at=_now())
        self._modify(retry)

    def run_next(self, registered_operations):
        """Dispatch via trusted callbacks: {operation_name: (job, stage) -> bool}.

        The callback must validate app identity and desired operation permissions.
        Non-success or exception stops the job. No publish/sign bypass is supplied.
        """
        job = self.start_next()
        if job is None:
            return None
        callback = registered_operations.get(job['operation'])
        if not callable(callback):
            self.advance(job['id'], job['current'], False, 'Tanımsız işlem: güvenli durdurma')
            return job['id']
        for stage in job['stages']:
            try:
                result = callback(dict(job), stage)
                if result is not True:
                    self.advance(job['id'], stage, False, 'Aşama başarısız')
                    break
            except Exception as exc:
                self.advance(job['id'], stage, False, f'{type(exc).__name__}: {exc}')
                break
            self.advance(job['id'], stage, True)
        return job['id']
