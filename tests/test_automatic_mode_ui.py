import os
import sys

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')

import pytest
from PySide6.QtCore import QEventLoop, QTimer, Qt
from PySide6.QtTest import QSignalSpy
from PySide6.QtWidgets import QApplication, QScrollArea

import main


@pytest.fixture(scope='module')
def qt_app():
    return QApplication.instance() or QApplication([])


def _window(monkeypatch, qt_app, **config):
    settings = {'usage_mode': 'automatic', 'window_layout': 'compact', 'theme': 'light'}
    from catalog import APPLICATIONS
    settings['saved_project_profiles'] = list(APPLICATIONS.values())
    settings.update(config)
    monkeypatch.setattr(main.MainWindow, '_load_config', lambda _self: dict(settings))
    monkeypatch.setattr(main.MainWindow, '_save_config', lambda _self: None)
    window = main.MainWindow()
    window.resize(980, 720)
    window.show()
    qt_app.processEvents()
    return window


@pytest.fixture
def window(monkeypatch, qt_app):
    instance = _window(monkeypatch, qt_app)
    yield instance
    instance.close()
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
    assert window.automatic_action_cards['Yeni sürüm hazırla'].isEnabled()
    window.automatic_github_source_button.click()
    assert window.source_mode == 'github'
    assert window.automatic_github_source_button.isChecked()
    assert window.automatic_action_cards['Yeni sürüm hazırla'].isEnabled()


def test_four_full_action_cards_are_clickable_without_secondary_open_buttons(monkeypatch, qt_app):
    calls = []
    for method in ('_automatic_build', '_prepare_full_draft',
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
    # Journal heading is intentionally visible even when technical output is collapsed.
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
    assert 'Çalışıyor' in window.journal_stage_rows[0].text()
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
    window.operation_log_lines = [f'Build output line {index}' for index in range(250)]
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
    assert window.log.isVisible()
    assert window.log_copy.isVisible()
    assert window.log_clear.isVisible()


def test_stage_count_is_clearly_identified_not_a_compiler_percentage(window):
    window._automatic_operation_active = True
    window.operation_log_lines = []
    window._workflow_stage_plan = ('Kaynakları hazırla', 'Projeyi tanı', 'Testleri çalıştır', 'Paket oluştur', 'Paketi doğrula')
    window._reset_automatic_progress()
    window._worker_line('[1] Kaynak hazırlanıyor')
    assert window.operation_progress.maximum() == 100
    assert window.operation_progress.value() == 0
    assert window.progress_stage_count.text() == '0/5 aşama tamamlandı'
    window._worker_line('Build status contains 74% text only')
    assert window.operation_progress.value() == 0
    window._worker_line('İlerleme: 37%')
    assert window.operation_progress.value() == 0
    assert 'aşamaların oranı' in window.progress_status.toolTip()
    window._worker_line('[2] Proje tanıma')
    assert window.operation_progress.value() == 20
    assert window.progress_stage_count.text() == '1/5 aşama tamamlandı'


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
    assert window._automatic_progress_states['tests'] == 'Atlandı'
    # Failed and skipped states must survive without reopening a duplicate panel.
    assert not window.automatic_progress_panel.isVisible()
    assert window._automatic_progress_states['source'] == 'Başarısız'
    assert window._automatic_progress_states['tests'] == 'Atlandı'
    assert window.automatic_action_grid.isVisible()


def test_manual_mode_restores_technical_sidebar_and_automatic_returns_home(window):
    window._set_usage_mode('manual', persist=False)
    assert window.sidebar.isVisible()
    assert window.nav_scroll.isVisible()
    window._set_usage_mode('automatic', persist=False)
    assert window.compact_navigation_button.isVisible()
    assert not window.primary_navigation.isVisible()
    assert not window.sidebar.isVisible()
    assert window.stage_stack.currentWidget() is window.home_page


def test_previous_operations_returns_to_automatic_home(window):
    window._automatic_history()
    assert window.usage_mode == 'automatic'
    assert window.stage_stack.currentWidget() is window._history_page
    assert window.history_page_back_button.text() == '← Otomatik Mod’a dön'
    window.history_page_back_button.click()
    assert window.stage_stack.currentWidget() is window.home_page
    assert window.usage_mode == 'automatic'


def test_small_window_uses_one_column_and_scrollable_home(window, qt_app):
    window.resize(680, 480)
    qt_app.processEvents()
    window._reflow_automatic_cards()
    assert window._automatic_action_columns == 1
    assert isinstance(window.home_page, QScrollArea)
    assert window.home_page.horizontalScrollBarPolicy() == Qt.ScrollBarAlwaysOff
    assert window.automatic_app_name.wordWrap()


def test_wide_window_uses_two_columns(window, qt_app):
    window.resize(1160, 780)
    qt_app.processEvents()
    window._reflow_automatic_cards()
    assert window._automatic_action_columns == 2
    buttons = list(window.automatic_action_cards.values())
    qt_app.processEvents()
    assert buttons[0].geometry().y() == buttons[1].geometry().y()
    assert buttons[0].geometry().x() < buttons[1].geometry().x()


def test_result_is_a_dedicated_page_with_home_return(window):
    window._operation_return_view = window.home_page, '', ''
    window.stage_stack.setCurrentWidget(window.result_panel)
    window.result_home_button.show()
    assert window.stage_stack.isVisible()
    assert window.result_panel.isVisible()
    window.result_home_button.click()
    assert window.stage_stack.isVisible()
    assert window.stage_stack.currentWidget() is window.home_page
    assert not window.result_panel.isVisible()


def test_worker_runs_off_ui_thread_and_event_loop_keeps_ticking(window, monkeypatch, tmp_path, qt_app):
    import operation_feedback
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
    window._launch([sys.executable, '-c',
                    'import time; [print(f"PyInstaller detail {i}") for i in range(500)]; time.sleep(0.2)'],
                   'UI tepkisellik testi')
    assert window.stage_stack.currentWidget() is window.home_page
    # The obsolete secondary progress panel remains hidden; only the journal shows stages.
    assert not window.automatic_progress_panel.isVisible()
    assert window.automatic_action_grid.isVisible()
    assert not window.automatic_action_grid.isEnabled()
    window.log_toggle.click()
    assert window.log.isVisible()
    loop = QEventLoop()
    heartbeat_count = [0]
    heartbeat = QTimer()
    heartbeat.setInterval(10)
    heartbeat.timeout.connect(lambda: heartbeat_count.__setitem__(0, heartbeat_count[0] + 1))
    window.worker.completed.connect(lambda _code: loop.quit())
    heartbeat.start()
    QTimer.singleShot(5000, loop.quit)
    loop.exec()
    heartbeat.stop()
    qt_app.processEvents()
    assert heartbeat_count[0] > 0
    assert 'Başarılı' in window.result_description.toPlainText()
    assert window.work_surface.isVisible()
    assert window.stage_stack.currentWidget() is window.result_panel
    assert window.result_home_button.isVisible()
    assert len([line for line in window.operation_log_lines
                if line.startswith('PyInstaller detail ')]) == 500
    assert 'PyInstaller detail 499' in window.log.toPlainText()
