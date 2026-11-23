"""The one journal keeps its footprint while actual primary routes change."""
import os
os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
import pytest
from PySide6.QtWidgets import QApplication
import main


@pytest.mark.parametrize('size', [(1280, 850), (1024, 768), (800, 600)])
def test_primary_pages_and_detail_toggle_keep_journal_geometry(monkeypatch, size):
    app = QApplication.instance() or QApplication([])
    monkeypatch.setattr(main.MainWindow, '_load_config', lambda _: {
        'usage_mode': 'automatic', 'window_layout': 'wide', 'saved_project_profiles': ['rundows']})
    monkeypatch.setattr(main.MainWindow, '_save_config', lambda _: None)
    window = main.MainWindow()
    try:
        window.resize(*size)
        window.show()
        window._toggle_journal_panel()
        app.processEvents()
        journal = window.log.parentWidget()
        original = journal.geometry()
        for key in window.primary_nav_buttons:
            window._navigation_activate_primary(key)
            app.processEvents()
            assert journal.height() == original.height() == 176, key
            assert journal.width() == original.width(), key
            assert journal.geometry().bottom() <= window.centralWidget().height(), key
            for visible in (True, False):
                window._set_detail_log_visible(visible)
                app.processEvents()
                assert journal.height() >= original.height() if visible else journal.height() == original.height(), (key, visible)
    finally:
        window.close()
        app.processEvents()
