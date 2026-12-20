import os
import sys
import time
from pathlib import Path

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')

import pytest
from PySide6.QtCore import QTimer, Qt, QThread
from PySide6.QtTest import QSignalSpy
from PySide6.QtWidgets import QApplication, QScrollArea
from shiboken6 import isValid

import main


@pytest.fixture(scope='module')
def qt_app():
    return QApplication.instance() or QApplication([])


def _window(monkeypatch, qt_app, **config):
    settings = {'usage_mode': 'automatic', 'window_layout': 'compact', 'theme': 'light',
                'github_registry_migrated': True}
    from catalog import APPLICATIONS
    settings['saved_project_profiles'] = list(APPLICATIONS.values())
    settings.update(config)
    monkeypatch.setattr(main.MainWindow, '_load_config', lambda _self: dict(settings))
    monkeypatch.setattr(main.MainWindow, '_save_config', lambda _self: None)
    # This suite measures UI and package-worker behavior, not network access.
    # ReleaseCenterPanel starts a background GitHub repository request during
    # MainWindow construction.  That unrelated QThread can outlive a fast test
    # and crash the Python process *after* pytest prints 'passed'.  The same
    # read-only startup request is suppressed by the frozen smoke-test path.
    from release_center_panel import ReleaseCenterPanel
    monkeypatch.setattr(ReleaseCenterPanel, '_refresh_github_repositories',
                        lambda _self, **_kwargs: None)
    from app_update_panel import AppUpdatePanel
    monkeypatch.setattr(AppUpdatePanel, 'automatic_check', lambda _self: None)
    window = main.MainWindow()
    window._set_usage_mode('automatic', persist=False)
    window.resize(980, 720)
    window.show()
    qt_app.processEvents()
    # Startup now opens the shared dashboard. These cases exercise the
    # explicit Automatic Mode page, after the startup navigation has settled.
    window._set_usage_mode('automatic', persist=False)
    qt_app.processEvents()
    return window


@pytest.fixture
def window(monkeypatch, qt_app):
    instance = _window(monkeypatch, qt_app)
    yield instance
    # A passing assertion is not enough: deleting a running QThread can
    # crash Windows after pytest has printed its PASS summary.
    qt_app.processEvents()
    live_threads = []
    for thread in instance.findChildren(QThread):
        if isValid(thread) and thread.isRunning():
            # Do not terminate background work. Wait for its normal finish,
            # allowing queued Qt signals to be delivered between checks.
            for _ in range(100):
                qt_app.processEvents()
                if thread.wait(50):
                    break
            if thread.isRunning():
                live_threads.append(thread.objectName() or type(thread).__name__)
    assert not live_threads, f'QThread objects still running at teardown: {live_threads}'
    # Source/version previews are Python threads, distinct from QThread. A real
    # window refuses immediate close until they finish; don't weaken that guard
    # or mark a deferred close as a product failure. Request orderly shutdown
    # and make any lingering work a bounded, explicit test failure.
    instance._inspection_shutting_down.set()
    for _ in range(400):
        with instance._inspection_threads_lock:
            previews = list(instance._inspection_threads)
        if not any(t.is_alive() for t in previews):
            break
        for preview in previews:
            if preview.is_alive():
                preview.join(timeout=0.05)
        qt_app.processEvents()
    with instance._inspection_threads_lock:
        pending = [t.name for t in instance._inspection_threads if t.is_alive()]
    assert not pending, f'Source preview threads still running: {pending}'
    assert instance.close(), 'MainWindow refused to close after worker shutdown'
    qt_app.processEvents()


def _select_rundows(window):
    index = window.app_choice.findText('RunDows')
    assert index >= 0
    window.app_choice.setCurrentIndex(index)
    QApplication.processEvents()


def test_first_open_is_automatic_home_with_app_and_source(window):
    assert window.usage_mode == 'automatic'
    assert window.stage_stack.currentWidget() is window.home_page
    assert isinstance(window.home_page, QScrollArea)
    assert window.compact_navigation_button.isVisible()
    assert not window.primary_navigation.isVisible()
    assert not window.sidebar.isVisible()
    assert window.app_choice.currentText() == 'Uygulama seç...'
    assert window.automatic_app_name.text() == 'Henüz uygulama seçilmedi'
    assert window.automatic_action_cards['Kurulum dosyası oluştur'].isEnabled()
    assert not window.automatic_action_cards['Yeni sürüm hazırla'].isEnabled()
    assert not window.automatic_action_cards['Hazır paketi kontrol et'].isEnabled()
    assert window.automatic_action_cards['Önceki işlemler'].isEnabled()
    assert window.automatic_github_source_button.isChecked()
    assert window.github_status.text() in {'Kontrol edilmedi', 'Bağlı değil'}


