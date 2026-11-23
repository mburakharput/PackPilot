"""Closing must not wait for a read-only inspection or emit after shutdown."""
import threading
from types import SimpleNamespace
from qt_close_state import active_close_blockers
from source_inspection_worker import start_source_inspection


class _Alive:
    def is_alive(self):
        return True


class _QtWorker:
    def isRunning(self):
        return True


def test_read_only_preview_is_reported_but_not_a_qt_shutdown_blocker():
    window = SimpleNamespace(
        _inspection_threads_lock=threading.Lock(),
        _inspection_threads={_Alive()},
        release_center_panel=SimpleNamespace(_source_pr_list_worker=_QtWorker()),
    )
    assert 'source-inspection(1)' in active_close_blockers(window)
    assert active_close_blockers(window, include_operation=False, include_inspections=False) == [
        'release._source_pr_list_worker'
    ]


def test_shutdown_gate_discards_long_running_source_preview_result():
    entered, release = threading.Event(), threading.Event()
    shutdown, lock, threads = threading.Event(), threading.Lock(), set()

    class Signals:
        completed = None
        def __init__(self):
            self.completed = self
            self.delivered = []
        def emit(self, *args):
            self.delivered.append(args)

    signals = Signals()
    def slow_inspect(*args, **kwargs):
        entered.set()
        assert release.wait(3)
        return {'name': 'demo'}

    assert start_source_inspection(
        signals=signals, shutdown=shutdown, threads=threads, threads_lock=lock,
        request_id=1, context=('x','computer','folder'),
        inspect_profile=slow_inspect, field_names=('name',),
    )
    try:
        assert entered.wait(2)
        # This is the same synchronized transition that closeEvent performs.
        with lock:
            shutdown.set()
        assert any(t.is_alive() for t in threads)
    finally:
        release.set()
        for t in list(threads):
            t.join(timeout=3)
    assert not signals.delivered
    assert not threads


def test_main_window_closes_without_waiting_on_read_only_daemon_inspection():
    from pathlib import Path
    source = (Path(__file__).resolve().parents[1] / 'main.py').read_text(encoding='utf8')
    close = source.split('def closeEvent(self, event):', 1)[1].split('\n    @staticmethod', 1)[0]
    assert 'include_inspections=False' in close
    assert 'with self._inspection_threads_lock:' in close
    assert 'self._inspection_shutting_down.set()' in close
    assert 'super().closeEvent(event)' in close
