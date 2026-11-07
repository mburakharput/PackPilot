"""Actual Qt menu transitions; requires PySide6 on the test computer."""
import os
os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
import pytest
pytest.importorskip('PySide6')
from PySide6.QtWidgets import QApplication
import main
import operation_queue_dialog


@pytest.fixture
def window(monkeypatch, tmp_path):
    monkeypatch.setattr(operation_queue_dialog, 'QUEUE_FILE', tmp_path / 'queue.json')
    app = QApplication.instance() or QApplication([])
    from PySide6.QtGui import QFontDatabase
    QFontDatabase.addApplicationFont('C:/Windows/Fonts/segoeui.ttf')
    monkeypatch.setattr(main.MainWindow, '_load_config', lambda self: {'usage_mode': 'automatic', 'window_layout': 'wide', 'saved_project_profiles': ['rundows']})
    monkeypatch.setattr(main.MainWindow, '_save_config', lambda self: None)
    w = main.MainWindow()
    w.show()
    app.processEvents()
    yield w
    w.close()
    app.processEvents()


@pytest.mark.parametrize('size', [(1280, 850), (1024, 768), (800, 600)])
def test_responsive_navigation_at_requested_sizes(window, size):
    app = QApplication.instance()
    window.resize(*size)
    app.processEvents()
    compact = size[0] < 1080
    assert window.compact_navigation_button.isVisible() == compact
    assert window.primary_navigation.isVisible() != compact
    assert [a.text() for a in window.compact_navigation_menu.actions()] == [
        b.text() for b in window.primary_nav_buttons.values()]
    assert all(a.text() and not a.text().endswith('…') for a in window.compact_navigation_menu.actions())


def test_manual_mode_keeps_full_labels_in_compact_popup(window):
    app = QApplication.instance()
    window.resize(800, 600)
    window._set_usage_mode('manual', persist=False)
    app.processEvents()
    assert window.sidebar.isVisible()
    assert window.compact_navigation_button.isVisible()
    assert window.compact_nav_actions['manual'].isChecked()
    window.compact_nav_actions['automatic'].trigger()
    app.processEvents()
    assert window.usage_mode == 'automatic'
    assert window.compact_nav_actions['automatic'].isChecked()


@pytest.mark.parametrize('compact', [False, True])
def test_package_navigation_opens_project_form(window, compact):
    window.resize(800 if compact else 1280, 850)
    QApplication.instance().processEvents()
    if compact:
        window.compact_nav_actions['package'].trigger()
    else:
        window.primary_nav_buttons['package'].click()
    assert window.stage_stack.currentWidget() is window._generic_package_page
    assert window.current_stage_title.text() == 'Projeden paket hazırla'
    assert window.primary_nav_buttons['package'].isChecked()
    assert window.compact_nav_actions['package'].isChecked()


@pytest.mark.parametrize('section', ['package', 'projects', 'windows', 'queue', 'history', 'settings'])
def test_workflow_panel_is_hidden_on_independent_pages(window, section):
    window.app_choice.setCurrentIndex(1)
    window._set_usage_mode('manual', persist=False)
    assert window.sidebar.isVisible()
    window.primary_nav_buttons[section].click()
    QApplication.instance().processEvents()
    assert not window.sidebar.isVisible()
    window.primary_nav_buttons['manual'].click()
    QApplication.instance().processEvents()
    assert window.sidebar.isVisible()
    window.primary_nav_buttons['automatic'].click()
    QApplication.instance().processEvents()
    assert not window.sidebar.isVisible()


def test_automatic_local_package_reuses_source_without_changing_page(window, tmp_path, monkeypatch):
    entry = tmp_path / 'main.py'
    entry.write_text('print("example")', encoding='utf-8')
    window.source_mode = 'computer'
    window._local_source_entries[None] = str(entry)
    window._local_source_folders[None] = str(tmp_path)
    previous = window.stage_stack.currentWidget()
    commands = []
    monkeypatch.setattr(window, '_launch', lambda command, *args, **kwargs: commands.append(command))
    window._automatic_build()
    assert len(commands) == 1
    assert commands[0][commands[0].index('--source') + 1] == str(entry)
    assert window.stage_stack.currentWidget() is previous


