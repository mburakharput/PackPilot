"""Automatic mode displays one active stage and at most five live substeps."""
from pathlib import Path

from automatic_active_stage_journal import (
    MAX_VISIBLE_SUBSTEPS, choose_event_route, compact_snapshot, initial_route,
)
from workflow_substep_journal import SubstepLedger, ROUTES, observe_all_stage_events


def test_each_of_eight_routes_has_only_its_own_rows():
    ledger = SubstepLedger()
    ledger.set('expert-source', 'inspect', 'Tamamlandı')
    for index, route in enumerate(ROUTES, 1):
        view = compact_snapshot(ledger, route)
        assert view['stage_number'] == index
        assert 1 <= len(view['rows']) <= 5
        assert all(row['key'] in dict(__import__('workflow_substep_journal').ACTIVITIES[route])
                   for row in view['rows'])
    assert compact_snapshot(ledger, 'expert-test')['rows'][0]['status'] == 'Bekliyor'


def test_release_five_rows_and_pending_decisions_do_not_approve_publication():
    ledger = SubstepLedger()
    view = compact_snapshot(ledger, 'expert-release')
    assert len(view['rows']) == MAX_VISIBLE_SUBSTEPS
    assert [row['status'] for row in view['rows']] == ['Bekliyor'] * 5
    ledger.set('expert-release', 'mode', 'İşlem bekleniyor', 'İlk yayın/güncelleme')
    view = compact_snapshot(ledger, 'expert-release')
    assert view['rows'][2]['status'] == 'İşlem bekleniyor'
    assert view['rows'][3]['status'] == 'Bekliyor'


def test_upload_only_highlights_the_draft_in_both_journals():
    ledger = SubstepLedger()
    route = 'expert-release'
    for event in ('EXPERT_RELEASE_STAGE=draft:1', 'EXPERT_RELEASE_STAGE=draft:2',
                  'EXPERT_RELEASE_CHECK=target', 'EXPERT_RELEASE_STAGE=draft:3',
                  'EXPERT_RELEASE_STAGE=draft:4'):
        observe_all_stage_events(ledger, event)
    expected = ['Tamamlandı', 'Çalışıyor', 'Bekliyor', 'Bekliyor', 'Bekliyor']
    assert [r['status'] for r in ledger.rows(route)] == expected
    assert [r['status'] for r in compact_snapshot(ledger, route)['rows']] == expected
    observe_all_stage_events(ledger, 'UNIVERSAL_RELEASE_VERIFIED={"draft":true,"verified":true}')
    assert [r['status'] for r in ledger.rows(route)] == [
        'Tamamlandı', 'Tamamlandı', 'Bekliyor', 'Bekliyor', 'Bekliyor']


def test_key_already_exists_is_not_shown_as_key_generation():
    ledger = SubstepLedger()
    assert len(compact_snapshot(ledger, 'expert-sign', key_ready=True)['rows']) == 2
    assert len(compact_snapshot(ledger, 'expert-sign', key_ready=False)['rows']) == 3
    ledger.set('expert-sign', 'key', 'Başarısız', 'Anahtar doğrulanamadı')
    assert len(compact_snapshot(ledger, 'expert-sign', key_ready=True)['rows']) == 3


def test_worker_events_change_only_active_stage_and_keep_history():
    ledger = SubstepLedger()
    route = initial_route('Kaynakları hazırla')
    assert route == 'expert-source'
    for line, expected in (
        ('PROJECT_TECHNOLOGY={"label":"Python"}', 'expert-config'),
        ('PROJECT_TESTS_STARTED=1', 'expert-test'),
        ('PROJECT_TESTS_PASSED=1', 'expert-test'),
        ('BUILD_STARTED=1', 'expert-build'),
        ('FINAL_OUTPUT_VERIFIED=1', 'expert-package'),
        ('SIGNING_STAGE=signing', 'expert-sign'),
        ('UZMAN_IMZA_DOGRULANDI=1', 'expert-sign'),
        ('CANDIDATE_DRAFT_VERIFIED=1', 'expert-release'),
    ):
        route = choose_event_route(route, observe_all_stage_events(ledger, line))
        assert route == expected
    assert compact_snapshot(ledger, route)['stage_number'] == 8
    assert ledger.events[('expert-test', 'run')][0] == 'Tamamlandı'
    assert ledger.events[('expert-sign', 'verify')][0] == 'Tamamlandı'


def test_new_operation_focus_and_github_local_sources():
    assert initial_route('Derle ve doğrula') == 'expert-build'
    assert initial_route('İmzala') == 'expert-sign'
    assert initial_route('GitHub taslağı') == 'expert-release'
    assert initial_route('Yerel kaynağı seç') == 'expert-source'
    assert initial_route('X', pending={'phase': 'test'}) == 'expert-test'
    assert choose_event_route('expert-build', ()) == 'expert-build'
    assert choose_event_route('expert-build', ('expert-build', 'expert-package')) == 'expert-package'


def test_real_desktop_integration_uses_shared_ledger_and_five_row_view():
    root = Path(__file__).resolve().parents[1]
    worker = (root / 'src/runner/worker_event_handlers.py').read_text(encoding='utf-8')
    main = (root / 'packpilot_core/ui/journal_progress_mixin.py').read_text(encoding='utf-8')
    starter = (root / 'src/runner/worker_operation_start.py').read_text(encoding='utf-8')
    assert 'record_automatic_event(self, message)' in worker
    assert 'compact_snapshot(' in main
    assert 'begin_automatic_session(self, description, operation.kind' in starter
    assert 'self._automatic_journal_focus = focused' in main