def test_category_change_resets_selection_and_requires_application(window, monkeypatch):
    _select_rundows(window)
    assert window.automatic_action_cards['Kurulum dosyası oluştur'].isEnabled()
    window.category_choice.setCurrentText('Chrome / Edge Eklentileri')
    assert window.app_choice.currentText() == 'Eklenti seç...'
    assert not window.automatic_action_cards['Hazır paketi kontrol et'].isEnabled()
    assert window.app_choice_label.text() == 'Eklenti'
    messages = []
    monkeypatch.setattr(main.QMessageBox, 'warning',
                        lambda _parent, title, body: messages.append((title, body)))
    assert window._require_application() is False
    assert messages and 'seçin' in messages[0][1]
    window.category_choice.setCurrentText('Windows Uygulamaları')
    assert window.app_choice.currentText() == 'Uygulama seç...'
    assert window.app_choice_label.text() == 'Uygulama'


def test_app_selection_updates_name_badge_version_and_release_state(window):
    _select_rundows(window)
    assert window.automatic_app_name.text() == 'RunDows'
    assert window.automatic_app_icon.pixmap() is not None
    assert window.automatic_action_cards['Kurulum dosyası oluştur'].isEnabled()
    window.automatic_version_input.setText('0.9.32')
    assert window.version.text() == '0.9.32'


def test_github_and_computer_source_toggle_on_home(window):
    _select_rundows(window)
    window.automatic_local_source_button.click()
    assert window.source_mode == 'computer'
    assert window.automatic_local_source_button.isChecked()
    assert window.automatic_source_browse.isVisible()
    assert not window.automatic_action_cards['Yeni sürüm hazırla'].isEnabled()
    window.automatic_github_source_button.click()
    assert window.source_mode == 'github'
    assert window.automatic_github_source_button.isChecked()
    assert window.automatic_action_cards['Yeni sürüm hazırla'].isEnabled()


def test_four_full_action_cards_are_clickable_without_secondary_open_buttons(monkeypatch, qt_app):
    calls = []
    for method in ('_automatic_build', '_automatic_prepare_publish',
                   '_automatic_import_package', '_automatic_history'):
        monkeypatch.setattr(main.MainWindow, method,
                            lambda self, key=method: calls.append(key))
    window = _window(monkeypatch, qt_app)
    try:
        _select_rundows(window)
        cards = window.automatic_action_cards
        assert len(cards) == 4
        assert all(button.isEnabled() for button in cards.values())
        assert all('Aç' not in button.text() for button in cards.values())
        for button in cards.values():
            spy = QSignalSpy(button.clicked)
            button.click()
            assert spy.count() == 1
        assert len(calls) == 4
    finally:
        window.close()
        qt_app.processEvents()


def test_local_source_shows_registered_target_without_catalog(window, monkeypatch, tmp_path):
    from github_sync import repositories
    repository = repositories()['packpilot']
    source = tmp_path / 'PackPilot.zip'
    context = (None, 'computer', str(source))
    monkeypatch.setattr(window, '_expert_profile_context', lambda: context)
    window.source_mode = 'computer'
    window._local_source_entries[None] = str(source)
    window._expert_profile_key = context
    window._expert_source_pending = False
    window._expert_source_error = False
    window._expert_source_detected_profile = {
        'name': 'PackPilot', 'url': 'https://github.com/' + repository,
    }
    window._refresh_automatic_home()
    assert window.automatic_github_details.isHidden()
    assert window.automatic_source_path.text() == 'PackPilot.zip'
    assert repository in window.automatic_local_release_target.text()
    assert window.automatic_action_cards['Yeni sürüm hazırla'].property('cardTitle') == 'Hazırla ve yayımla'


def test_progress_only_marks_observed_steps_and_skips_unrun_tests(window):
    window._reset_automatic_progress()
    window._record_automatic_progress('[1] Kaynakları GitHub’dan al / güncelle')
    assert window._automatic_progress_states['source'] == 'Çalışıyor'
    window._record_automatic_progress('[2] Kaynakları ve sürümü doğrula')
    assert window._automatic_progress_states['source'] == 'Tamamlandı'
    assert window._automatic_progress_states['app'] == 'Çalışıyor'
    window._record_automatic_progress('[3] Yerel test paketini oluştur')
    assert window._automatic_progress_states['app'] == 'Tamamlandı'
    assert window._automatic_progress_states['tests'] == 'Atlandı'
    assert window._automatic_progress_states['setup'] == 'Çalışıyor'
    window._record_automatic_progress('AUTO_SIGNING_UNAVAILABLE={"status":"unsupported"}')
    assert window._automatic_progress_states['security'] == 'Atlandı veya desteklenmiyor'
    window._record_automatic_progress('FINAL_OUTPUT_VERIFIED={"sha256":"abc"}')
    window._record_automatic_progress('AUTO_RELEASE_READINESS={}')
    window._record_automatic_progress('WORKSPACE_CLEANUP=completed')
    assert window._automatic_progress_states['files'] == 'Doğrulandı'
    assert window._automatic_progress_states['cleanup'] == 'Tamamlandı'
    assert window._automatic_progress_states['tests'] != 'Tamamlandı'


