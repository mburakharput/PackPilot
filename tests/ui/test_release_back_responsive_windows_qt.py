"""Real Windows/Qt navigation and horizontal-overflow acceptance for r88."""
import os
os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
import pytest
pytest.importorskip('PySide6')
from PySide6.QtWidgets import QApplication
from release_center_panel import ReleaseCenterPanel
from tests.helpers.qt_shutdown import close_window_safely
import main


@pytest.fixture
def window(monkeypatch):
    app = QApplication.instance() or QApplication([])
    monkeypatch.setattr(main.MainWindow, '_load_config', lambda _: {
        'usage_mode': 'automatic', 'window_layout': 'wide',
        'saved_project_profiles': ['rundows'],
    })
    monkeypatch.setattr(main.MainWindow, '_save_config', lambda _: None)
    monkeypatch.setattr(ReleaseCenterPanel, '_refresh_github_repositories', lambda _: None)
    window = main.MainWindow()
    if hasattr(window, 'app_update_panel'):
        window.app_update_panel.startup_check_timer.stop()
    window.show()
    app.processEvents()
    yield window
    close_window_safely(window, app)


def test_nested_back_returns_to_actual_parent(window):
    app = QApplication.instance()
    window._open_release_center()
    panel = window.release_center_panel
    panel._open_release_task(panel.publications_index)
    panel._open_release_task(1)
    app.processEvents()
    assert panel.tabs.currentIndex() == 1
    panel._return_to_parent(1)
    app.processEvents()
    assert panel.tabs.currentIndex() == panel.publications_index
    panel._return_to_parent(panel.publications_index)
    assert panel.tabs.currentIndex() == panel.home_tab_index


def test_management_and_projects_have_back_navigation(window):
    app = QApplication.instance()
    window._open_release_center()
    panel = window.release_center_panel
    panel._open_release_task(panel.management_index)
    panel._open_release_task(2)
    panel._return_to_parent(2)
    assert panel.tabs.currentIndex() == panel.management_index
    window._open_recovery()
    app.processEvents()
    window.recovery_panel.projects_back_button.click()
    app.processEvents()
    assert window.stage_stack.currentIndex() == window.release_center_index
    assert panel.tabs.currentIndex() == panel.home_tab_index


@pytest.mark.parametrize('size', [(1280, 850), (1024, 768), (800, 600)])
def test_release_sections_have_no_pagewide_horizontal_scroll(window, size):
    app = QApplication.instance()
    window.resize(*size)
    window._open_release_center()
    app.processEvents()
    panel = window.release_center_panel
    for page in (0, panel.source_publish_index, 1, panel.publications_index,
                 panel.management_index):
        panel._open_release_task(page)
        app.processEvents()
        scroll = panel.tabs.widget(page)
        assert scroll.horizontalScrollBar().maximum() == 0, (page, size)
        assert scroll.widget().width() <= scroll.viewport().width() + 4, (page, size)
