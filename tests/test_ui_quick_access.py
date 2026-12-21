"""Avoid duplicate top navigation; preserve informative operation status."""
from pathlib import Path
SOURCE=(Path(__file__).resolve().parents[1]/'main.py').read_text(encoding='utf-8')

def test_duplicate_quick_buttons_removed():
    for name in ('quick_source','quick_build','quick_evidence','quick_grid'):
        assert f'self.{name}' not in SOURCE

def test_status_still_tracks_worker():
    launch = (Path(__file__).resolve().parents[1] / 'src/runner/worker_operation_start.py').read_text(encoding='utf-8')
    assert "self.quick_status.setText('● İşlem sürüyor')" in launch
    events = (Path(__file__).resolve().parents[1] / 'src/runner/worker_event_handlers.py').read_text(encoding='utf-8')
    assert "self.quick_status.setText('● Başarılı' if result == 0 else '● Durduruldu' if result == 130 else '● Hata')" in events
    journal = (Path(__file__).resolve().parents[1] / 'src/ui/operation_journal_setup.py').read_text(encoding='utf-8')
    assert 'progress_heading.addWidget(self.operation_progress)' in journal