def test_auto_detail_log_is_collapsed_and_worker_lines_are_not_rendered(window):
    assert not window.log.isVisible()
    assert not window.log_detail_visible
    assert not window.log_title.isVisible()
    window.journal_reveal.click()
    assert window.log_title.isVisible()
    assert window.log_toggle.isVisible()
    window.operation_log_lines = []
    window._worker_line('PyInstaller: collecting runtime modules')
    window._worker_line('Inno Setup: compiling script')
    assert 'PyInstaller' in window.operation_log_lines[0]
    assert 'Inno Setup' in window.operation_log_lines[1]
    window._worker_line('[1] Kaynak hazırlanıyor')
    assert window.journal_stage_panel.isVisible()
    assert 'Kaynakları hazırla ve kontrol et' in window.journal_stage_rows[0].text()
    assert window.journal_stage_rows[0].property('stageStatus') == 'Çalışıyor'
    assert 'Çalışıyor' in window.journal_stage_rows[0].accessibleName()
    assert 'PyInstaller' not in window.journal_stage_rows[0].text()
    assert window.operation_progress.value() == 0
    window.log_toggle.click()
    assert window.log.isVisible()
    assert 'PyInstaller' in window.log.toPlainText()
    assert window.log_detail_visible
    assert 'PyInstaller' in window.log.toPlainText()
    window.log_toggle.click()
    assert not window.log_detail_visible
    assert not window.log.isVisible()


def test_detail_log_toggle_copy_scroll_and_collapse(window, qt_app):
    window.operation_log_lines = ['[1] Kaynak hazırlanıyor'] + [
        f'Build output line {index}' for index in range(250)]
    window._refresh_stage_journal()
    window.log_toggle.click()
    qt_app.processEvents()
    assert window.log.isVisible()
    assert window.log_title.isVisible()
    assert window.log_copy.isVisible()
    assert window.log.verticalScrollBar().maximum() > 0
    window.log_copy.click()
    assert QApplication.clipboard().text() == '\n'.join(window.operation_log_lines)
    window.log_toggle.click()
    assert not window.log.isVisible()
    assert window.operation_log_lines[-1] == 'Build output line 249'


def test_stale_source_inspection_flag_keeps_operation_detail_and_copy(window, qt_app):
    """Source preview state must not conceal an operation's full diagnostic record."""
    window.operation_log_lines = ['[1] Kaynak hazırlanıyor', 'PyInstaller: collecting runtime modules']
    window._source_inspection_journal_active = True
    window._source_inspection_events = []
    window._refresh_stage_journal()
    window.journal_reveal.click()
    window.log_toggle.click()
    qt_app.processEvents()
    assert 'PyInstaller' in window.log.toPlainText()
    window.log_copy.click()
    assert QApplication.clipboard().text() == '\n'.join(window.operation_log_lines)


def test_detail_log_remains_available_after_operation_finishes(window):
    window.operation_log_lines = ['[1] Kaynakları hazırla', 'tool output', 'WORKSPACE_CLEANUP=completed']
    window._automatic_operation_active = True
    window._reset_automatic_progress()
    window._record_automatic_progress('[1] Kaynakları hazırla')
    window._finish_automatic_progress(0)
    assert not window.log.isVisible()
    window.log_toggle.click()
    assert window.log.isVisible()
    assert 'tool output' in window.log.toPlainText()
    assert 'WORKSPACE_CLEANUP=completed' in window.log.toPlainText()


def test_manual_mode_shows_summary_by_default(window):
    window.operation_log_lines = ['Manual tool output']
    window._set_usage_mode('manual', persist=False)
    assert not window.log_detail_visible
    assert not window.log.isVisible()
    window.journal_reveal.click()
    assert window.log.isVisible()
    assert not window.log_copy.isVisible()
    assert not window.log_clear.isVisible()
    window.log_toggle.click()
    assert window.log_copy.isVisible()
    assert window.log_clear.isVisible()


