"""r411: visiting pages is not an operation; numbered rows have one prefix."""
from pathlib import Path
from workflow_substep_journal import SubstepLedger, ACTIVITIES, source_activity_rows

ROOT = Path(__file__).resolve().parents[1]


def test_expert_navigation_keeps_journal_closed_without_preview_stages():
    source = (ROOT / "packpilot_core/ui/expert_source_mixin.py").read_text(encoding="utf-8")
    nav = source.split("def _open_expert_stage(", 1) if "def _open_expert_stage(" in source else None
    assert "self._journal_open = False" in source
    assert "display_expert_substeps(self, route)" not in source
    assert "self._update_compact_journal()" in source


def test_stage_title_is_not_prefixed_with_its_painted_number():
    source = (ROOT / "src/publishing/workflow_substep_journal.py").read_text(encoding="utf-8")
    assert "widget.setText(item['title'])" in source
    assert "widget.setProperty('stageTitle', item['title'])" in source
    assert "widget.setText(f'{index + 1:02d}" not in source
    painter = (ROOT / "src/ui/stage_status_label.py").read_text(encoding="utf-8")
    assert "f'{number:02d}'" in painter


def test_empty_ledger_does_not_count_as_running():
    ledger = SubstepLedger()
    assert not ledger.events
    for route in ACTIVITIES:
        assert all(row['status'] in ('Bekliyor', 'İşlem bekleniyor') for row in ledger.rows(route))
    source = (ROOT / "src/publishing/workflow_substep_journal.py").read_text(encoding="utf-8")
    assert "if not any(event_route == route for event_route, _ in ledger.events)" in source


def test_worker_still_opens_journal_on_actual_start():
    source = (ROOT / "src/runner/worker_operation_start.py").read_text(encoding="utf-8")
    assert "self._journal_open = True" in source
    source = (ROOT / "src/runner/worker_event_handlers.py").read_text(encoding="utf-8")
    assert "display_expert_substeps(self, r)" in source


def test_source_specific_steps_do_not_claim_same_tasks():
    ledger = SubstepLedger()
    plan = ledger.rows('expert-source')
    github = source_activity_rows(plan, 'github')
    local = source_activity_rows(plan, 'computer')
    assert len(github) == len(local) == 3
    assert github[0]['title'] != local[0]['title']
    assert 'commit' in github[1]['title'] and 'SHA-256' in local[1]['title']
    assert 'depo' in github[2]['title'].lower() and 'Yerel' in local[2]['title']
    assert source_activity_rows(plan, 'unknown') == []
    assert all(r['status'] == 'Bekliyor' for r in github + local)

def test_source_rendering_requires_source_bound_events_not_other_stage_history():
    source = (ROOT / 'src/publishing/workflow_substep_journal.py').read_text(encoding='utf-8')
    assert 'any(event_route == route for event_route, _ in ledger.events)' in source
    assert 'rows = source_activity_rows(rows, context[1])' in source
    ledger = SubstepLedger()
    ledger.set('expert-test', 'run', 'Çalışıyor')
    assert not any(route == 'expert-source' for route, _ in ledger.events)
