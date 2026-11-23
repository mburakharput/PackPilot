"""Real Windows Qt widget routing; network and mutations are stubbed explicitly."""
import os
from pathlib import Path

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
import pytest
from PySide6.QtWidgets import QApplication


@pytest.fixture
def window(tmp_path, monkeypatch):
    import main
    import release_center_panel
    from catalog import APPLICATIONS
    monkeypatch.setattr(main, 'CONFIG_PATH', tmp_path / 'settings.json')
    monkeypatch.setattr(main.MainWindow, '_load_config', lambda self: {
        'saved_project_profiles': list(APPLICATIONS.values()), 'window_layout': 'wide'})
    monkeypatch.setattr(main.MainWindow, '_save_config', lambda self: None)
    monkeypatch.setattr(release_center_panel.RepositoryListWorker, 'run',
                        lambda self: self.completed.emit([], ''))
    app = QApplication.instance() or QApplication([])
    from PySide6.QtGui import QFontDatabase, QFont
    QFontDatabase.addApplicationFont('C:/Windows/Fonts/segoeui.ttf')
    app.setFont(QFont('Segoe UI', 9))
    widget = main.MainWindow()
    widget.show()
    app.processEvents()
    yield widget
    widget.close()
    app.processEvents()


def test_six_main_menus_eight_expert_steps_and_release_filters(window):
    assert len(window.primary_nav_buttons) == 7
    from navigation_structure import NAVIGATION_GROUPS
    expert = next(children for group, _, children in NAVIGATION_GROUPS if group == 'manual')
    assert len(expert) == 8
    for route, _ in expert:
        window._navigation_activate_route(route)
        assert window._navigation_current[0] == 'manual'
    for route, expected in [('publish-versions', 0), ('publish-drafts', 1), ('publish-published', 2)]:
        window._navigation_activate_route(route)
        assert window.release_center_panel.tabs.currentIndex() == 3 + expected
        assert window.release_center_panel.versions_filter.currentIndex() == expected
    window.section_home_button.click()
    assert window._navigation_current[0] == 'home'


def test_update_without_policy_never_downloads_or_installs(window, monkeypatch, tmp_path):
    import secure_update
    monkeypatch.setattr(secure_update, 'check', lambda *_: pytest.fail('unexpected network'))
    from app_update_panel import AppUpdatePanel
    # Isolate from the main window's startup timer and its installed policy.
    panel = AppUpdatePanel(tmp_path, window)
    panel.startup_check_timer.stop()
    # This case must explicitly use a policy-free installation; production
    # sources can now legitimately ship their independently pinned policy.
    panel.root = tmp_path
    # Any attempt to create a worker before policy verification is a regression.
    monkeypatch.setattr(panel, '_start', lambda *_: pytest.fail('worker started without policy'))
    panel.check()
    assert panel.worker is None
    assert not panel.download_button.isEnabled()
    assert 'tanıtılmamış' in panel.status.text()


@pytest.mark.parametrize('width,height', [(800, 600), (1280, 850)])
def test_release_page_and_navigation_render(window, width, height, tmp_path):
    window.resize(width, height)
    window._navigation_activate_route('publish-drafts')
    QApplication.processEvents()
    assert window.stage_stack.currentWidget() is window.release_center_panel
    assert window.release_center_panel.tabs.currentIndex() == 4
    drafts_table = window.release_center_panel._version_views[1]['table']
    assert drafts_table.isVisible()
    assert not window.release_center_panel.versions_table.isVisible()
    target = tmp_path / f'gui-1.3.19-{width}.png'
    assert window.grab().save(str(target))


def test_stale_version_result_does_not_replace_selected_application(window):
    window.app_choice.setCurrentText('RunDows')
    panel = window.release_center_panel
    current = panel.versions_app.currentData()
    panel._versions_loaded(current + '-other', [{'version': '9.9.9'}], '')
    assert panel.versions_table.rowCount() == 0
