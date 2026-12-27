"""Contract checks for compact auto-follow and independently verified build output."""
from tests.helpers.paths import contract_anchor
from ui_contract_sources import read_window_sources
from pathlib import Path
from operation_result_summary import stage_summary, automatic_result_text

ROOT = Path(__file__).resolve().parents[2]
MAIN = read_window_sources(contract_anchor(__file__)) + '\n' + (Path(__file__).resolve().parents[2] / 'src/ui/operation_journal_setup.py').read_text(encoding='utf-8')
SHA = 'a' * 64
PLAN = ['Kaynakları hazırla', 'Proje türünü tanı', 'Testleri çalıştır',
        'Windows EXE oluşturuluyor', 'Paket bütünlüğünü ve kanıtları doğrula']
LOG = [f'[{i}] {label}' for i, label in enumerate(PLAN[:4], 1)]


def test_output_hash_ends_fifth_stage_but_not_publication():
    observed = stage_summary(LOG + [f'FINAL_OUTPUT_VERIFIED={{"artifact":"Setup.exe","sha256":"{SHA}"}}'], 0, PLAN)
    assert len(observed) == 5
    assert all(s['status'] == 'Tamamlandı' for s in observed)
    assert observed[4]['title'] == PLAN[4]


def test_bad_hash_or_failure_does_not_complete_verification():
    for output in ('{"artifact":"Setup.exe","sha256":"bad"}', 'not json'):
        stages = stage_summary(LOG + ['FINAL_OUTPUT_VERIFIED=' + output], 0, PLAN)
        assert stages[4]['status'] == 'Atlandı'
    stages = stage_summary(LOG + [f'FINAL_OUTPUT_VERIFIED={{"artifact":"Setup.exe","sha256":"{SHA}"}}'], 1, PLAN)
    assert stages[4]['status'] == 'Başlamadı · önceki aşama başarısız'


def test_stage_scroll_follows_current_operation_in_fixed_viewport():
    assert 'stage_viewport_height(len(stages))' in MAIN
    assert 'self.journal_stage_scroll.setWidget(self.journal_stage_panel)' in MAIN
    assert 'self.journal_stage_scroll.ensureWidgetVisible(self.journal_stage_rows[current]' in MAIN
    assert 'visible_stages = stages[start:start + 2]' not in MAIN
    assert 'progress_column.addLayout(self._journal_progress_heading)' in MAIN
    assert 'progress_heading.addWidget(self.operation_progress)' in MAIN
    assert 'progress_title_row.addWidget(self.progress_status, 0, Qt.AlignRight)' in MAIN


def test_signed_release_not_implied_by_verified_exe():
    text = automatic_result_text(
        application='Pilotage', version='1.2.4', operation='Kurulum dosyası oluştur',
        exit_code=0, messages=LOG + [f'FINAL_OUTPUT_VERIFIED={{"artifact":"Setup.exe","sha256":"{SHA}"}}'],
        artifact='Setup.exe', release_readiness={'ready_for_approval': False, 'checks': [
            {'label': 'Windows kurulum testi', 'status': 'missing'},
            {'label': 'İmza', 'status': 'missing'}]})
    assert 'Yayın durumu: Hazır değil' in text
    assert 'Eksik doğrulamalar: Windows kurulum testi, İmza' in text
