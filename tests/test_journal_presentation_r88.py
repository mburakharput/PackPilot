"""Regression checks for extracted, Qt-independent journal presentation."""
from pathlib import Path
from journal_presentation import stage_percentage_label, stage_summary_line


def test_completed_and_waiting_percentages_remain_explicit():
    assert stage_percentage_label('Tamamlandı', 1, (3, None)) == '%100'
    assert stage_percentage_label('Bekliyor', 2, (3, 42)) == '%0'


def test_running_percent_only_uses_measured_active_stage():
    assert stage_percentage_label('Çalışıyor', 3, (3, 42)) == '%42'
    assert stage_percentage_label('Çalışıyor', 2, (3, 42)) == '—'
    assert stage_percentage_label('Çalışıyor', 3, (3, None)) == '—'


def test_skipped_never_receives_measured_percentage():
    assert stage_percentage_label('Atlandı', 3, (3, 80)) == '—'


def test_failed_stage_uses_actual_progress_only():
    assert stage_percentage_label('Başarısız', 3, (3, 30)) == '%30'
    assert stage_percentage_label('Başarısız', 2, (3, 30)) == '—'


def test_stage_summary_keeps_original_icons_spacing_and_status():
    assert stage_summary_line(4, 'Derleme', 'Çalışıyor') == '◉ 04  Derleme  ·  Çalışıyor'
    assert stage_summary_line(1, 'Kaynak', 'Tamamlandı') == '✓ 01  Kaynak  ·  Tamamlandı'
    assert stage_summary_line(2, 'Test', 'Atlandı') == '— 02  Test  ·  Atlandı'


def test_unknown_stage_status_gets_original_fallback():
    assert stage_summary_line(5, 'Son kontrol', 'Bilinmiyor') == '○ 05  Son kontrol  ·  Bilinmiyor'


def test_new_module_keeps_qt_outside_and_main_window_contract_unchanged():
    root = Path(__file__).resolve().parents[1]
    helper = (root / 'src/ui/journal_presentation.py').read_text(encoding='utf-8')
    main = ((root / 'packpilot_core/ui/journal_progress_mixin.py').read_text(encoding='utf-8') + '\n' + (root / 'src/ui/operation_journal_setup.py').read_text(encoding='utf-8'))
    assert 'PySide6' not in helper
    assert 'def _set_journal_stage_percent(self, row, state, number):' in main
    assert 'from journal_presentation import stage_percentage_label' in main
    assert 'from journal_presentation import stage_summary_line' in main
    assert 'stage_viewport_height(len(stages))' in main
