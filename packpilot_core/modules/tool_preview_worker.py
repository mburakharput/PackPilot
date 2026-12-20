"""Tool discovery for display runs outside the GUI event loop."""
import threading
import weakref
from PySide6.QtCore import QObject, Signal


class ToolPreviewSignals(QObject):
    completed = Signal(object)


def start_tool_preview(host):
    if getattr(host, '_precheck_tools_pending', False):
        return
    if not hasattr(host, '_precheck_tool_signals'):
        host._precheck_tool_signals = ToolPreviewSignals(host)
        host._precheck_tool_signals.completed.connect(host._on_precheck_tools)
    host._precheck_tools_pending = True
    signals_ref = weakref.ref(host._precheck_tool_signals)
    shutdown = host._inspection_shutting_down
    lock = host._inspection_threads_lock
    threads = host._inspection_threads

    def inspect():
        result = None
        try:
            from tool_check import check_tools
            result = check_tools()
        except (OSError, ValueError, RuntimeError):
            pass
        finally:
            with lock:
                if not shutdown.is_set():
                    signals = signals_ref()
                    if signals is not None:
                        try:
                            signals.completed.emit(result)
                        except RuntimeError:
                            pass
                threads.discard(threading.current_thread())

    worker = threading.Thread(target=inspect, daemon=True, name='packpilot-tool-preview')
    with lock:
        if shutdown.is_set():
            host._precheck_tools_pending = False
            return
        threads.add(worker)
        worker.start()
