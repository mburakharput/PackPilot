"""Tool discovery stays outside the GUI; results are polled on the GUI thread."""
import threading
from queue import SimpleQueue, Empty
import weakref
from PySide6.QtCore import QObject, QTimer, Slot


class ToolPreviewController(QObject):
    """Own one GUI timer; the read-only worker holds no Qt references."""
    def __init__(self, host):
        super().__init__(host)
        self._host = weakref.ref(host)
        self._pending = None
        self._timer = QTimer(self)
        self._timer.setInterval(30)
        self._timer.timeout.connect(self._collect)

    def start(self):
        host = self._host()
        if host is None or self._pending is not None:
            return
        shutdown = host._inspection_shutting_down
        lock = host._inspection_threads_lock
        threads = host._inspection_threads
        results = SimpleQueue()

        def inspect():
            result = None
            try:
                from tool_check import check_tools
                result = check_tools()
            except (OSError, ValueError, RuntimeError):
                pass
            finally:
                results.put(result)
                with lock:
                    threads.discard(threading.current_thread())

        worker = threading.Thread(target=inspect, daemon=True, name='packpilot-tool-preview')
        with lock:
            if shutdown.is_set():
                return
            threads.add(worker)
            self._pending = (worker, results)
            host._precheck_tools_pending = True
            try:
                worker.start()
            except (RuntimeError, OSError):
                threads.discard(worker)
                self._pending = None
                host._precheck_tools_pending = False
                raise
        self._timer.start()

    @Slot()
    def _collect(self):
        host = self._host()
        if host is None or host._inspection_shutting_down.is_set():
            self._timer.stop()
            self._pending = None
            if host is not None:
                host._precheck_tools_pending = False
            return
        if self._pending is None:
            self._timer.stop()
            return
        worker, results = self._pending
        if worker.is_alive():
            return
        worker.join()
        self._timer.stop()
        self._pending = None
        host._precheck_tools_pending = False
        try:
            result = results.get_nowait()
        except Empty:
            result = None
        # GUI callback is never invoked from the Python discovery thread.
        host._on_precheck_tools(result)


def start_tool_preview(host):
    if getattr(host, '_precheck_tools_pending', False):
        return
    if host._inspection_shutting_down.is_set():
        return
    if not hasattr(host, '_precheck_tool_controller'):
        host._precheck_tool_controller = ToolPreviewController(host)
    host._precheck_tool_controller.start()
