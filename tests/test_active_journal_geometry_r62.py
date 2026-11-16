"""The active journal reserves room for its progress and bottom action row."""
import pytest
from PySide6.QtWidgets import QApplication

from operation_result_summary import friendly_failure


@pytest.mark.parametrize('size', [(1280, 850), (800, 600), (680, 480)])
def test_active_progress_and_controls_fit(monkeypatch, size):
    import main
    app = QApplication.instance() or QApplication([])
    monkeypatch.setattr(main.MainWindow, '_load_config', lambda _: {'usage_mode': 'manual'})
    monkeypatch.setattr(main.MainWindow, '_save_config', lambda _: None)
    window = main.MainWindow()
    try:
        window.resize(*size)
        window.show()
        window._journal_open = True
        window._workflow_stage_plan = ('Kaynak', 'Proje', 'Testler', 'Derle ve paketle', 'Bütünlük')
        window.operation_log_lines = ['[1] Kaynak', '[2] Proje', '[3] Testler', '[4] Derle ve paketle']
        window._refresh_stage_journal()
        window._update_compact_journal()
        window.progress_phase_title.setText('Uygulamayı ve paketi hazırla · ' * 5)
        window.progress_phase_title.show()
        window.progress_status.setText('%22')
        window.progress_status.show()
        window.operation_progress.show()
        window.progress_estimate_hint.show()
        window.pause_button.show()
        window.cancel_button.setText('İptal Et')
        window.cancel_button.show()
        app.processEvents()

        journal = window.log.parentWidget()
        title = window.progress_phase_title
        last = window.journal_stage_rows[4]
        assert window.journal_stage_scroll.viewport().height() >= last.geometry().bottom() + 1
        assert window.journal_stage_scroll.geometry().bottom() < title.geometry().top()
        assert title.geometry().bottom() < window.operation_progress.geometry().top()
        assert window.progress_estimate_hint.geometry().bottom() < journal.height()
        buttons = (window.pause_button, window.cancel_button, window.log_toggle, window.journal_reveal)
        for detail in (False, True, False):
            window._set_detail_log_visible(detail)
            app.processEvents()
            assert all(button.parentWidget() is journal.parentWidget() for button in buttons)
            assert {button.height() for button in buttons} == {36}
            assert len({button.geometry().top() for button in buttons}) == 1
            assert buttons[0].geometry().top() > journal.geometry().bottom()
            assert all(a.geometry().right() < b.geometry().left() for a, b in zip(buttons, buttons[1:]))
            assert buttons[0].width() < 180
            assert buttons[-1].geometry().right() < journal.parentWidget().width()
        window._toggle_journal_panel()
        app.processEvents()
        assert not journal.isVisible()
        assert window.cancel_button.isVisible()
    finally:
        window.close()
        app.processEvents()


def test_npm_missing_tarball_has_specific_summary():
    result = friendly_failure([
        'npm error 404 Not Found - GET https://registry.npmjs.org/minimatch/-/minimatch-10.3.0.tgz - Not found',
        'PAKET_HATASI=Derleme, bağımlılık veya test komutu başarısız oldu (kod 1).',
    ])
    assert 'minimatch-10.3.0.tgz' in result[0] and '404' in result[0]