def test_stage_count_is_clearly_identified_not_a_compiler_percentage(window):
    window._automatic_operation_active = True
    window.operation_log_lines = []
    window._workflow_stage_plan = ('Kaynakları hazırla', 'Projeyi tanı', 'Testleri çalıştır', 'Paket oluştur', 'Paketi doğrula')
    window._reset_automatic_progress()
    window._worker_line('[1] Kaynak hazırlanıyor')
    assert window.operation_progress.maximum() == 0
    assert window.progress_stage_count.text() == '0/5 tamamlandı'
    window._worker_line('Build status contains 74% text only')
    assert window.operation_progress.maximum() == 0
    window._worker_line('[2] Proje tanıma')
    assert window.operation_progress.maximum() == 0
    assert window.progress_stage_count.text() == '1/5 tamamlandı'
    window._worker_line('PACKAGING_PROGRESS={"phase":"copy","completed":320,"total":500,"unit":"bytes"}')
    assert window.operation_progress.maximum() == 100
    assert window.operation_progress.value() == 64
    window._worker_line('PACKAGING_PROGRESS={"phase":"build"}')
    assert window.operation_progress.maximum() == 0


def test_packaging_entries_share_the_generic_engine(window, monkeypatch):
    calls = []
    monkeypatch.setattr(window, '_open_generic_package', lambda **options: calls.append(options))
    window.app_choice.setCurrentText('RunDows')
    assert window.selected_application_id() == 'rundows'
    window.package.setChecked(True)
    window._start()
    # Managed preparation now asks for approval and uses the shared staged
    # workflow. It must not silently take the older generic dialog shortcut.
    managed = []
    monkeypatch.setattr(window, '_expert_profile_context', lambda: ('rundows', 'computer', 'source.zip'))
    monkeypatch.setattr(main.QMessageBox, 'question', lambda *a, **k: main.QMessageBox.StandardButton.Yes)
    monkeypatch.setattr(window, '_start_automatic_stages', lambda **options: managed.append(options))
    window.source_mode = 'computer'
    window._prepare_managed_candidate()
    assert calls == [{'automatic': False}]
    assert managed == [{'release': False, 'target_version': window.version.text().strip(), 'setup': True}]


def test_release_progress_keeps_release_titles_and_detailed_messages(window):
    from universal_release import PUBLISH_STAGES

    window.operation_kind = 'universal_release_review'
    window._workflow_stage_plan = PUBLISH_STAGES
    window.operation_log_lines = []
    window._worker_line(f'[1] {PUBLISH_STAGES[0]}')
    window._worker_line(f'[2] {PUBLISH_STAGES[1]}')
    window._worker_line('Windows testi için pakete bağlı açık atlama onayı doğrulandı.')
    assert window.journal_stage_rows[0].property('stageStatus') == 'Tamamlandı'
    assert window.journal_stage_rows[1].property('stageTitle') == PUBLISH_STAGES[1]
    assert window.journal_stage_rows[1].property('stageStatus') == 'Çalışıyor'
    window._set_detail_log_visible(True)
    assert PUBLISH_STAGES[1] in window.log.toPlainText()
    assert 'açık atlama onayı doğrulandı' in window.log.toPlainText()


def test_registered_source_check_launches_only_source_validation(window, monkeypatch):
    reads = []
    monkeypatch.setattr(window, '_check_expert_source', lambda: reads.append(True))
    monkeypatch.setattr(window, '_launch', lambda *a, **k: pytest.fail('source check launched a workflow'))
    window.source_check_button.click()
    assert reads == [True]


def test_repeated_stage_updates_one_summary_row_only(window):
    window._automatic_operation_active = True
    window._reset_automatic_progress()
    row = window.automatic_progress_rows['setup'][1]
    window._record_automatic_progress('[4] Kurulum dosyası oluştur')
    window._record_automatic_progress('[4] Kurulum dosyası oluştur')
    assert window.automatic_progress_rows['setup'][1] is row
    assert sum(1 for _key, (_title, _row) in window.automatic_progress_rows.items()) == 8
    assert window._automatic_progress_states['setup'] == 'Çalışıyor'


def test_failed_progress_marks_active_failed_and_later_steps_skipped(window):
    window._automatic_operation_active = True
    window._reset_automatic_progress()
    window._record_automatic_progress('[1] Kaynakları GitHub’dan al / güncelle')
    window._finish_automatic_progress(1)
    assert window._automatic_progress_states['source'] == 'Başarısız'
    assert window._automatic_progress_states['tests'] == 'Başlamadı · önceki aşama başarısız'
    # Failed and not-started states must survive without reopening a duplicate panel.
    assert not window.automatic_progress_panel.isVisible()
    assert window._automatic_progress_states['source'] == 'Başarısız'
    assert window._automatic_progress_states['tests'] == 'Başlamadı · önceki aşama başarısız'
    assert window.automatic_action_grid.isVisible()


