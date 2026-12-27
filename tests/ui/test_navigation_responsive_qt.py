"""Actual Qt menu transitions; requires PySide6 on the test computer."""
import os
os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
import pytest
pytest.importorskip('PySide6')
from PySide6.QtWidgets import QApplication
import main
import operation_queue_dialog
from tests.helpers.qt_shutdown import close_window_safely


@pytest.fixture
def window(monkeypatch, tmp_path):
    from release_center_panel import ReleaseCenterPanel

    desktop = tmp_path.parent / (tmp_path.name + '-desktop')
    desktop.mkdir()
    monkeypatch.setattr('output_paths.desktop_path', lambda: desktop)
    monkeypatch.setattr(operation_queue_dialog, 'QUEUE_FILE', tmp_path / 'queue.json')
    monkeypatch.setattr(main.MainWindow, '_github_check', lambda self: None)
    monkeypatch.setattr(ReleaseCenterPanel, '_refresh_github_repositories', lambda self: None)
    app = QApplication.instance() or QApplication([])
    from PySide6.QtGui import QFontDatabase
    QFontDatabase.addApplicationFont('C:/Windows/Fonts/segoeui.ttf')
    monkeypatch.setattr(main.MainWindow, '_load_config', lambda self: {'usage_mode': 'automatic', 'window_layout': 'wide', 'saved_project_profiles': ['rundows']})
    monkeypatch.setattr(main.MainWindow, '_save_config', lambda self: None)
    w = main.MainWindow()
    # Navigation tests do not exercise the updater. Stop its startup timer so
    # no asynchronous update check starts midway through fixture teardown.
    # Production startup behaviour remains unchanged.
    w.app_update_panel.startup_check_timer.stop()
    w.show()
    app.processEvents()
    yield w
    close_window_safely(w, app)


def test_close_during_work_can_be_declined_without_disabling_inspections(window):
    from types import SimpleNamespace
    from PySide6.QtCore import QTimer
    from PySide6.QtWidgets import QMessageBox

    window.thread = SimpleNamespace(isRunning=lambda: True)

    def dismiss_confirmation():
        dialog = window.findChild(QMessageBox)
        if dialog is not None:
            dialog.defaultButton().click()

    # Also release the older blocking implementation so a regression fails promptly.
    QTimer.singleShot(0, dismiss_confirmation)
    try:
        assert not window.close()
        dialog = window._close_confirmation
        assert dialog.isVisible()
        assert not window.close()
        assert window._close_confirmation is dialog
        QApplication.processEvents()
        assert window._close_confirmation is None
        assert window.isVisible()
        assert not window._inspection_shutting_down.is_set()
    finally:
        window.thread = None


def test_confirmed_close_waits_for_work_to_stop(window, monkeypatch, qtbot):
    from types import SimpleNamespace
    from PySide6.QtWidgets import QMessageBox

    cancellation = []
    window.thread = SimpleNamespace(isRunning=lambda: True)
    monkeypatch.setattr(window, '_cancel_safe_operation', lambda: cancellation.append(True) or True)
    try:
        assert not window.close()
        dialog = window._close_confirmation
        stop = next(button for button in dialog.buttons()
                    if dialog.buttonRole(button) == QMessageBox.AcceptRole)
        stop.click()
        assert cancellation == [True]
        assert window.isVisible()
        assert not window.close()
        assert window._close_confirmation is None
    finally:
        window.thread = None
    window._clear_thread()
    qtbot.waitUntil(lambda: not window.isVisible(), timeout=8000)
    assert window._inspection_shutting_down.is_set()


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
    assert not window.sidebar.isVisible()
    assert window.compact_navigation_button.isVisible()
    assert window.compact_nav_actions['manual'].isChecked()
    window.compact_nav_actions['automatic'].trigger()
    app.processEvents()
    assert window.usage_mode == 'automatic'
    assert window.compact_nav_actions['automatic'].isChecked()


@pytest.mark.parametrize('compact', [False, True])
def test_expert_package_tab_opens_modern_package_stage(window, compact):
    window.resize(800 if compact else 1280, 850)
    QApplication.instance().processEvents()
    window._open_nested_navigation('expert-package')
    assert window.stage_stack.currentIndex() == 4
    section = window._expert_stage_sections[4]
    assert section['advanced_widget'].isHidden()
    section['toggle'].click()
    assert not section['advanced_widget'].isHidden()
    assert window.primary_nav_buttons['manual'].isChecked()
    assert window._active_nested_route == 'expert-package'


