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
    widget.app_choice.setCurrentText('RunDows')
    widget.version.setText('1.2.3')
    app.processEvents()
    yield widget
    widget.close()
    app.processEvents()


def pending(window, tmp_path):
    value = {'app': 'rundows', 'artifact': str(tmp_path / 'RunDows-1.2.3-Setup-x64.exe'),
             'version': '1.2.3', 'command': ('inspection-fixture',)}
    window._ready_package_pending = value
    return value


def test_ready_resume_requires_approval_and_uses_shared_cli(window, tmp_path, monkeypatch):
    import main
    value = pending(window, tmp_path)
    monkeypatch.setattr(window, '_release_public_key', lambda: str(tmp_path / 'public.pem'))
    calls = []
    monkeypatch.setattr(window, '_launch', lambda command, *a, **k: calls.append(command))
    monkeypatch.setattr(main.QMessageBox, 'question', lambda *a: main.QMessageBox.No)
    window._resume_ready_package()
    assert calls == []
    monkeypatch.setattr(main.QMessageBox, 'question', lambda *a: main.QMessageBox.Yes)
    window._resume_ready_package()
    assert len(calls) == 1
    command = calls[0]
    assert Path(command[1]).name == 'ready_package_pipeline.py'
    assert command[command.index('--artifact') + 1] == value['artifact']
    assert '--approve-draft' in command and '--approval' not in command


def test_ready_resume_refuses_changed_or_empty_application(window, tmp_path, monkeypatch):
    import main
    pending(window, tmp_path)
    messages = []
    monkeypatch.setattr(main.QMessageBox, 'warning', lambda *a: messages.append(a[1]))
    monkeypatch.setattr(window, '_launch', lambda *a, **k: pytest.fail('wrong application launched'))
    window.app_choice.setCurrentIndex(0)
    window._resume_ready_package()
    assert messages == ['Uygulama seçimi değişti']


def test_release_views_follow_shared_application_and_clear_stale_results(window):
    panel = window.release_center_panel
    assert panel.app_combo.currentData() == 'rundows'
    assert panel.mapping_app.currentData() == 'rundows'
    assert panel.versions_app.currentData() == 'rundows'
    panel.previous_job_combo.addItem('Old job', 'old-job')
    panel.previous_job_combo.setCurrentIndex(1)
    panel._versions_loaded('rundows', [{'version': '1.2.3', 'draft': False,
        'prerelease': False, 'assets': 3, 'repository': 'owner/releases'}], '')
    assert panel.versions_table.rowCount() == 1
    # Switch through the user's one shared selection, not hidden compatibility fields.
    window.app_choice.setCurrentText('MediAsist')
    assert window.selected_application_id() == 'mediasist'
    assert all(combo.currentData() == 'mediasist' for combo in (
        panel.app_combo, panel.mapping_app, panel.versions_app))
    assert panel.previous_job_combo.currentData() == ''
    assert panel.versions_table.rowCount() == 0
    panel._versions_loaded('rundows', [{'version': '9.9.9'}], '')
    assert panel.versions_table.rowCount() == 0
    assert window._release_session['job'] is None
    assert window._release_session['trusted_key'] is None


def test_no_application_means_no_implicit_first_release_profile(window):
    window.app_choice.setCurrentIndex(0)
    panel = window.release_center_panel
    assert panel.app_combo.currentData() is None
    assert panel.versions_app.currentData() is None
    assert panel.mapping_app.currentData() is None
    assert panel.versions_table.rowCount() == 0


def test_release_actions_without_application_fail_before_callback(window, monkeypatch):
    import main
    window.app_choice.setCurrentIndex(0)
    warnings = []
    monkeypatch.setattr(main.QMessageBox, 'warning', lambda *a: warnings.append(a[1]))
    monkeypatch.setattr(window, '_create_release_draft', lambda: pytest.fail('no app selected'))
    window.release_center_panel._run_existing_release_action('draft')
    assert warnings == ['Uygulama seçimi uyuşmuyor']


@pytest.mark.parametrize('width,height', [(800, 600), (1280, 850)])
def test_release_selection_is_shared_and_rendered(window, width, height, tmp_path):
    window.resize(width, height)
    window._navigation_activate_route('publish-drafts')
    QApplication.processEvents()
    panel = window.release_center_panel
    assert not panel.app_combo.isVisible()
    assert not panel.versions_app.isVisible()
    assert not panel.mapping_app.isVisible()
    assert not window.operation_queue_button.isVisible()
    assert not window.windows_test_button.isVisible()
    assert 'RunDows' in panel.application_context.text()
    assert window.stage_stack.currentWidget() is window.release_center_panel
    target = tmp_path / f'gui-1.3.20-release-{width}.png'
    assert window.grab().save(str(target))