def test_popups_and_settings_follow_dark_theme(window):
    from PySide6.QtGui import QPalette
    window.theme.setCurrentIndex(0)
    window._apply_theme()
    for combo in (window.category_choice, window.app_choice):
        assert combo.view().parentWidget().palette().color(QPalette.Window) == combo.view().palette().color(QPalette.Base)
    assert not window.settings_tabs.tabBar().drawBase()
    assert window.tools_check_button.text() == 'Gerekli araçları kontrol et'


@pytest.mark.parametrize('width', [600, 900, 1200])
def test_windows_test_actions_fit_compact_and_wide_windows(window, width):
    from windows_test_center_dialog import WindowsTestCenterDialog

    dialog = WindowsTestCenterDialog()
    dialog.resize(width, 700)
    dialog.show()
    QApplication.instance().processEvents()
    try:
        buttons = dialog.action_buttons
        for index, button in enumerate(buttons):
            assert button.geometry().top() > dialog.table.geometry().bottom()
            assert button.geometry().right() < dialog.width()
            assert button.fontMetrics().horizontalAdvance(button.text()) < button.width()
            for other in buttons[index + 1:]:
                assert not button.geometry().intersects(other.geometry())
    finally:
        from PySide6.QtCore import QCoreApplication, QEvent
        dialog.close()
        dialog.deleteLater()
        QCoreApplication.sendPostedEvents(None, QEvent.DeferredDelete)


@pytest.mark.parametrize('width', [800, 1280])
def test_manual_workflow_is_a_horizontal_strip_above_content(window, width):
    window.resize(width, 850)
    window.app_choice.setCurrentIndex(1)
    window._set_usage_mode('manual', persist=False)
    QApplication.instance().processEvents()
    QApplication.instance().processEvents()
    QApplication.instance().processEvents()
    assert window.sidebar.parentWidget() is window.work_surface
    assert window.sidebar.isVisible()
    assert window.sidebar.geometry().bottom() < window.current_stage_title.geometry().top()
    assert window.sidebar.width() > window.work_surface.width() * 0.9
    assert window.sidebar.height() < 260
    viewport = window.nav_scroll.viewport()
    from PySide6.QtCore import QPoint
    for button, _ in window.stage_panels[:7]:
        if button.isHidden():
            continue
        position = button.mapTo(viewport, QPoint(0, 0))
        assert position.x() >= 0 and position.y() >= 0
        assert position.x() + button.width() <= viewport.width()
        assert position.y() + button.height() <= viewport.height()
        assert button.width() >= button.fontMetrics().horizontalAdvance(button.text())
    window._set_usage_mode('automatic', persist=False)
    assert not window.sidebar.isVisible()


@pytest.mark.parametrize('width', [800, 1024, 1280, 1366])
def test_compact_workflow_fits_two_rows_with_readable_buttons(window, width):
    from PySide6.QtCore import QPoint

    window.resize(width, 850)
    window.app_choice.setCurrentIndex(1)
    window._set_usage_mode('manual', persist=False)
    for _ in range(5):
        QApplication.instance().processEvents()
    assert window.sidebar_layout.count() <= 2
    assert not window.workflow_header.isVisible()
    viewport = window.nav_scroll.viewport()
    controls = [window.github_source_button, window.local_source_button,
                window.local_mode_button, window.actions_mode_button]
    controls += [button for button, _ in window.stage_panels[:7] if not button.isHidden()]
    for button in controls:
        assert button.isVisible()
        assert button.fontMetrics().horizontalAdvance(button.text()) < button.width()
        point = button.mapTo(viewport, QPoint(0, 0))
        assert point.y() >= 0 and point.y() + button.height() <= viewport.height()