def test_manual_mode_restores_technical_sidebar_and_automatic_returns_home(window):
    window._set_usage_mode('manual', persist=False)
    assert not window.sidebar.isVisible()
    window._set_usage_mode('automatic', persist=False)
    assert window.compact_navigation_button.isVisible()
    assert not window.primary_navigation.isVisible()
    assert not window.sidebar.isVisible()
    assert window.stage_stack.currentWidget() is window.home_page


def test_previous_operations_returns_to_automatic_home(window):
    window._automatic_history()
    assert window.usage_mode == 'automatic'
    assert window.stage_stack.currentWidget() is window._history_page
    assert window.history_page_back_button.text() == 'Ana Sayfaya dön'
    window.history_page_back_button.click()
    assert window.stage_stack.currentWidget() is window.dashboard_page
    assert window.usage_mode == 'automatic'


def test_small_window_uses_one_column_and_scrollable_home(window, qt_app):
    window.resize(680, 480)
    qt_app.processEvents()
    window._reflow_automatic_cards()
    assert window._automatic_action_columns == 1
    assert isinstance(window.home_page, QScrollArea)
    assert window.home_page.horizontalScrollBarPolicy() == Qt.ScrollBarAlwaysOff
    assert window.automatic_app_name.wordWrap()


def test_wide_window_keeps_single_visible_action_in_one_column(window, qt_app):
    # The approved Automatic Mode shows only the combined publish action.
    # A wide viewport must not create an empty second column for one card.
    window.resize(1160, 780)
    qt_app.processEvents()
    window._reflow_automatic_cards()
    buttons = [button for button in window.automatic_action_cards.values() if not button.isHidden()]
    assert len(buttons) == 1
    assert buttons[0] is window.automatic_action_cards['Yeni sürüm hazırla']
    assert window._automatic_action_columns == 1
    assert window.automatic_action_layout.getItemPosition(
        window.automatic_action_layout.indexOf(buttons[0]))[:2] == (0, 0)


def test_wide_window_uses_two_columns_when_two_actions_are_visible(window, qt_app):
    # Verify that the responsive two-column behavior still works if multiple
    # action cards are shown in the future; this does not change production UI.
    window.resize(1160, 780)
    qt_app.processEvents()
    assert window.home_page.viewport().width() - 24 >= 752
    extra = window.automatic_action_cards['Kurulum dosyası oluştur']
    extra.show()
    qt_app.processEvents()
    window._reflow_automatic_cards()
    assert window._automatic_action_columns == 2
    buttons = [button for button in window.automatic_action_cards.values() if not button.isHidden()]
    assert len(buttons) == 2
    for index, button in enumerate(buttons):
        row, column, _, _ = window.automatic_action_layout.getItemPosition(
            window.automatic_action_layout.indexOf(button))
        assert (row, column) == (0, index)


def test_result_is_a_dedicated_page_with_home_return(window):
    window._operation_return_view = window.home_page, '', ''
    window.stage_stack.setCurrentWidget(window.result_panel)
    window.result_home_button.show()
    assert window.stage_stack.isVisible()
    assert window.result_panel.isVisible()
    window.result_home_button.click()
    assert window.stage_stack.isVisible()
    assert window.stage_stack.currentWidget() is window.dashboard_page
    assert not window.result_panel.isVisible()


