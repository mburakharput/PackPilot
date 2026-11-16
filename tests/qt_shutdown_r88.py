"""Qt test fixture shutdown: keep event loop alive until deferred close completes.

Closing a window while its QThread child is still running is deliberately
rejected by MainWindow.closeEvent. A fixture must not discard its reference
immediately after that rejected close event.
"""
from time import monotonic


def close_window_safely(window, app, *, timeout_seconds=12.0, poll_ms=25):
    """Return only after the window accepts close; fail rather than masking leaks.

    This is a test-only helper, not a replacement for production cancellation.
    """
    from PySide6.QtTest import QTest
    from PySide6.QtCore import QCoreApplication, QEvent

    deadline = monotonic() + timeout_seconds
    window.close()
    while window.isVisible() and monotonic() < deadline:
        app.processEvents()
        QTest.qWait(poll_ms)
    if window.isVisible():
        pending = active_window_threads(window)
        raise AssertionError(
            f'Qt window did not close within {timeout_seconds:.1f}s; '
            f'active threads: {", ".join(pending) if pending else "none detected"}'
        )
    app.processEvents()
    # Drain deferred-delete signals before the next window/test begins.
    QCoreApplication.sendPostedEvents(None, QEvent.DeferredDelete)
    app.processEvents()


def active_window_threads(window):
    """Best-effort, read-only diagnostics matching MainWindow.closeEvent roots."""
    roots = [("window", window),
             ("release", getattr(window, "release_center_panel", None)),
             ("update", getattr(window, "app_update_panel", None)),
             ("recovery", getattr(window, "recovery_panel", None)),
             ("queue", getattr(window, "_queue_dialog", None)),
             ("windows-test", getattr(window, "_windows_test_dialog", None))]
    names = {
        "window": ("thread", "login_thread", "github_check_thread"),
        "release": ("_repository_worker", "_preview_worker", "_version_worker", "_artifact_worker"),
        "update": ("worker",), "recovery": ("_github_worker",),
        "queue": ("_thread",), "windows-test": ("worker",),
    }
    active = []
    for label, root in roots:
        if root is None:
            continue
        for name in names[label]:
            worker = getattr(root, name, None)
            if worker is None:
                continue
            is_running = getattr(worker, "isRunning", None)
            try:
                if callable(is_running) and is_running():
                    active.append(f"{label}.{name}")
            except RuntimeError:
                continue  # Qt object already deleted
    recovery = getattr(window, "recovery_panel", None)
    for idx, worker in enumerate(getattr(recovery, "_logo_workers", ()) if recovery else ()):
        try:
            if worker is not None and callable(getattr(worker, "isRunning", None)) and worker.isRunning():
                active.append(f"recovery._logo_workers[{idx}]")
        except RuntimeError:
            continue
    return active
