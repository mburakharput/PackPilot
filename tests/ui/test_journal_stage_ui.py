"""Journal timeline and result state must remain discoverable alongside raw logs."""
from tests.helpers.paths import contract_anchor
from ui_contract_sources import read_window_sources
from ui_contract_sources import read_ui_contract

from pathlib import Path
from operation_result_summary import stage_summary

SOURCE = read_window_sources(contract_anchor(__file__)) + '\n' + (Path(__file__).resolve().parents[2] / 'src/ui/operation_journal_setup.py').read_text(encoding='utf-8')

def test_journal_shows_state_rows_without_requiring_detail_expansion():
    assert "self.journal_stage_panel = QFrame(journal)" in SOURCE
    assert "self.journal_stage_rows.append(line)" in SOURCE
    assert "self.journal_stage_scroll.setVisible(compact and not report_open)" in SOURCE
    assert "row.setProperty('stageStatus', state)" in SOURCE
    assert "self._set_journal_stage_percent(row, state, stage['number'])" in SOURCE
    assert "journal_layout.addWidget(self.log)" in SOURCE

def test_final_package_verification_has_distinct_title():
    plan = ['Kaynakları hazırla', 'Proje türünü tanı', 'Testleri çalıştır',
            'Paket oluştur', 'Paketi doğrula']
    messages = [f'[{i}] {name}' for i, name in enumerate(plan[:3], 1)]
    stages = stage_summary(messages, 1, plan)
    assert [s['status'] for s in stages] == ['Tamamlandı', 'Tamamlandı', 'Başarısız', 'Başlamadı · önceki aşama başarısız', 'Başlamadı · önceki aşama başarısız']
    assert stages[3]['title'] == 'Uygulamayı ve paketi hazırla'
    assert stages[4]['title'] == 'Paket bütünlüğünü ve kanıtları doğrula'