def test_worker_runs_off_ui_thread_and_event_loop_keeps_ticking(window, monkeypatch, tmp_path, qt_app, qtbot):
    import operation_feedback
    # Selecting a catalog app refreshes its source profile. This responsiveness
    # test covers the packaging worker and Qt event loop, not GitHub transport;
    # keep it deterministic and prevent a live HTTPS request from outlasting
    # the short-lived test window on Windows.
    import expert_project_profile
    monkeypatch.setattr(
        expert_project_profile, 'inspect_profile',
        lambda _source, **_kwargs: {key: '' for key in expert_project_profile.FIELD_NAMES})
    _select_rundows(window)

    class FeedbackStub:
        def __init__(self, _path):
            pass
        def start(self, *_args):
            pass
        def finish(self, *_args):
            pass

    monkeypatch.setattr(operation_feedback, 'Feedback', FeedbackStub)
    window._output_destination = lambda _app: str(tmp_path)
    window.recovery_panel.refresh_job_status = lambda: None
    release_child = tmp_path / 'release-worker'
    program = '''
from pathlib import Path
import sys
import time

for index in range(500):
    print(f"PyInstaller detail {index}")
release = Path(sys.argv[1])
deadline = time.monotonic() + 30
while not release.is_file() and time.monotonic() < deadline:
    time.sleep(0.02)
sys.exit(0 if release.is_file() else 1)
'''
    window._launch([sys.executable, '-c', program, str(release_child)], 'UI tepkisellik testi')
    package_thread = window.thread  # Keep a strong reference until it really stops.
    assert package_thread is not None
    assert window.stage_stack.currentWidget() is window.home_page
    # The obsolete secondary progress panel remains hidden; only the journal shows stages.
    assert not window.automatic_progress_panel.isVisible()
    assert window.automatic_action_grid.isVisible()
    assert not window.automatic_action_grid.isEnabled()
    window.log_toggle.click()
    assert window.log.isVisible()
    heartbeat_count = [0]
    heartbeat = QTimer()
    heartbeat.setInterval(10)
    heartbeat.timeout.connect(lambda: heartbeat_count.__setitem__(0, heartbeat_count[0] + 1))
    heartbeat.start()
    try:
        qtbot.waitUntil(lambda: heartbeat_count[0] > 0, timeout=5000)
        assert isValid(package_thread) and package_thread.isRunning()
    finally:
        heartbeat.stop()
        release_child.touch()
    # First synchronize with the native worker thread, then let the GUI process
    # its already-queued result/output and bounded cleanup callbacks. Completion
    # must stop QThread without requiring the GUI loop to dispatch quit().
    assert package_thread.wait(5000), 'Packaging QThread still running after child release'
    cleanup_deadline = time.monotonic() + 15
    while window.thread is not None and time.monotonic() < cleanup_deadline:
        qt_app.processEvents()
        time.sleep(0.001)
    qt_app.processEvents()
    assert window.thread is None, 'GUI did not finish worker cleanup after native thread exit'
    assert 'Başarılı' in window.result_description.toPlainText()
    assert window.work_surface.isVisible()
    # A completed background job must not replace the automatic-mode page.
    # Its report is accessible only from the compact journal.
    assert window.stage_stack.currentWidget() is window.home_page
    assert window._journal_report_ready is True
    # Keep the usual completion assertion too; the wait above also acts as a
    # guard on PySide wrapper validity after queued Qt cleanup runs.
    if isValid(package_thread):
        assert package_thread.wait(5000), 'Packaging QThread still running after completion'
    assert window.journal_report_button.isVisible()
    assert window.journal_report_button.isEnabled()
    assert not window.journal_report_view.isVisible()
    assert not window.journal_save_report.isVisible()
    window.journal_report_button.click()
    qt_app.processEvents()
    assert window.stage_stack.currentWidget() is window.home_page
    # Qt's isVisible() depends on every ancestor; the journal may be clipped or
    # temporarily hidden by its containing workflow during offscreen testing.
    # Check the control's own hidden flag and the actual report mode instead.
    assert window._journal_report_open is True
    assert not window.journal_report_view.isHidden()
    assert not window.journal_save_report.isHidden()
    assert window.journal_report_button.text() == 'Aşamalara Dön'
    assert window.journal_stage_scroll.isHidden()
    assert 'Başarılı' in window.journal_report_view.toPlainText()
    window.journal_report_button.click()
    qt_app.processEvents()
    assert window._journal_report_open is False
    assert window.journal_report_view.isHidden()
    assert window.journal_save_report.isHidden()
    assert window.journal_report_button.text() == 'İşlem Raporu'
    assert len([line for line in window.operation_log_lines
                if line.startswith('PyInstaller detail ')]) == 500
    # Opening the in-journal report intentionally collapses the technical log.
    # The evidence stays in operation_log_lines; reopen its *detail view* before
    # asserting what is rendered in the QPlainTextEdit.
    assert window.log_detail_visible is False
    assert 'PyInstaller detail' not in window.log.toPlainText()
    assert window.log_toggle.isEnabled()
    window.log_toggle.click()
    qt_app.processEvents()
    assert window.log_detail_visible is True
    # The already completed packaging operation owns this view, even if a
    # read-only GitHub source preview had been opened in the meantime.
    assert window._source_inspection_journal_active is False
    # The default diagnostics filter shows only important events. The complete
    # evidence remains available through the explicit All filter.
    all_index = window.log_filter.findData('all')
    assert all_index >= 0
    window.log_filter.setCurrentIndex(all_index)
    qt_app.processEvents()
    assert 'PyInstaller detail 499' in window.log.toPlainText()


