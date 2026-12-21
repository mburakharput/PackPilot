"""Qt-free regression contracts for integrated tool pages."""
from pathlib import Path

SOURCE = '\n'.join((Path(__file__).resolve().parents[1] / name).read_text(encoding='utf8')
                   for name in ('main.py', 'src/ui/integrated_tool_pages.py', 'src/ui/main_navigation_workspace.py'))


def test_integrated_pages_in_main_stack():
    assert 'self._install_integrated_tool_pages()' in SOURCE
    assert 'self.stage_stack.addWidget(page)' in SOURCE
    assert 'tool.setWindowFlags(Qt.Widget)' in SOURCE
    assert 'page_layout.addWidget(scrollable_content(tool, page), 1)' in SOURCE


def test_navigation_keeps_existing_handlers_and_return_button():
    assert "self.section_home_button = QPushButton('Ana Sayfa')" in SOURCE
    assert 'self._select_stage(self.stage_stack.indexOf(self._windows_test_page))' in SOURCE
    assert 'self._select_stage(self.stage_stack.indexOf(self._queue_page))' in SOURCE
    assert 'self._windows_test_dialog.open()' not in SOURCE
    assert 'self._queue_dialog.open()' not in SOURCE


def test_queue_project_selection_is_updated_on_open():
    assert 'self._queue_dialog.set_applications(self.project_meta, app_id)' in SOURCE


def test_queue_page_does_not_require_app_selection_during_startup():
    assert "initial_app_id = APPLICATIONS.get(self.app_choice.currentText(), '')" in SOURCE
    assert 'OperationQueueDialog(initial_app_id, page)' in SOURCE
    assert 'OperationQueueDialog(APPLICATIONS[self.app_choice.currentText()], page)' not in SOURCE

def test_queue_open_can_show_generic_history_without_enabling_unknown_build():
    assert 'app_id = APPLICATIONS.get(self.app_choice.currentText())' in SOURCE
    assert "if not app_id:" in SOURCE
    assert "getattr(self, 'operation_app', 'generic-project')" in SOURCE
    assert 'self._queue_dialog.set_applications(self.project_meta, app_id)' in SOURCE
