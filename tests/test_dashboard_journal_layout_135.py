"""Regression contracts for the unchanged compact journal footprint and refreshed home headings."""
from pathlib import Path

BASE = Path(__file__).resolve().parents[1]
MAIN = (BASE / 'main.py').read_text(encoding='utf-8')
HOME = (BASE / 'home_dashboard.py').read_text(encoding='utf-8')
ROW = (BASE / 'stage_status_label.py').read_text(encoding='utf-8')


def test_journal_dimensions_remain_fixed_when_stage_count_changes():
    assert 'self.journal_stage_scroll.setFixedHeight(118)' in MAIN
    assert 'min(202, max(140' in MAIN
    assert 'line.setFixedHeight(22)' in MAIN


def test_journal_columns_are_independent():
    assert "row.setProperty('stageNumber', stage['number'])" in MAIN
    assert "row.setProperty('stageTitle', title)" in MAIN
    assert 'super().paintEvent(event)' not in ROW.split('class StageStatusLabel', 1)[1]
    for token in ('name_x = 68', 'icon_x = 47', 'status_width = 114',
                  'metrics.elidedText', 'stageNumber', 'stageTitle'):
        assert token in ROW


def test_dashboard_headings_share_one_style():
    for heading in ('Çalışma özeti', 'Otomatik Mod', 'Uzman Modu', 'Projeler',
                    'Hızlı İşlemler', 'Son Çalışmalar', 'Son İşlem Özeti', 'Oluşturulan Paketler'):
        assert heading in HOME
    assert "section.setObjectName('dashboardSection')" in HOME
    assert 'QGroupBox#dashboardSection::title' in (Path(__file__).resolve().parents[1] / 'theme_stylesheet.py').read_text(encoding='utf-8')
