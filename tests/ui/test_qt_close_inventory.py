"""Test a unified shutdown inventory without requiring a Qt GUI."""
import threading
from types import SimpleNamespace
from qt_close_state import active_close_blockers


class Worker:
    def __init__(self, running):
        self.running = running

    def isRunning(self):
        return self.running


class Inspection:
    def __init__(self, alive):
        self.alive = alive

    def is_alive(self):
        return self.alive


def test_tracks_source_inspections_and_all_release_workers():
    lock = threading.Lock()
    window = SimpleNamespace(
        _inspection_threads_lock=lock,
        _inspection_threads={Inspection(True), Inspection(False)},
        _engineering_task_worker=Worker(True),
        release_center_panel=SimpleNamespace(
            _source_pr_list_worker=Worker(True),
            _source_profile_worker=Worker(True),
            _security_audit_worker=Worker(True),
            _private_repo_check_worker=Worker(False)),
        recovery_panel=SimpleNamespace(_logo_workers=[Worker(True), Worker(False)]),
        thread=Worker(True),
    )
    active = active_close_blockers(window)
    assert active == [
        'source-inspection(1)',
        'window._engineering_task_worker',
        'release._source_profile_worker',
        'release._source_pr_list_worker',
        'release._security_audit_worker',
        'recovery._logo_workers[0]',
        'window.thread',
    ]
    assert 'window.thread' not in active_close_blockers(window, include_operation=False)


def test_worker_inventory_is_read_only_and_empty_after_completion():
    first = Worker(True)
    window = SimpleNamespace(
        _inspection_threads_lock=threading.Lock(),
        _inspection_threads={Inspection(False)},
        release_center_panel=SimpleNamespace(_repository_worker=first),
    )
    assert active_close_blockers(window) == ['release._repository_worker']
    assert first.running is True  # The probe must never cancel background work.
    first.running = False
    assert active_close_blockers(window) == []


def test_missing_panels_and_deleted_qt_wrappers_do_not_crash_inventory():
    class Deleted:
        def isRunning(self):
            raise RuntimeError('Internal C++ object already deleted')

    window = SimpleNamespace(login_thread=Deleted())
    assert active_close_blockers(window) == []
