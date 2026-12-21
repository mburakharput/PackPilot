"""Every fixed expert substep has a three-state description, with event-bound UI state."""
from pathlib import Path

from workflow_substep_journal import (
    ACTIVITIES, ROUTES, SUBSTEP_FOOTER_TEXT, SubstepLedger,
    current_substep_footer, substep_footer_message,
)


def test_all_26_fixed_rows_have_three_distinct_explanations():
    assert len(ROUTES) == 8
    assert sum(len(rows) for rows in ACTIVITIES.values()) == 26
    assert set(SUBSTEP_FOOTER_TEXT) == set(ROUTES)
    for route in ROUTES:
        assert set(SUBSTEP_FOOTER_TEXT[route]) == dict(ACTIVITIES[route]).keys()
        for key, title in ACTIVITIES[route]:
            expected = SUBSTEP_FOOTER_TEXT[route][key]
            assert len(expected) == 3 and len(set(expected)) == 3
            for status, description in zip(('Bekliyor', 'Çalışıyor', 'Tamamlandı'), expected):
                row = {'key': key, 'title': title, 'status': status, 'detail': ''}
                assert substep_footer_message(route, row) == description


def test_active_real_worker_event_changes_footer_without_changing_fixed_labels():
    ledger = SubstepLedger()
    for route in ROUTES:
        key, title = ACTIVITIES[route][0]
        fixed = tuple(ACTIVITIES[route])
        rows = ledger.rows(route)
        # Pending user decisions on the publication route are displayed as pending.
        if route not in ('expert-release', 'expert-sign'):
            assert current_substep_footer(ledger, route, rows) == SUBSTEP_FOOTER_TEXT[route][key][0]
        ledger.set(route, key, 'Çalışıyor')
        assert current_substep_footer(ledger, route, ledger.rows(route)) == SUBSTEP_FOOTER_TEXT[route][key][1]
        ledger.set(route, key, 'Tamamlandı')
        assert ACTIVITIES[route] == fixed


def test_last_verified_work_remains_visible_after_completion():
    ledger = SubstepLedger()
    for route in ROUTES:
        for key, title in ACTIVITIES[route]:
            ledger.set(route, key, 'Çalışıyor')
            ledger.set(route, key, 'Tamamlandı')
        final_key = ACTIVITIES[route][-1][0]
        assert current_substep_footer(ledger, route, ledger.rows(route)) == SUBSTEP_FOOTER_TEXT[route][final_key][2]


def test_failed_or_stopped_jobs_never_get_success_footers():
    ledger = SubstepLedger()
    ledger.set('expert-sign', 'sign', 'Başarısız', 'İmza doğrulanamadı')
    assert current_substep_footer(ledger, 'expert-sign', ledger.rows('expert-sign')) == 'İmza doğrulanamadı'
    ledger.set('expert-sign', 'sign', 'Durduruldu', 'İşlem iptal edildi')
    assert current_substep_footer(ledger, 'expert-sign', ledger.rows('expert-sign')) == 'İşlem iptal edildi'


def test_waiting_for_publish_approval_has_an_explicit_footer():
    ledger = SubstepLedger()
    ledger.set('expert-release', 'approval', 'İşlem bekleniyor', 'Yayın izni gerekiyor')
    assert current_substep_footer(ledger, 'expert-release', ledger.rows('expert-release')) == 'Yayın izni gerekiyor'


def test_renderer_writes_only_dynamic_footer_not_fixed_row_title():
    source = (Path(__file__).resolve().parents[1] / 'src/publishing/workflow_substep_journal.py').read_text('utf-8')
    assert 'host.progress_phase_title.setText(message)' in source
    assert "widget.setText(item['title'])" in source
    assert 'current_substep_footer(ledger, route, rows)' in source