@pytest.mark.parametrize('route', ['expert-package', 'publish-projects', 'expert-test',
                                   'history-queue', 'history-records', 'settings-tools'])
def test_workflow_panel_hidden_for_non_workflow_pages(window, route):
    window.app_choice.setCurrentIndex(1)
    window._set_usage_mode('manual', persist=False)
    window._open_nested_navigation(route)
    QApplication.instance().processEvents()
    assert not window.sidebar.isVisible()
    window.primary_nav_buttons['manual'].click()
    QApplication.instance().processEvents()
    assert not window.sidebar.isVisible()
    window.primary_nav_buttons['automatic'].click()
    QApplication.instance().processEvents()
    assert not window.sidebar.isVisible()


def test_automatic_local_package_reuses_source_without_changing_page(window, tmp_path, monkeypatch, qtbot):
    import json
    entry = tmp_path / 'main.py'
    entry.write_text('print("example")', encoding='utf-8')
    (tmp_path / 'pilotage-package.json').write_text(json.dumps({
        'name': 'Sample', 'owner': 'sample-owner', 'version': '1.3.3',
        'url': 'https://example.com/sample', 'app_id': 'Pilotage.Navigation.Sample',
    }), encoding='utf-8')
    assert window._accept_automatic_local_source(str(entry))
    previous = window.stage_stack.currentWidget()
    commands = []
    monkeypatch.setattr(window, '_launch', lambda command, *args, **kwargs: commands.append(command))
    window._automatic_build()
    qtbot.waitUntil(lambda: bool(commands), timeout=8000)
    assert len(commands) == 1
    assert commands[0][commands[0].index('--source') + 1] == str(entry)
    assert '--test-only' in commands[0]
    assert window.stage_stack.currentWidget() is previous


def test_automatic_local_package_requests_missing_metadata_before_launch(window, tmp_path, monkeypatch, qtbot):
    entry = tmp_path / 'main.py'
    entry.write_text('print("example")', encoding='utf-8')
    (tmp_path / 'pilotage-package.json').write_text('{"name": "Sample"}', encoding='utf-8')
    assert window._accept_automatic_local_source(str(entry))
    commands = []
    monkeypatch.setattr(window, '_launch', lambda command, *args, **kwargs: commands.append(command))
    window._automatic_build()
    qtbot.waitUntil(lambda: 'hedef sürümü girip' in window.statusBar().currentMessage(), timeout=8000)
    assert commands == []
    assert window.stage_stack.currentWidget() is window.home_page
    assert window._automatic_stages is not None  # Retry remains possible.
    assert 'Hedef sürüm gerekli' in window.automatic_version_input.placeholderText()
    assert window.expert_profile_inputs['version'].isReadOnly()


def test_popups_and_settings_follow_dark_theme(window):
    window.theme.setCurrentIndex(0)
    window._apply_theme()
    import re
    from PySide6.QtGui import QColor
    popup = re.search(r'QComboBox QAbstractItemView, QListView\s*\{([^}]+)\}', window.styleSheet())
    assert popup is not None
    background = re.search(r'background-color:\s*(#[0-9a-fA-F]+)', popup[1])
    foreground = re.search(r'(?:^|;)\s*color:\s*(#[0-9a-fA-F]+)', popup[1])
    assert background and foreground
    assert QColor(background[1]).lightness() < QColor(foreground[1]).lightness()
    assert not window.settings_tabs.tabBar().drawBase()
    assert window.tools_check_button.text() == 'Gerekli araçları kontrol et'


def test_idle_window_has_no_pending_progress_or_stage_counter(window):
    assert not window.progress_phase_title.isVisible()
    assert not window.progress_status.isVisible()
    assert not window.operation_progress.isVisible()
    assert not window.progress_stage_count.isVisible()
    assert window.statusBar().currentMessage() == 'Hazır'


def test_overall_progress_remains_one_total_across_stage_messages(window):
    from overall_progress import OverallProgress
    window._reset_automatic_progress()
    window._overall_progress = OverallProgress([10, 10, 10, 60, 10], clock=lambda: 0.)
    window._record_automatic_progress('[4] Paket oluşturuluyor')
    assert window.operation_progress.value() == 30
    window._record_automatic_progress('PACKAGING_PROGRESS={"phase":"technology-build","completed":null,"total":null}')
    assert window.operation_progress.value() == 30
    assert 'Derleme' in window.progress_phase_title.text()
    assert window.progress_status.text() == '%30'
    window._record_automatic_progress('[5] Paket doğrulanıyor')
    assert window.operation_progress.value() == 95
    assert window.operation_progress.maximum() == 100


