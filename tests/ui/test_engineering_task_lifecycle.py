"""Regression tests for GUI-thread-only engineering result delivery and teardown."""
import threading

from PySide6.QtWidgets import QFrame, QPlainTextEdit, QPushButton, QVBoxLayout
from packpilot_core.ui.engineering_center_panel import EngineeringTaskController, install_engineering_center
from qt_close_state import active_close_blockers
from tool_preview_worker import start_tool_preview


def test_engineering_tasks_repeat_without_qthread_lifetime_race(qtbot):
    host = QFrame()
    qtbot.addWidget(host)
    card = QFrame(host)
    output = QPlainTextEdit(card)
    button = QPushButton(card)
    controller = EngineeringTaskController(host, card, output, (button,))
    caller = threading.get_ident()
    observed = []

    def render(worker_ident):
        observed.append((worker_ident, threading.get_ident(),
                         controller.isRunning(), button.isEnabled()))

    for _ in range(30):
        controller.submit(threading.get_ident, render)
        assert controller.isRunning()
        assert not button.isEnabled()
        assert active_close_blockers(host, include_operation=False) == ['window._engineering_task_worker']
        qtbot.waitUntil(lambda: not controller.isRunning(), timeout=3000)
        assert host._engineering_task_worker is None
        assert button.isEnabled()
        assert active_close_blockers(host, include_operation=False) == []
    assert len(observed) == 30
    assert all(worker != caller and renderer == caller and busy and not enabled
               for worker, renderer, busy, enabled in observed)


def test_pending_task_is_not_replaced_and_error_restores_controls(qtbot):
    host = QFrame()
    qtbot.addWidget(host)
    card = QFrame(host)
    output = QPlainTextEdit(card)
    button = QPushButton(card)
    controller = EngineeringTaskController(host, card, output, (button,))
    started = threading.Event()
    release = threading.Event()
    rendered = []

    def fail():
        started.set()
        if not release.wait(5):
            raise TimeoutError('test gate')
        raise ValueError('controlled failure')

    controller.submit(fail, rendered.append)
    try:
        qtbot.waitUntil(started.is_set, timeout=2000)
        controller.submit(lambda: 'unexpected task', rendered.append)
        assert controller.isRunning()
        assert active_close_blockers(host, include_operation=False) == ['window._engineering_task_worker']
    finally:
        release.set()
        qtbot.waitUntil(lambda: not controller.isRunning(), timeout=3000)
    assert rendered == []
    assert 'controlled failure' in output.toPlainText()
    assert button.isEnabled()
    controller.submit(lambda: 'recovered', output.setPlainText)
    qtbot.waitUntil(lambda: not controller.isRunning(), timeout=3000)
    assert output.toPlainText() == 'recovered'


class PreviewHost(QFrame):
    def __init__(self):
        super().__init__()
        self._inspection_threads_lock = threading.Lock()
        self._inspection_threads = set()
        self._inspection_shutting_down = threading.Event()
        self.received = []

    def _on_precheck_tools(self, result):
        self.received.append((threading.get_ident(), result))


def test_tool_preview_delivers_only_on_gui_and_ignores_duplicate(qtbot, monkeypatch):
    import tool_check
    host = PreviewHost()
    qtbot.addWidget(host)
    caller = threading.get_ident()
    worker_ids = []
    entered = threading.Event()
    release = threading.Event()

    def inspect():
        worker_ids.append(threading.get_ident())
        entered.set()
        if not release.wait(5):
            raise RuntimeError('test gate')
        return {'status': 'ok'}

    monkeypatch.setattr(tool_check, 'check_tools', inspect)
    start_tool_preview(host)
    try:
        qtbot.waitUntil(entered.is_set, timeout=2000)
        start_tool_preview(host)
        assert host._precheck_tools_pending
        assert host.received == []
    finally:
        release.set()
        qtbot.waitUntil(lambda: not host._precheck_tools_pending, timeout=3000)
    assert len(worker_ids) == 1 and worker_ids[0] != caller
    assert host.received == [(caller, {'status': 'ok'})]
    assert not host._inspection_threads


def test_tool_preview_shutdown_discards_late_result(qtbot, monkeypatch):
    import tool_check
    host = PreviewHost()
    qtbot.addWidget(host)
    entered = threading.Event()
    release = threading.Event()

    def inspect():
        entered.set()
        release.wait(5)
        return 'late'

    monkeypatch.setattr(tool_check, 'check_tools', inspect)
    start_tool_preview(host)
    try:
        qtbot.waitUntil(entered.is_set, timeout=2000)
        with host._inspection_threads_lock:
            host._inspection_shutting_down.set()
        qtbot.waitUntil(lambda: not host._precheck_tools_pending, timeout=2000)
    finally:
        release.set()
        qtbot.waitUntil(lambda: not host._inspection_threads, timeout=3000)
    start_tool_preview(host)
    qtbot.wait(60)
    assert host.received == []
    assert not host._precheck_tools_pending


def test_sdk_tools_snapshot_active_source_on_gui_thread(qtbot, tmp_path, monkeypatch):
    from packpilot_core.services import toolchain_center, sdk_requirements
    host = QFrame()
    qtbot.addWidget(host)
    main_ident = threading.get_ident()
    calls = []

    def context():
        calls.append(threading.get_ident())
        return ('demo', 'computer', str(tmp_path))

    host._expert_profile_context = context
    monkeypatch.setattr(toolchain_center, 'probe_all_toolchains', lambda **kwargs: [])
    monkeypatch.setattr(sdk_requirements, 'evaluate_requirements', lambda *args, **kwargs: [])
    monkeypatch.setattr(sdk_requirements, 'detect_requirements', lambda *args, **kwargs: {})
    monkeypatch.setattr(sdk_requirements, 'load_selections', lambda: {})
    panel = install_engineering_center(host, QVBoxLayout(host), root_dir=tmp_path,
                                       cache_dir=tmp_path / 'cache')
    for name in ('engineeringToolchainProbeBtn', 'engineeringSdkSelectionBtn'):
        btn = panel.findChild(QPushButton, name)
        btn.click()
        assert not btn.isEnabled()
        qtbot.waitUntil(btn.isEnabled, timeout=5000)
    assert calls == [main_ident, main_ident]
    assert 'SDK' in host.engineering_center_output.toPlainText()

