"""r233 rapid source switches must not spawn unbounded workers or emit stale data."""
import threading
from source_inspection_worker import start_source_inspection, inspect_source_safely


class Signals:
    def __init__(self):
        self.completed = self
        self.calls = []
        self.done = threading.Event()
    def emit(self, *args):
        self.calls.append(args)
        self.done.set()


def test_latest_only_under_rapid_source_switch():
    signals = Signals()
    shutdown, lock, active = threading.Event(), threading.Lock(), set()
    entered, release = threading.Event(), threading.Event()
    inspected = []
    def old(source, **kwargs):
        entered.set()
        assert release.wait(5)
        inspected.append(source)
        return {'name': 'obsolete'}
    def recent(source, **kwargs):
        inspected.append(source)
        return {'name': source}
    def submit(number, source, inspect):
        return start_source_inspection(signals=signals, shutdown=shutdown,
            threads=active, threads_lock=lock, request_id=number,
            context=('app', 'github', source), inspect_profile=inspect,
            field_names=('name',))
    assert submit(1, 'old', old)
    assert entered.wait(3)
    for number in range(2, 102):
        assert submit(number, str(number), recent)
        assert len(active) == 1
    release.set()
    assert signals.done.wait(5)
    for worker in list(active):
        worker.join(5)
    assert inspected == ['old', '101']
    assert [item[0] for item in signals.calls] == [101]
    assert not active


def test_reuse_prior_intelligence_does_not_rescan(tmp_path, monkeypatch):
    (tmp_path / 'pyproject.toml').write_text('[project]\nname="demo"\n')
    from source_intelligence import inspect_local_identity
    def fail(*_args):
        raise AssertionError('Duplicate intelligence scan')
    monkeypatch.setattr('source_intelligence.inspect_local_identity', fail)
    original = {'name': 'demo', '_source_intelligence': {'execution_authorized': False}}
    assert inspect_source_safely(('a','computer',str(tmp_path)),
        lambda *_args, **_kwargs: original.copy(), ('name',)) == original


def test_shutdown_drops_pending_and_blocks_emission():
    signals=Signals();shutdown=threading.Event(); lock=threading.Lock(); active=set()
    entered=threading.Event(); release=threading.Event()
    def slow(*_args,**_kwargs):
        entered.set(); assert release.wait(5); return {'name': 'stale'}
    for i in (1,):
        assert start_source_inspection(signals=signals, shutdown=shutdown,
            threads=active, threads_lock=lock, request_id=i,
            context=('a','github','old'), inspect_profile=slow, field_names=('name',))
    assert entered.wait(3)
    assert start_source_inspection(signals=signals, shutdown=shutdown,
        threads=active, threads_lock=lock, request_id=2,
        context=('a','github','new'), inspect_profile=slow, field_names=('name',))
    with lock:
        shutdown.set()
    release.set()
    for worker in list(active): worker.join(5)
    assert not signals.calls
    assert not active
