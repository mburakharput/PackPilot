"""Source workers must not retain destroyed Qt signal owners."""
from pathlib import Path


def test_source_threads_use_weak_signals_and_track_lifecycle():
    source = (Path(__file__).resolve().parents[1] / 'main.py').read_text(encoding='utf-8')
    assert 'self._inspection_threads = set()' in source
    assert 'self._inspection_threads_lock = threading.Lock()' in source
    assert 'self._inspection_shutting_down = threading.Event()' in source
    worker = (Path(__file__).resolve().parents[1] / 'src/packaging/source_inspection_worker.py').read_text(encoding='utf-8')
    profile = (Path(__file__).resolve().parents[1] / 'src/packaging/expert_profile_actions.py').read_text(encoding='utf-8').split('def _refresh_expert_profile(', 1)[1]
    assert 'start_source_inspection(' in profile
    assert 'shutdown=self._inspection_shutting_down' in profile
    for needle in ('weakref.ref(signals)', 'except RuntimeError as exc:',
                   'signals_ref()', 'threads.discard(threading.current_thread())',
                   'worker.start()'):
        assert needle in worker
    local = source.split('def _request_local_version_hint(', 1)[1].split('\n    def ', 1)[0]
    for needle in ('weakref.ref(self._profile_inspection_signals)',
                   'except RuntimeError as exc:', 'signals_ref()',
                   'threads.discard(threading.current_thread())', 'worker.start()'):
        assert needle in local


def test_window_close_detaches_read_only_inspection_but_keeps_qt_workers():
    source = (Path(__file__).resolve().parents[1] / 'main.py').read_text(encoding='utf-8')
    close = source.split('def closeEvent(self, event):', 1)[1].split('\n    @staticmethod', 1)[0]
    assert 'active_close_blockers(self, include_operation=False, include_inspections=False)' in close
    inventory = (Path(__file__).resolve().parents[1] / 'src/ui/qt_close_state.py').read_text(encoding='utf-8')
    assert 'worker.is_alive()' in inventory
    assert 'event.ignore()' in close
    assert 'self._inspection_shutting_down.set()' in close
    assert 'super().closeEvent(event)' in close


def test_window_close_retries_are_coalesced_and_stopped_on_accepted_close():
    source = (Path(__file__).resolve().parents[1] / 'main.py').read_text(encoding='utf-8')
    close = source.split('def closeEvent(self, event):', 1)[1].split('\n    @staticmethod', 1)[0]
    helper = source.split('def _defer_close_until_workers_finish(self, event):', 1)[1].split('\n    def closeEvent', 1)[0]
    assert 'self._close_retry_timer = QTimer(self)' in source
    assert 'self._close_retry_timer.setSingleShot(True)' in source
    assert 'if not self._close_retry_timer.isActive():' in helper
    assert 'self._defer_close_until_workers_finish(event)' in close
    assert 'QTimer.singleShot(200, self.close)' not in close
    assert 'QTimer.singleShot(500, self.close)' not in close
    assert 'self._close_retry_timer.stop()' in close


def test_deferred_close_method_schedules_only_one_retry_without_qt_runtime():
    """Execute the pure retry decision against a fake timer/event."""
    import ast
    source = (Path(__file__).resolve().parents[1] / 'main.py').read_text(encoding='utf-8')
    tree = ast.parse(source)
    main_class = next(node for node in tree.body if isinstance(node, ast.ClassDef) and node.name == 'MainWindow')
    method = next(node for node in main_class.body if isinstance(node, ast.FunctionDef)
                  and node.name == '_defer_close_until_workers_finish')
    code = compile(ast.Module(body=[method], type_ignores=[]), '<close-retry>', 'exec')
    namespace = {}
    exec(code, namespace)

    class Timer:
        active = False
        starts = 0

        def isActive(self):
            return self.active

        def start(self):
            self.active = True
            self.starts += 1

    class Event:
        ignored = 0

        def ignore(self):
            self.ignored += 1

    class Host:
        _close_retry_timer = Timer()

    host, event = Host(), Event()
    for _ in range(10):
        namespace['_defer_close_until_workers_finish'](host, event)
    assert event.ignored == 10
    assert host._close_retry_timer.starts == 1
