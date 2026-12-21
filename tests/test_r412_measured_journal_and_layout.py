"""Shared journal measurements, responsive rows and details (Qt-independent)."""
from journal_responsive_metrics import (detail_view_height, journal_height,
                                        stage_viewport_height, observed_substep_percent,
                                        measured_substep)
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_all_one_to_five_rows_fit_without_inner_scroll():
    for count in range(1, 6):
        assert stage_viewport_height(count) >= 20 + 22 * count + 4
        assert journal_height(count) >= 105 + stage_viewport_height(count)
    assert stage_viewport_height(6) == stage_viewport_height(5)


def test_detail_view_keeps_same_outer_height():
    assert journal_height(2, detail=True, window_height=900) == journal_height(2)
    assert journal_height(2, detail=True, window_height=480) == journal_height(2)
    assert detail_view_height(journal_height(2, detail=True, window_height=900)) > 52
    assert journal_height(5, detail=True, window_height=480) >= journal_height(5)


def test_valid_counter_has_real_percentage_only():
    assert observed_substep_percent({'phase':'source-copy','completed':5276369,'total':5276369,'unit':'bytes'}) == 99
    assert observed_substep_percent({'phase':'project-tests','completed':6,'total':10,'unit':'tests'}) == 60
    assert observed_substep_percent({'phase':'source-copy','completed':0,'total':10,'unit':'bytes'}) == 0
    assert observed_substep_percent({'phase':'source-copy','completed':11,'total':10,'unit':'bytes'}) is None
    assert observed_substep_percent({'phase':'source-copy','completed':True,'total':10,'unit':'bytes'}) is None
    assert observed_substep_percent({'phase':'source-copy','completed':5,'total':0,'unit':'bytes'}) is None
    assert observed_substep_percent({'phase':'source-copy','completed':5,'total':10,'unit':'seconds'}) is None


def test_only_matching_reported_work_is_attributed():
    assert measured_substep({'phase':'project-tests','completed':3,'total':4,'unit':'tests'}) == ('expert-test','run',75)
    assert measured_substep({'phase':'source-copy','completed':1,'total':2,'unit':'bytes'}) == ('expert-source','inspect',50)
    assert measured_substep({'phase':'technology-build','completed':1,'total':4,'unit':'steps'}) == ('expert-build','run',25)
    assert measured_substep({'phase':'unmapped','completed':1,'total':2,'unit':'steps'}) is None


def test_common_ui_wiring_and_reset():
    main=(ROOT/'packpilot_core/ui/journal_progress_mixin.py').read_text(encoding='utf-8')
    sub=(ROOT/'src/publishing/workflow_substep_journal.py').read_text(encoding='utf-8')
    actions=(ROOT/'src/ui/main_workflow_actions.py').read_text(encoding='utf-8')
    start=(ROOT/'src/runner/worker_operation_start.py').read_text(encoding='utf-8')
    assert 'detail_view_height(journal.height())' in main
    assert 'stage_viewport_height(len(stages))' in main
    assert 'stage_viewport_height(len(rows))' in sub
    assert "widget.setProperty('stageKey', item['key'])" in sub
    assert 'measured_substep(measured)' in actions
    assert 'self._journal_measured_substeps = {}' in start