def test_package_form_fills_project_identity_and_preserves_manual_edits(window, tmp_path):
    import json
    from PySide6.QtWidgets import QLineEdit
    from PySide6.QtTest import QTest
    from main import ProjectSourceField
    (tmp_path / 'main.py').write_text('print(42)')
    (tmp_path / 'VERSION.txt').write_text('1.3.3')
    config = tmp_path / 'pilotage-package.json'
    config.write_text(json.dumps({'owner': 'project-owner', 'url': 'https://example.com/app', 'app_id': 'Stable.App'}))
    window._project_package_source_pending = str(tmp_path)
    window._open_generic_package()
    page = window._generic_package_page
    url = page.findChild(QLineEdit, 'packageProjectUrl')
    assert url.text() == 'https://example.com/app'
    assert page.findChild(QLineEdit, 'packageAppId').text() == 'Stable.App'
    url.setText('https://example.com/manual')
    config.write_text(json.dumps({'owner': 'other-owner', 'url': 'https://example.com/new', 'app_id': 'Stable.New'}))
    page.findChild(ProjectSourceField).setText(str(tmp_path / 'main.py'))
    QTest.qWait(350)
    assert url.text() == 'https://example.com/manual'
    assert page.findChild(QLineEdit, 'packageAppId').text() == 'Stable.New'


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
    window._open_nested_navigation('expert-build')
    assert not window.sidebar.isVisible()
    assert window.stage_stack.currentWidget() is window.stage_panels[3][1]
    from PySide6.QtWidgets import QPushButton
    back = window.stage_stack.currentWidget().findChild(QPushButton, 'expertSourceReturn')
    assert back is not None and back.isVisible()


@pytest.mark.parametrize('width', [800, 1024, 1280, 1366])
def test_expert_build_uses_one_scroll_surface(window, width):
    window.resize(width, 850)
    window._open_nested_navigation('expert-build')
    QApplication.instance().processEvents()
    assert not window.sidebar.isVisible()
    current = window.stage_stack.currentWidget()
    assert current is window.stage_panels[3][1]
    assert current._scroll.widget() is current.widget()
    assert current._scroll.parentWidget() is current


def test_embedded_tools_preserve_control_geometry_when_journal_takes_space(window):
    from PySide6.QtWidgets import QPushButton
    from PySide6.QtCore import QPoint
    window.resize(1024, 740)
    window._workflow_stage_plan = ('Source', 'Inspect', 'Tests', 'Build', 'Verify')
    window.operation_log_lines = ['[1] Source', '[2] Inspect', '[3] Tests', '[4] Build']
    window._refresh_stage_journal()
    window._open_nested_navigation('publish-projects')
    for _ in range(3):
        QApplication.instance().processEvents()
    projects = window.recovery_panel.projects
    for button in window.recovery_panel.project_action_buttons:
        # Approved r4 card places two-by-two actions beside the selected
        # project's facts on wide screens, not below the entire list.
        details = window.recovery_panel.selected_project_panel
        position = button.mapTo(details, QPoint(0, 0))
        assert details.rect().contains(position)
        assert button.height() >= 38
    window._open_nested_navigation('expert-test')
    for _ in range(3):
        QApplication.instance().processEvents()
    tool = window._windows_test_dialog
    for button in tool.action_buttons:
        position = button.mapTo(tool.table.parentWidget(), QPoint(0, 0))
        assert position.y() > tool.table.geometry().bottom()


def test_remove_project_button_only_removes_registry_entry(window, tmp_path):
    from project_registry import save_project, load
    panel = window.recovery_panel
    panel.registry = tmp_path / 'projects.json'
    sentinel = tmp_path / 'original-source.py'
    sentinel.write_text('original project stays')
    save_project(panel.registry, {'id': 'temporary-sample', 'name': 'Temporary Sample',
                                 'repository': 'owner/temporary-sample', 'kind': 'windows'})
    panel.refresh()
    assert not panel.remove_project_button.isEnabled()
    panel.projects.setCurrentRow(panel._displayed_project_ids.index('temporary-sample'))
    assert panel.remove_project_button.isEnabled()
    panel.remove_project_button.click()
    assert load(panel.registry) == []
    assert sentinel.read_text() == 'original project stays'


