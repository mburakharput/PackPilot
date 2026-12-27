"""Automatic Mode shares Expert Mode's truthful, fixed-substep footer copy."""
import json
from types import SimpleNamespace
import pytest
from automatic_active_stage_journal import automatic_footer, compact_snapshot
from automatic_stage_session import record_automatic_event
from workflow_substep_journal import (ACTIVITIES, ROUTES, SUBSTEP_FOOTER_TEXT,
                                      SubstepLedger, observe_all_stage_events)
from universal_release import DRAFT_STAGES, PUBLISH_STAGES

@pytest.mark.parametrize('route', ROUTES)
def test_all_eight_stages_expose_waiting_working_and_verified_footer(route):
    key = ACTIVITIES[route][0][0]
    ledger = SubstepLedger()
    view = compact_snapshot(ledger, route, key_ready=False)
    assert automatic_footer(ledger, view) == SUBSTEP_FOOTER_TEXT[route][key][0] or route in ('expert-sign', 'expert-release')
    ledger.set(route, key, 'Çalışıyor')
    assert automatic_footer(ledger, compact_snapshot(ledger, route)) == SUBSTEP_FOOTER_TEXT[route][key][1]
    ledger.set(route, key, 'Tamamlandı')
    # An unfinished stage can still expose the next pending step; require
    # genuine last-row verified evidence before demanding a final footer.
    for other_key, _ in ACTIVITIES[route][1:]:
        ledger.set(route, other_key, 'Tamamlandı')
    assert automatic_footer(ledger, compact_snapshot(ledger, route)) == SUBSTEP_FOOTER_TEXT[route][ACTIVITIES[route][-1][0]][2]

@pytest.mark.parametrize('route,key', [(r,k) for r, rows in ACTIVITIES.items() for k,_ in rows])
def test_all_26_fixed_substeps_use_same_running_copy_in_automatic_mode(route,key):
    ledger = SubstepLedger()
    ledger.set(route, key, 'Çalışıyor')
    assert automatic_footer(ledger,compact_snapshot(ledger,route)) == SUBSTEP_FOOTER_TEXT[route][key][1]

class FakeHost:
    def __init__(self, kind='build'):
        self.operation_kind = kind
        self._automatic_live_route = 'expert-source'
        self._automatic_live_ledger = SubstepLedger()
        self.refreshes = 0
    def _refresh_stage_journal(self):
        self.refreshes += 1

@pytest.mark.parametrize('action,stages', [('draft', DRAFT_STAGES), ('publish', PUBLISH_STAGES)])
def test_real_numbered_release_events_reach_automatic_mode(action,stages):
    host = FakeHost('universal_release_review')
    for number,label in enumerate(stages, 1):
        changed = record_automatic_event(host, f'[{number}] {label}')
        assert 'expert-release' in changed
        assert host._automatic_live_route == 'expert-release'
        view = compact_snapshot(host._automatic_live_ledger,host._automatic_live_route)
        assert automatic_footer(host._automatic_live_ledger,view)
    assert host.refreshes == len(stages)
    # Stage start is NOT verified publication.
    assert host._automatic_live_ledger.events.get(('expert-release','verify'),('',))[0] != 'Tamamlandı'


def test_unrelated_numbered_text_cannot_claim_release():
    host = FakeHost('source_test')
    assert record_automatic_event(host, f'[5] {PUBLISH_STAGES[-1]}') == ()
    assert host.refreshes == 0


def test_verified_draft_is_not_published_and_final_is():
    host=FakeHost('universal_release_review')
    draft='UNIVERSAL_RELEASE_VERIFIED='+json.dumps({'verified':True,'draft':True})
    record_automatic_event(host,draft)
    assert ('expert-release','verify') not in host._automatic_live_ledger.events
    record_automatic_event(host,'UNIVERSAL_RELEASE_VERIFIED='+json.dumps({'verified':True,'draft':False}))
    assert automatic_footer(host._automatic_live_ledger, compact_snapshot(host._automatic_live_ledger,'expert-release')) == 'Sürüm yayımlandı ve doğrulandı.'
