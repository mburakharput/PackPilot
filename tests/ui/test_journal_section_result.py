"""Regression: compact journal identifies its section and its actual outcome."""
from tests.helpers.paths import contract_anchor
from ui_contract_sources import read_window_sources
from pathlib import Path
ROOT = Path(__file__).resolve().parents[2]

def test_section_heading_is_visible_in_compact_mode():
    main = read_window_sources(contract_anchor(__file__))
    assert "self.journal_stage_heading.setVisible(compact and not report_open)" in main
    assert "ANA AŞAMA · {section}" in main
    setup = (ROOT / "src/ui/operation_journal_setup.py").read_text(encoding="utf-8")
    assert "self.journal_stage_heading.setFixedHeight(20)" in setup

def test_running_and_finished_states_are_named_not_generic():
    main = read_window_sources(contract_anchor(__file__))
    # Running work is identified by the active stage and its real progress;
    # the old redundant "{section} devam ediyor…" message was intentionally removed.
    # Check the live wiring rather than matching obsolete presentation copy.
    assert "self.progress_phase_title.setText(active['title'] if active else titles[model.stage])" in main
    assert "row.setAccessibleName(" in main and "{title} · {state}" in main
    assert "self.progress_status.setText(f'%{model.percent()}')" in main
    assert "'Tamamlandı' if result == 0" in main
    assert "'Tamamlanamadı' if result is not None" in main
    worker = (ROOT / "src/runner/worker_event_handlers.py").read_text(encoding="utf-8")
    assert "f'{section} başarıyla tamamlandı'" in worker
    assert "f'{section} başarısız oldu'" in worker
    assert "f'{section} · Kısmen tamamlandı'" in worker

def test_operation_label_does_not_claim_success_from_individual_step():
    source = (ROOT / "src/runner/worker_event_handlers.py").read_text(encoding="utf-8")
    assert "if result == 0" in source
    assert "if result == 2 and self_archive" in source
    assert "if result == 130" in source
