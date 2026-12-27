"""Release Center shares the Expert chooser layout and routes locally."""
import pytest
from PySide6.QtWidgets import QApplication, QLabel, QSizePolicy


@pytest.mark.parametrize('width,columns', [(1050, 2), (680, 1)])
def test_release_overview_layout(monkeypatch, width, columns):
    import main
    from release_center_panel import ReleaseCenterPanel

    app = QApplication.instance() or QApplication([])
    monkeypatch.setattr(main.MainWindow, '_load_config', lambda _: {'usage_mode': 'manual'})
    monkeypatch.setattr(main.MainWindow, '_save_config', lambda _: None)
    monkeypatch.setattr(ReleaseCenterPanel, '_refresh_github_repositories', lambda _: None)
    window = main.MainWindow()
    try:
        window.resize(width, 680)
        window.show()
        window._open_release_center()
        app.processEvents()
        panel = window.release_center_panel
        assert window.section_navigation.isVisible()
        assert window.section_heading.text() == 'Yayın Merkezi'
        assert len(panel.home_buttons) == 5
        featured = panel.home_buttons[0]
        assert panel.home_grid.getItemPosition(panel.home_grid.indexOf(featured)) == (0, 0, 1, 1)
        cue = featured.findChild(QLabel, 'expertChooserArrow')
        assert cue.sizePolicy().verticalPolicy() == QSizePolicy.Fixed
        assert cue.height() < featured.height() // 2
        window._refresh_section_navigation('release-center', 'publish-home')
        assert window.section_tabs_scroll.isHidden()
        body = panel.tabs.widget(panel.home_tab_index).widget()
        assert panel.home_application.parentWidget() is body
        assert panel.home_application.isVisible()
        assert 200 <= panel.home_application.width() <= body.contentsRect().width()
        assert body.mapToGlobal(body.rect().topLeft()).y() < panel.home_application.mapToGlobal(
            panel.home_application.rect().topLeft()).y()
        assert panel.home_application.mapToGlobal(panel.home_application.rect().bottomLeft()).y() < (
            featured.mapToGlobal(featured.rect().topLeft()).y())
        panel.home_buttons[2].click()
        app.processEvents()
        assert panel.tabs.currentIndex() == 6
        assert not window.section_navigation.isVisible()
        assert not panel.home_application.isVisible()
        assert window.usage_mode == 'manual'
        panel.show_home()
        assert window.section_navigation.isVisible()
        assert panel.home_application.isVisible()
        window.stage_stack.setCurrentIndex(window.dashboard_page_index)
        window._mark_primary_navigation('home')
        assert not panel.home_application.isVisible()
    finally:
        window.close()
        app.processEvents()


@pytest.mark.parametrize('size', [(800, 600), (1024, 768), (1280, 850), (1920, 1080)])
@pytest.mark.parametrize('theme', ['dark', 'light'])
def test_release_home_cards_open_five_distinct_pages(monkeypatch, size, theme):
    import main
    from release_center_panel import ReleaseCenterPanel
    from tests.helpers.qt_shutdown import close_window_safely

    app = QApplication.instance() or QApplication([])
    monkeypatch.setattr(main.MainWindow, '_load_config', lambda _: {'usage_mode': 'manual', 'theme': theme})
    monkeypatch.setattr(main.MainWindow, '_save_config', lambda _: None)
    monkeypatch.setattr(ReleaseCenterPanel, '_refresh_github_repositories', lambda *args: None)
    monkeypatch.setattr(ReleaseCenterPanel, '_load_versions', lambda *args: None)
    window = main.MainWindow()
    try:
        window.resize(*size)
        window.show()
        panel = window.release_center_panel
        for index, target in enumerate((None, 0, 6, panel.source_pr_management_index, 3)):
            window._open_release_center()
            app.processEvents()
            panel.home_buttons[index].click()
            app.processEvents()
            if target is None:
                assert window.stage_stack.currentWidget() is window.recovery_panel
            else:
                assert window.stage_stack.currentWidget() is panel
                assert panel.tabs.currentIndex() == target
                assert panel.tabs.widget(target).horizontalScrollBar().maximum() == 0
    finally:
        close_window_safely(window, app)