def test_manual_packaging_uses_colored_stage_rows(window, qt_app):
    from overall_progress import OverallProgress
    window.operation_log_lines = []
    window.usage_mode = 'manual'
    window.journal_reveal.click()
    window._workflow_stage_plan = ['Kaynak', 'Tanıma', 'Testler', 'Derleme', 'Doğrulama']
    window._overall_progress = OverallProgress()
    window._worker_line('[1] Kaynak hazırlanıyor')
    window._worker_line('[2] Proje türü belirleniyor')
    window._worker_line('[3] Testler çalışıyor')
    window._refresh_stage_journal()
    qt_app.processEvents()
    assert window.journal_stage_scroll.isVisible()
    assert not window.log.isVisible()
    assert window.journal_stage_rows[0].property('stageStatus') == 'Tamamlandı'
    assert window.journal_stage_rows[2].property('stageStatus') == 'Çalışıyor'
    assert window._overall_progress.stage == 2
    assert 'Kaynak hazırlanıyor' != window.progress_phase_title.text()
    window._overall_progress = None


def test_live_configuration_selection_does_not_launch_again(window, tmp_path, monkeypatch):
    import time
    from overall_progress import OverallProgress
    window._overall_progress_timer = QTimer(window)
    config = tmp_path/'.env.local'
    config.write_text('NEXT_PUBLIC_URL=https://example.invalid\n')
    window.thread = object()
    window.operation_app = 'generic-project'
    window._awaiting_project_input = True
    window._required_project_file = '.env.local'
    window._required_project_fields = ('NEXT_PUBLIC_URL',)
    window._project_retry_command = ()
    window._input_response_file = tmp_path/'response.json'
    window._input_wait_started = time.monotonic()
    window._overall_progress = OverallProgress()
    monkeypatch.setattr(main.QFileDialog, 'getOpenFileName', lambda *a: (str(config), ''))
    monkeypatch.setattr(window, '_launch', lambda *a, **k: pytest.fail('must not restart'))
    try:
        window._retry_with_project_input()
        assert window._input_response_file.is_file()
        assert not window._awaiting_project_input
    finally:
        window.thread = None
        window._overall_progress_timer.stop()
        window._overall_progress = None


def test_live_input_request_opens_selection_from_worker_event(window, qt_app, tmp_path, monkeypatch):
    import json
    from overall_progress import OverallProgress
    window.operation_log_lines = []
    window.operation_app = 'generic-project'
    window._overall_progress = OverallProgress()
    window._overall_progress_timer = QTimer(window)
    window._input_response_file = tmp_path/'response.json'
    window._project_retry_command = ()
    config = tmp_path/'.env.local'
    config.write_text('NEXT_PUBLIC_URL=https://example.invalid\n')
    opened = []
    def select(*args):
        opened.append(args[1])
        return str(config), ''
    monkeypatch.setattr(main.QFileDialog, 'getOpenFileName', select)
    monkeypatch.setattr(window, '_launch', lambda *a, **k: pytest.fail('must not restart'))
    try:
        window._worker_line('PROJECT_INPUT_REQUIRED='+json.dumps({'waiting':True,'filename':'.env.local','fields':['NEXT_PUBLIC_URL']}))
        qt_app.processEvents()
        assert len(opened) == 1
        assert 'yapılandırma' in opened[0]
        assert window._input_response_file.is_file()
        assert not window._awaiting_project_input
    finally:
        window._overall_progress_timer.stop()
        window._overall_progress = None


def test_journal_detail_keeps_height_and_activity_clears_stale_warning(window, qt_app):
    window.operation_log_lines = []
    window._worker_line('[1] Kaynak hazırlanıyor')
    window._worker_line('[2] Proje türünü ve yapılandırmayı kontrol et')
    qt_app.processEvents()
    journal = window.findChild(main.QFrame, 'operationJournal')
    before = journal.height()
    assert not window.statusBar().isVisible()
    window.log_toggle.click()
    qt_app.processEvents()
    # Responsive detailed mode deliberately grows rather than clipping logs.
    # Confirm that expansion remains bounded by the available window height.
    assert journal.height() >= before
    assert journal.height() <= window.height()
    assert window.log.height() > 52
    window.statusBar().showMessage('İşlemden 2 dakikadır çıktı alınamadı; durumu kontrol edin.')
    window._idle_warning_issued = True
    window._worker_line('Derleyici yeni çıktı üretti')
    assert window.statusBar().currentMessage() == ''
    assert not window._idle_warning_issued


