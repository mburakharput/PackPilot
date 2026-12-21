from pathlib import Path
from operation_stages import stage_from_line


def test_supported_stages():
    assert stage_from_line('Successful compile (5,5 sec)') == 'Kurulum paketi derleniyor'
    assert stage_from_line('Running pytest tests') == 'Test çıktıları alınıyor'
    assert stage_from_line('SHA256: aaa') == 'Paket doğrulanıyor'


def test_unknown_line_does_not_claim_progress():
    assert stage_from_line('Checking prerequisites...') is None
    assert stage_from_line('') is None


def test_indeterminate_progress_and_completion():
    source = '\n'.join((Path(__file__).resolve().parents[1] / name).read_text(encoding='utf-8')
                       for name in ('main.py', 'src/ui/main_workflow_actions.py', 'src/ui/operation_journal_setup.py',
                                    'src/runner/worker_event_handlers.py', 'src/runner/worker_operation_start.py'))
    assert 'self.operation_progress.setRange(0, 100)' in source
    assert 'self.operation_progress.setValue(percent)' in source
    assert '(completed * 100 // total)' not in source
    assert 'PACKAGING_PROGRESS=' in source
    assert 'self.operation_progress.setTextVisible(False)' in source
    assert 'self.operation_progress.setVisible(False)' in source
    assert 'Başarısız aşama' in source
    assert 'self.progress_status.setText' in source
