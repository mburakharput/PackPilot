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
    last_retry = monotonic()
    while window.isVisible() and monotonic() < deadline:
        app.processEvents()
        QTest.qWait(poll_ms)
        # If a deferred retry was lost after workers finished, ask the real
        # closeEvent again; never bypass its operation/approval checks.
        if monotonic() - last_retry >= 0.5:
            last_retry = monotonic()
            retry = getattr(window, '_close_retry_timer', None)
            confirmation = getattr(window, '_close_confirmation', None)
            if (not active_window_threads(window) and
                    not (retry is not None and retry.isActive()) and
                    not (confirmation is not None and confirmation.isVisible())):
                window.close()
    if window.isVisible():
        pending = active_window_threads(window)
        last = getattr(window, '_last_close_blockers', ())
        retry = getattr(window, '_close_retry_timer', None)
        retry_active = bool(retry and retry.isActive())
        confirmation = getattr(window, '_close_confirmation', None)
        confirmation_visible = bool(confirmation and confirmation.isVisible())
        raise AssertionError(
            f'Qt window did not close within {timeout_seconds:.1f}s; '
            f'active blockers: {", ".join(pending) if pending else "none detected"}; '
            f'last close blockers: {", ".join(last) if last else "none"}; '
            f'retry timer active: {retry_active}; '
            f'confirmation visible: {confirmation_visible}'
        )
    app.processEvents()
    # Drain deferred-delete signals before the next window/test begins.
    QCoreApplication.sendPostedEvents(None, QEvent.DeferredDelete)
    app.processEvents()


def active_window_threads(window):
    """Use the same read-only blocker inventory as the product close path."""
    from qt_close_state import active_close_blockers
    return active_close_blockers(window)
