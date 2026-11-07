"""Avoid duplicate top navigation; preserve informative operation status."""
from pathlib import Path
SOURCE=(Path(__file__).resolve().parents[1]/'main.py').read_text(encoding='utf-8')

def test_duplicate_quick_buttons_removed():
    for name in ('quick_source','quick_build','quick_evidence','quick_grid'):
        assert f'self.{name}' not in SOURCE

def test_status_still_tracks_worker():
    assert "self.quick_status.setText('● İşlem sürüyor')" in SOURCE
    assert "self.quick_status.setText('● Başarılı' if result == 0 else '● Durduruldu' if result == 130 else '● Hata')" in SOURCE
    assert 'progress_heading.addWidget(self.operation_progress, 0, Qt.AlignRight)' in SOURCE
