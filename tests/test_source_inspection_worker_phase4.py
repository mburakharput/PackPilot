"""Behavior-level coverage for extracted asynchronous source inspector."""
import threading
import time
import source_inspection_worker as worker


def test_safe_inspection_preserves_identity_and_icon():
    calls = []
    def inspect(path, *, mode, include_icon):
        calls.append((path, mode, include_icon))
        return {'name': 'demo', '_icon_bytes': b'ico', '_commit': 'cafe'}
    assert worker.inspect_source_safely(('x', 'github', 'org/demo'), inspect, ('name',)) == {
        'name':'demo', '_icon_bytes':b'ico', '_commit':'cafe'}
    assert calls == [('org/demo', 'github', True)]


def test_unexpected_inspection_error_reports_completion_without_secrets():
    def crash(*args, **kwargs):
        raise LookupError('secret: github_pat_private_token')
    result = worker.inspect_source_safely(('x', 'github', 'org/demo'), crash, ('name','version'))
    assert result['name'] == result['version'] == ''
    assert result['_inspection_error'] == worker.inspection_failure('github')
    assert 'github_pat_' not in str(result)


class RecordingSignal:
    def __init__(self):
        self.called = []
        self.completed = self
        self.event = threading.Event()
    def emit(self, *args):
        self.called.append(args)
        self.event.set()


def test_async_worker_completes_and_removes_thread():
    signals = RecordingSignal()
    shutdown = threading.Event()
    threads, lock = set(), threading.Lock()
    assert worker.start_source_inspection(
        signals=signals, shutdown=shutdown, threads=threads, threads_lock=lock,
        request_id=4, context=('id','computer','/source'),
        inspect_profile=lambda *a,**k:{'name':'demo','_icon_bytes':b'icon'},
        field_names=('name',))
    assert signals.event.wait(3)
    assert signals.called == [(4,('id','computer','/source'),{'name':'demo'},b'icon')]
    # Signal emission occurs before the worker's finally cleanup.
    for thread in list(threads):
        thread.join(timeout=3)
    assert not threads


def test_shutdown_rejects_new_inspection():
    signals=RecordingSignal()
    shutdown=threading.Event()
    shutdown.set()
    threads=set()
    assert not worker.start_source_inspection(
        signals=signals, shutdown=shutdown, threads=threads, threads_lock=threading.Lock(),
        request_id=1, context=('id','github','x'), inspect_profile=lambda *_:None,
        field_names=('name',))
    assert threads == set() and not signals.called


def test_shutdown_during_inspection_drops_result_and_drains_thread():
    signals=RecordingSignal(); shutdown=threading.Event(); entered=threading.Event(); release=threading.Event()
    threads=set();lock=threading.Lock()
    def inspect(*a, **k):
        entered.set()
        assert release.wait(3)
        return {'name':'demo'}
    assert worker.start_source_inspection(signals=signals, shutdown=shutdown, threads=threads,
        threads_lock=lock, request_id=5, context=('id','github','x'),
        inspect_profile=inspect, field_names=('name',))
    assert entered.wait(3)
    shutdown.set()
    release.set()
    for thread in list(threads):thread.join(timeout=3)
    assert not signals.called and not threads


def test_main_guards_both_request_and_source_selection():
    from pathlib import Path
    main=(Path(__file__).resolve().parents[1]/'src/packaging/expert_profile_actions.py').read_text(encoding='utf8')
    callback=main.split('def _on_profile_inspected(',1)[1].split('def _refresh_expert_profile(',1)[0]
    assert 'request_id != self._profile_inspection_id' in callback
    assert 'context != self._expert_profile_context()' in callback
    assert 'self._expert_source_pending = False' in callback
