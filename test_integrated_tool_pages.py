"""Qt-free regression contracts for integrated tool pages."""
from pathlib import Path

SOURCE = (Path(__file__).parent / 'main.py').read_text(encoding='utf8')


def test_integrated_pages_in_main_stack():
    assert 'self._install_integrated_tool_pages()' in SOURCE
    assert 'self.stage_stack.addWidget(page)' in SOURCE
    assert 'tool.setWindowFlags(Qt.Widget)' in SOURCE
    assert 'page_layout.addWidget(tool, 1)' in SOURCE


def test_navigation_keeps_existing_handlers_and_return_button():
    assert "back = QPushButton('← İş akışına dön')" in SOURCE
    assert 'self._select_stage(self.stage_stack.indexOf(self._windows_test_page))' in SOURCE
    assert 'self._select_stage(self.stage_stack.indexOf(self._queue_page))' in SOURCE
    assert 'self._windows_test_dialog.open()' not in SOURCE
    assert 'self._queue_dialog.open()' not in SOURCE


def test_queue_project_selection_is_updated_on_open():
    assert 'self._queue_dialog.app_id = app_id' in SOURCE
    assert 'self._queue_dialog.package_button.setEnabled(app_id in VERIFIED_BUILD and app_id != SELF_APP)' in SOURCE


def test_queue_page_does_not_require_app_selection_during_startup():
    assert "initial_app_id = APPLICATIONS.get(self.app_choice.currentText(), '')" in SOURCE
    assert 'OperationQueueDialog(initial_app_id, page)' in SOURCE
    assert 'OperationQueueDialog(APPLICATIONS[self.app_choice.currentText()], page)' not in SOURCE

def test_queue_open_rejects_missing_app_selection():
    assert 'app_id = APPLICATIONS.get(self.app_choice.currentText())' in SOURCE
    assert "if not app_id:" in SOURCE
    assert "'Önce listeden bir uygulama seçin.'" in SOURCE
