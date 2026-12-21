from common_operation_queue import OperationQueue
from common_release_status_panel import summarize
from operation_history import OperationHistory
from pathlib import Path


def test_empty(tmp_path):
    assert summarize(tmp_path / 'queue.json') == []


def test_app_scoped_and_not_auto_approved(tmp_path):
    path = tmp_path / 'queue.json'
    queue = OperationQueue(path)
    for app in ('mizansen', 'rundows'):
        queue.submit(app, 'tools-check', ['check-tools'])
    queue.run_next({'tools-check': lambda job, stage: True})
    result = summarize(path)
    assert len(result) == 2
    assert all(item['ready_to_publish'] is False for item in result)
    assert summarize(path, 'rundows')[0]['app'] == 'rundows'


def test_existing_and_modified_file(tmp_path):
    path = tmp_path / 'queue.json'
    queue = OperationQueue(path)
    jid = queue.submit('mizansen', 'tools-check', ['check-tools'])
    queue.run_next({'tools-check': lambda job, stage: True})
    file = tmp_path / 'package.exe'
    file.write_bytes(b'one')
    OperationHistory(path).record_file(jid, file)
    assert summarize(path)[0]['file_count'] == 1
    file.write_bytes(b'two')
    state = summarize(path)[0]
    assert state['file_count'] == 0
    assert 'Geçerli paket SHA-256 kanıtı' in state['missing']


def test_ui_wiring():
    text = (Path(__file__).resolve().parents[1] / 'src/ui/operation_queue_dialog.py').read_text(encoding='utf8')
    assert 'self.release_status_button.clicked.connect(self.open_release_status)' in text
    assert 'ReleaseStatusPanelDialog(self.queue.path, parent=self)' in text
