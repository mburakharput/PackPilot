"""R88: result stays within journal, never replaces automatic home."""
from ui_contract_sources import WINDOW_MIXINS
from pathlib import Path
from operation_result_summary import stage_summary

SOURCE = "\n".join(
    (Path(__file__).resolve().parents[1] / filename).read_text(encoding="utf-8-sig")
    for filename in ('main.py', *WINDOW_MIXINS, 'src/ui/operation_journal_setup.py', 'src/runner/worker_event_handlers.py')
)
WORKER = (Path(__file__).resolve().parents[1] / 'src/runner/worker_event_handlers.py').read_text('utf-8')

def test_inline_report_and_context():
    assert "self.journal_report_view = QPlainTextEdit(journal)" in SOURCE
    assert "self.journal_report_button = QPushButton('İşlem Raporu')" in SOURCE
    assert "self.journal_save_report = QPushButton('Raporu Kaydet')" in SOURCE
    assert "self.journal_save_report.setVisible(report_open)" in SOURCE
    assert "self.stage_stack.setCurrentWidget(self.result_panel)" not in WORKER.split('def _finished(self, result):', 1)[1].split('def _set_operation_controls(',1)[0]

def test_failed_stages_not_called_skipped():
    plan = ['Kaynakları hazırla', 'Testleri çalıştır', 'Paket oluştur']
    states = stage_summary(['[1] Kaynakları hazırla','[2] Testleri çalıştır'], 1, plan)
    assert [row['status'] for row in states] == ['Tamamlandı','Başarısız','Başlamadı · önceki aşama başarısız']

def test_cancelled_stages_differ_from_skipped():
    plan = ['Kaynakları hazırla', 'Testleri çalıştır', 'Paket oluştur']
    states = stage_summary(['[1] Kaynakları hazırla','[2] Testleri çalıştır'], 130, plan)
    assert states[-1]['status'] == 'Başlamadı · işlem durduruldu'