def test_resumed_configuration_clears_waiting_page_before_tests(window, qt_app):
    window.operation_log_lines = []
    window._required_project_file = '.env.local'
    window._required_project_fields = ('NEXT_PUBLIC_URL',)
    window._awaiting_project_input = True
    window._job_origin_page = window.dashboard_page
    window.stage_stack.setCurrentWidget(window.result_panel)
    window.result_input_button.show()
    window._worker_line('PROJECT_INPUT_RESUMED=Yapılandırma doğrulandı')
    window._worker_line('[3] Testleri çalıştır')
    qt_app.processEvents()
    assert window._required_project_file is None
    assert not window._awaiting_project_input
    assert window.result_input_button.isHidden()
    assert window.stage_stack.currentWidget() is window.dashboard_page
    assert 'bekleniyor' not in window.result_description.toPlainText()


def test_cancelled_result_uses_compact_badge_and_failure_has_distinct_label(window, qt_app):
    window._set_stage_percentage(2, 5, 130)
    qt_app.processEvents()
    assert window.progress_status.text() == 'Durduruldu'
    assert window.progress_status.property('statusBadge') is True
    assert window.progress_status.property('progressState') == 'cancelled'
    assert not window.progress_status.grab().isNull()
    window._set_stage_percentage(2, 5, 1)
    assert window.progress_status.text() == 'Tamamlanamadı'
    assert window.progress_status.property('progressState') == 'failed'


def test_header_navigation_remains_available_during_job(window, monkeypatch):
    window._set_operation_controls(False)
    for name in ('settings_button', 'theme_toggle', 'github_status_button', 'tools_check_button'):
        assert getattr(window, name).isEnabled(), name
    window.thread = object()
    opened = []
    monkeypatch.setattr(window, '_open_required_tools_settings', lambda: opened.append(True))
    monkeypatch.setattr(window, '_launch', lambda *a, **k: pytest.fail('must not replace running job'))
    try:
        window.tools_check_button.click()
        assert opened == [True]
    finally:
        window.thread = None
        window._set_operation_controls(True)


def test_idle_warning_only_marks_active_stage_and_clears_on_output(window, qt_app):
    import time
    from types import SimpleNamespace
    window.operation_log_lines=[]
    window._worker_line('[1] Kaynak hazırlanıyor')
    window._worker_line('[2] Proje türünü kontrol et')
    window._last_worker_activity=time.monotonic()-121
    window.thread=SimpleNamespace(isRunning=lambda:True)
    try:
        window._check_operation_activity()
        assert window._idle_warning_issued
        warnings=[row for row in window.journal_stage_rows if row.property('idleWarning')]
        assert len(warnings)==1
        assert warnings[0].property('stageStatus')=='Çalışıyor'
        assert not warnings[0].grab().isNull()
        window._worker_line('Yeni derleme çıktısı')
        assert not any(row.property('idleWarning') for row in window.journal_stage_rows)
        window._awaiting_project_input=True
        window._last_worker_activity=time.monotonic()-121
        window._check_operation_activity()
        assert not window._idle_warning_issued
    finally:
        window.thread=None
        window._awaiting_project_input=False


def test_detected_technology_and_actual_packager_show_in_stage(window, qt_app):
    window.operation_log_lines=[]
    window._worker_line('PROJECT_TECHNOLOGY={"label":"Next.js + Electron"}')
    window._worker_line('[4] Paket hazırlanıyor')
    window._worker_line('PACKAGING_TECHNOLOGY={"label":"Next.js + Electron","packager":"Inno Setup"}')
    qt_app.processEvents()
    assert 'Next.js + Electron' in window.journal_stage_rows[3].text()
    assert 'Inno Setup' in window.journal_stage_rows[3].text()
    assert 'NSIS' not in window.journal_stage_rows[3].text()


def test_simplified_package_form_keeps_advanced_fields_editable(window, tmp_path, qt_app):
    import json
    (tmp_path/'main.py').write_text('print(1)')
    (tmp_path/'VERSION.txt').write_text('1.0.1')
    (tmp_path/'pilotage-package.json').write_text(json.dumps({'owner':'Owner','url':'https://example.org/app'}))
    window._project_package_source_pending=str(tmp_path)
    window._open_generic_package()
    qt_app.processEvents()
    page=window._generic_package_page
    advanced=page.findChild(main.QFrame,'packageAdvancedSettings')
    toggle=page.findChild(main.QPushButton,'packageAdvancedToggle')
    assert advanced.isHidden()
    license_field=page.findChild(main.QLineEdit,'packageLicenseFile')
    assert advanced.isAncestorOf(license_field)
    toggle.click()
    qt_app.processEvents()
    assert advanced.isVisible()
    license_field.setText('custom-license.txt')
    assert license_field.text()=='custom-license.txt'
    assert page.findChild(main.QLabel,'packageDetectedTechnology').text()=='Python'
    assert page.findChild(main.QLabel,'packageIconPreview').pixmap() is not None