def test_new_home_is_startup_page_with_read_only_overview(window):
    assert window.stage_stack.currentWidget() is window.dashboard_page
    assert window.primary_nav_buttons['home'].isChecked()
    assert not window.dashboard_page.activity.isVisible()
    assert window.dashboard_page.source.placeholderText()
    assert not window.category_choice.itemIcon(0).isNull()
    assert not window.category_choice.itemIcon(1).isNull()
    assert all(not button.icon().isNull() for button in window.primary_nav_buttons.values())
    assert all(not icon.pixmap().isNull() for icon in window.precheck_icons.values())


def test_navigation_while_busy_preserves_job_and_locks_new_forms(window):
    from types import SimpleNamespace
    from PySide6.QtWidgets import QDialogButtonBox
    original_form = getattr(window, '_generic_package_page', None)
    marker = SimpleNamespace(isRunning=lambda: False)
    original_mode = window.usage_mode
    window.thread = marker
    window._set_operation_controls(False)
    try:
        for key in ('release-center', 'history', 'settings', 'automatic', 'manual', 'home'):
            button = window.primary_nav_buttons[key]
            assert button.isEnabled(), key
            button.click()
            QApplication.instance().processEvents()
            assert window.thread is marker
            assert window.usage_mode == original_mode
            assert not window.go.isEnabled()
        assert getattr(window, '_generic_package_page', None) is original_form
        assert window.stage_stack.currentWidget() is window.dashboard_page
        assert window.dashboard_page.activity.isVisible()
        assert not window.dashboard_page.start.isEnabled()
        window._navigation_activate_route('auto-projects')
        QApplication.instance().processEvents()
        assert window.section_tabs_row.count() == 0
        assert window.thread is marker
        assert not window.go.isEnabled()
    finally:
        window.thread = None
        window._set_operation_controls(True)
    assert window.dashboard_page.start.isEnabled()


def test_all_sections_share_back_and_home_buttons(window):
    assert window.section_back_button.objectName() == 'secondaryButton'
    assert window.section_home_button.objectName() == 'secondaryButton'
    assert window.section_home_button.parentWidget() is window.section_back_button.parentWidget()
    for key in ('release-center', 'history', 'settings', 'manual'):
        window.primary_nav_buttons[key].click()
        window.section_home_button.click()
        assert window.stage_stack.currentWidget() is window.dashboard_page
        assert window.primary_nav_buttons['home'].isChecked()


def test_dashboard_source_opens_common_package_form_without_starting(window, tmp_path, monkeypatch):
    calls = []
    monkeypatch.setattr(window, '_launch', lambda *args, **kwargs: calls.append(args))
    (tmp_path / 'main.py').write_text('print(42)')
    window.dashboard_page.source.setText(str(tmp_path))
    window.dashboard_page.start.click()
    assert window.stage_stack.currentWidget() is window._generic_package_page
    assert calls == []


def test_dashboard_preserves_local_projects_and_self_source(window, tmp_path):
    from catalog import SELF_APP
    local = tmp_path / 'project'
    local.mkdir()
    panel = window.recovery_panel
    panel.items = [{'id':SELF_APP, 'name':'Package Pilotage', 'repository':'owner/repo'},
                   {'id':'sample-local', 'name':'Local Sample', 'source_type':'local', 'source_path':str(local)}]
    window.config['recent_package_sources'] = []
    window.dashboard_page.refresh()
    buttons = window.dashboard_page.recent_buttons
    assert buttons[0].toolTip() == str(panel.root / 'main.py')
    assert buttons[1].toolTip() == str(local)


def test_windows_test_center_starts_with_package_pair_and_keeps_all_evidence_fields(window):
    window._open_windows_test_center()
    tool = window._windows_test_dialog
    assert set(tool.paths) == {'artifact','receipt','evidence','signature','test_key','plan'}
    assert not tool.extra_files.isVisible()
    assert tool.paths['artifact'][1].isVisible()
    assert tool.paths['receipt'][1].isVisible()
    assert not tool.paths['evidence'][1].isVisible()
    tool.extra_files_toggle.click()
    assert tool.extra_files.isVisible()
    assert tool.paths['plan'][1].isVisible()
