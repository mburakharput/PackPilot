"""Cooperative local checkpoints; never suspend a process or replay commands.

The GUI owns requests and the worker owns status. Persisted status is diagnostic,
not test/sign/release evidence. Restart recovery must use existing managed jobs.
"""
import hashlib
import json
import os
from pathlib import Path
import re
import time
import uuid
from contextlib import contextmanager
from contextvars import ContextVar

from recovery_storage import read, write

_BINDINGS = {}
_CANCEL_FILE = ContextVar('operation_cancel_file', default=None)


def _regular(path):
    path = Path(path).absolute()
    if any(p.is_symlink() or p.is_junction() for p in (path, *path.parents)):
        raise ValueError('İşlem kontrol yolunda bağlantı reddedildi')
    return path


class Control:
    def __init__(self, path, token):
        self.path = _regular(path)
        self.token = token
        data = read(self.path)
        if (not isinstance(data, dict) or data.get('schema') != 1
                or not re.fullmatch(r'[0-9a-f]{32}', str(token))
                or data.get('token') != token or self.path.name != 'operation-' + token + '.json'
                or not isinstance(data.get('app'), str) or not data['app']):
            raise ValueError('İşlem kontrol sahipliği uyuşmuyor')
        self.app = data['app']

    @classmethod
    def create(cls, directory, app):
        directory = _regular(directory)
        directory.mkdir(parents=True, exist_ok=True)
        if not isinstance(app, str) or not app or len(app) > 128:
            raise ValueError('İşlem uygulaması gerekli')
        token = uuid.uuid4().hex
        path = directory / ('operation-' + token + '.json')
        write(path, {'schema': 1, 'token': token, 'app': app}, exclusive=True)
        control = cls(path, token)
        control.request('running')
        control._status('running', checkpoint='Başlangıç')
        return control

    def _aux(self, kind):
        return _regular(self.path.with_suffix('.' + kind + '.json'))

    def environment(self):
        return {'PILOTAGE_CONTROL_FILE': str(self.path), 'PILOTAGE_CONTROL_TOKEN': self.token}

    def request(self, action):
        self._validate()
        if action not in {'running', 'pause', 'cancel'}:
            raise ValueError('Geçersiz işlem kontrol isteği')
        previous = read(self._aux('request'), {})
        # Cancellation always wins over a late resume click.
        if previous.get('action') == 'cancel' and action != 'cancel':
            raise ValueError('İptal edilen işlem sürdürülemez')
        write(self._aux('request'), {'token': self.token, 'action': action})

    def _validate(self):
        current = Control(self.path, self.token)
        if current.app != self.app:
            raise ValueError('İşlem uygulama kimliği değişti')

    def _action(self):
        self._validate()
        data = read(self._aux('request'))
        if (not isinstance(data, dict) or data.get('token') != self.token
                or data.get('action') not in {'running', 'pause', 'cancel'}):
            raise ValueError('İşlem kontrol isteği eksik veya bozuk')
        return data['action']

    def status(self):
        self._validate()
        data = read(self._aux('status'))
        if not isinstance(data, dict) or data.get('token') != self.token:
            raise ValueError('İşlem kontrol durumu bozuk')
        return data

    def _status(self, phase, **fields):
        write(self._aux('status'), {'token': self.token, 'app': self.app,
              'phase': phase, 'updated_at': time.time(), **fields})

    def bind(self, *, source=None, job=None, trusted_key=None):
        bindings = _BINDINGS.setdefault(str(self.path), {'sources': set(), 'jobs': {}})
        if source is not None:
            source = _regular(source)
            if not source.is_dir():
                raise ValueError('Duraklatılacak kaynak klasörü bulunamadı')
            bindings['sources'].add(str(source))
        if job is not None:
            from common_job_workspace import validate
            path, owner = validate(job)
            if owner['app'] != self.app:
                raise ValueError('Duraklatma işi uygulamayla uyuşmuyor')
            bindings['jobs'][str(path)] = str(_regular(trusted_key)) if trusted_key else None

    def snapshot(self):
        from local_source_prepare import _file_manifest, _source_fingerprint
        from common_job_workspace import validate, state
        from managed_job_evidence import inspect_job
        bindings = _BINDINGS.get(str(self.path), {'sources': (), 'jobs': {}})
        result = {'sources': [], 'jobs': []}
        for source in sorted(bindings['sources']):
            files, _ = _file_manifest(_regular(source))
            result['sources'].append({'path': source, 'sha256': _source_fingerprint(files)})
        for selected in sorted(bindings['jobs']):
            path, owner = validate(selected)
            key = bindings['jobs'][selected]
            inspected = inspect_job(path, trusted_key=key)
            saved = state(path)
            local_stages = {'source', 'test', 'build', 'sign'}
            if set(saved['steps']) & local_stages - set(inspected['verified_steps']):
                raise ValueError('Duraklatılan işte doğrulanamayan aşama var')
            digest = hashlib.sha256(json.dumps(saved, sort_keys=True).encode()).hexdigest()
            result['jobs'].append({'path': str(path), 'owner': owner, 'state_sha256': digest,
                                   'trusted_key_sha256': hashlib.sha256(_regular(key).read_bytes()).hexdigest() if key else None,
                                   'remote_verification_required': bool(set(saved['steps']) & {'draft', 'publish', 'remote_verify'}),
                                   'verified_steps': inspected['verified_steps']})
        return result

    def checkpoint(self, stage, *, cancelled=None, sleep=time.sleep):
        action = self._action()
        if action == 'cancel' or cancelled and cancelled():
            self._status('cancelled', checkpoint=stage)
            raise InterruptedError('İşlem iptal edildi')
        if action != 'pause':
            return
        before = self.snapshot()
        self._status('paused', checkpoint=stage, snapshot=before)
        try:
            while True:
                action = self._action()
                if action == 'cancel' or cancelled and cancelled():
                    self._status('cancelled', checkpoint=stage)
                    raise InterruptedError('Duraklatılan işlem iptal edildi')
                if action == 'running':
                    if self.snapshot() != before:
                        raise ValueError('Duraklama sırasında kaynak, paket veya iş kanıtı değişti')
                    self._status('running', checkpoint=stage)
                    return
                sleep(.15)
        except InterruptedError:
            raise
        except (OSError, ValueError) as exc:
            self._status('blocked', checkpoint=stage, reason=str(exc))
            raise

    def finish(self, result):
        self._status('finished', result=result)
        _BINDINGS.pop(str(self.path), None)


def current():
    path = os.environ.get('PILOTAGE_CONTROL_FILE')
    token = os.environ.get('PILOTAGE_CONTROL_TOKEN')
    if path is None and token is None:
        return None
    if not path or not token:
        raise ValueError('İşlem kontrol ortamı eksik')
    return Control(path, token)


def checkpoint(stage, *, cancelled=None):
    def requested():
        path = _CANCEL_FILE.get()
        return bool(path is not None and Path(path).exists() or cancelled and cancelled())
    control = current()
    if control is not None:
        control.checkpoint(stage, cancelled=requested)
    elif requested():
        raise InterruptedError('İşlem güvenli aşama sınırında iptal edildi')


@contextmanager
def cancellation(path):
    token = _CANCEL_FILE.set(path)
    try:
        yield
    finally:
        _CANCEL_FILE.reset(token)


def bind(**paths):
    control = current()
    if control is not None:
        control.bind(**paths)