def test_setup_inspection_uses_common_journal_and_verified_release_steps(monkeypatch, qtbot, tmp_path):
    import hashlib
    import main
    from release_center_panel import ReleaseCenterPanel
    from tests.helpers.qt_shutdown import close_window_safely

    monkeypatch.setattr(main.MainWindow, '_load_config', lambda _: {'usage_mode': 'manual'})
    monkeypatch.setattr(main.MainWindow, '_save_config', lambda _: None)
    monkeypatch.setattr(ReleaseCenterPanel, '_refresh_github_repositories', lambda *args: None)
    window = main.MainWindow()
    payload = b'local read-only test'
    artifact = tmp_path / 'test-setup.exe'
    artifact.write_bytes(payload)
    try:
        window._open_release_center()
        panel = window.release_center_panel
        panel.home_buttons[1].click()
        assert len(panel.artifact_flow_dots) == 4
        panel.artifact_path.setText(str(artifact))
        panel._inspect_artifact()
        qtbot.waitUntil(lambda: window._release_read_worker is None)
        assert window._current_journal_stages[0]['status'] == 'Tamamlandı'
        assert panel._artifact_result['sha256'] == hashlib.sha256(payload).hexdigest()
        context = {'artifact': str(artifact), 'artifact_sha256': panel._artifact_result['sha256']}
        panel.update_artifact_release_step(context, 'universal-draft', stage=5)
        assert panel.artifact_flow_dots[2].property('activeStep')
        panel.update_artifact_release_step(context, 'universal-draft', result=0, verified=True)
        assert panel.artifact_flow_dots[3].property('activeStep')
        panel.update_artifact_release_step(context, 'universal-publish', result=0, verified=False)
        assert panel.artifact_flow_dots[3].property('activeStep')
        panel.update_artifact_release_step(context, 'universal-publish', result=0, verified=True)
        assert panel.artifact_flow_dots[3].property('activeStep')
    finally:
        close_window_safely(window, QApplication.instance())


def test_release_pages_can_choose_app_and_updater_shows_result(monkeypatch, qtbot, tmp_path):
    import main
    import github_pr_management
    import release_center_versions
    from release_center_panel import ReleaseCenterPanel
    from tests.helpers.qt_shutdown import close_window_safely
    from visual_identity import apply as apply_action_icons

    from project_registry import save_project
    registry = tmp_path / 'projects.json'
    for app_id, name in (('rundows', 'RunDows'), ('mediasist', 'MediAsist')):
        save_project(registry, {'id': app_id, 'name': name, 'kind': 'windows',
                                'repository': 'owner/' + app_id})
    monkeypatch.setattr(main, 'registry_path', lambda: registry)
    monkeypatch.setattr('project_registry.registry_path', lambda: registry)
    monkeypatch.setattr('github_sync.registry_path', lambda: registry)
    monkeypatch.setattr(main.MainWindow, '_load_config', lambda _: {'usage_mode': 'automatic'})
    monkeypatch.setattr(main.MainWindow, '_save_config', lambda _: None)
    monkeypatch.setattr(ReleaseCenterPanel, '_refresh_github_repositories', lambda *a: None)
    version_apps, pr_apps = [], []

    def versions(app):
        version_apps.append(app)
        return [{'version': '1.2.3', 'draft': False, 'prerelease': False,
                 'assets': 0, 'repository': 'owner/releases'}]

    def prs(app):
        pr_apps.append(app)
        return [{'number': 7, 'state': 'OPEN', 'title': 'Kaynak güncellemesi'}]

    monkeypatch.setattr(release_center_versions, 'list_versions', versions)
    monkeypatch.setattr(github_pr_management, 'list_source_prs', prs)
    window = main.MainWindow()
    try:
        window.show()
        panel = window.release_center_panel
        window._open_release_center()
        panel.home_buttons[0].click()
        assert window.stage_stack.currentWidget() is window.recovery_panel
        window.recovery_panel.refresh()
        assert window.stage_stack.currentWidget() is window.recovery_panel
        window._open_release_center()
        panel.home_buttons[4].click()
        assert panel.versions_app.isVisible()
        assert panel.versions_app.findData('rundows') >= 0
        panel.versions_app.setCurrentIndex(panel.versions_app.findData('rundows'))
        qtbot.waitUntil(lambda: panel._version_worker is None)
        assert version_apps[-1] == 'rundows'
        assert panel.versions_table.rowCount() == 1
        window._open_release_center()
        panel.home_buttons[3].click()
        assert panel.source_pr_app.isVisible()
        assert panel.source_pr_app.findData('mediasist') >= 0
        panel.source_pr_app.setCurrentIndex(panel.source_pr_app.findData('mediasist'))
        panel.source_pr_buttons[0].click()
        qtbot.waitUntil(lambda: panel._source_pr_list_worker is None)
        assert pr_apps == ['mediasist']
        panel.source_pr_combo.setCurrentIndex(1)
        assert panel._selected_source_pr()['number'] == 7
        panel.source_pr_app.setCurrentIndex(panel.source_pr_app.findData('rundows'))
        assert panel._selected_source_pr() is None
        assert not panel.source_pr_buttons[1].isEnabled()

        window._sidebar_update_status_changed('Güvenilir yayın deposunda daha yeni kararlı sürüm bulunamadı.')
        apply_action_icons(window)
        assert window.sidebar_update_button.icon().isNull()
        assert window.sidebar_update_button.text() == '✓'
        checks = []
        monkeypatch.setattr(window.app_update_panel, 'check', lambda: checks.append(True))
        previous_widget = window.stage_stack.currentWidget()
        window.sidebar_update_button.click()
        assert checks == [True]
        assert window.stage_stack.currentWidget() is previous_widget
        assert 'Güncelleme kontrolü kullanılamıyor' in window.sidebar_update_status.text()
    finally:
        close_window_safely(window, QApplication.instance())
