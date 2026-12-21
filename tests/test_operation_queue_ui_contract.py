"""Static UI wiring tests (also run on machines without Qt)."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_queue_accessible_from_main_window():
    source = "\n".join(
        (ROOT / filename).read_text(encoding="utf-8-sig")
        for filename in ('main.py', 'src/ui/integrated_tool_pages.py', 'src/ui/main_window_chrome.py')
    )
    assert 'self.operation_queue_button.clicked.connect(self._open_operation_queue)' in source
    assert 'OperationQueueDialog(initial_app_id, page)' in source
    assert 'app_id = APPLICATIONS.get(self.app_choice.currentText())' in source
    assert 'self._select_stage(self.stage_stack.indexOf(self._queue_page))' in source
    assert 'self._queue_dialog.open()' not in source


def test_queue_ui_enforces_explicitly_registered_safe_operations():
    source = (ROOT / 'src/ui/operation_queue_dialog.py').read_text(encoding='utf-8')
    assert "self.queue.run_next({'tools-check': diagnostic, **callbacks})" in source
    assert "history.record_file(job_id, path)" in source
    assert "self.package_button.setEnabled(bool(self.app_id) and self._package_eligible(self.app_id))" in source
    assert "job['operation'] != 'tools-check'" in source
    assert "self.queue.retry_from_start(self.selected_id(), evidence_checked=True)" in source
    assert 'self.queue.recover_interrupted()' in source


def test_worker_not_run_on_gui_thread():
    source = (ROOT / 'src/ui/operation_queue_dialog.py').read_text(encoding='utf-8')
    assert 'self._worker.moveToThread(self._thread)' in source
    assert 'self._thread.started.connect(self._worker.run)' in source
