from automatic_audit_review import AutomaticAuditTrail
from workflow_substep_journal import SubstepLedger, ROUTES, ACTIVITIES


def test_disabled_creates_no_records():
    trail = AutomaticAuditTrail()
    ledger = SubstepLedger()
    ledger.set('expert-test', 'run', 'Çalışıyor')
    assert trail.observe(ledger, ('expert-test',)) == 0
    assert not trail.records


def test_live_events_are_chronological_and_not_fabricated():
    trail = AutomaticAuditTrail()
    trail.start(True)
    ledger = SubstepLedger()
    ledger.set('expert-test', 'run', 'Çalışıyor')
    assert trail.observe(ledger, ('expert-test',)) == 1
    assert trail.view()[0]['rows'][0]['status'] == 'Çalışıyor'
    assert trail.observe(ledger, ('expert-test',)) == 0
    ledger.set('expert-test', 'run', 'Tamamlandı')
    assert trail.observe(ledger, ('expert-test',)) == 1
    ledger.set('expert-build', 'run', 'Çalışıyor')
    assert trail.observe(ledger, ('expert-build',)) == 1
    assert [r['stage'] for r in trail.view()] == ['Test', 'Test', 'Derleme']
    assert len(trail.view('expert-source')) == 0
    assert trail.view('expert-test')[-1]['rows'][0]['status'] == 'Tamamlandı'
    assert trail.view('expert-build')[-1]['rows'][0]['status'] == 'Çalışıyor'


def test_all_eight_routes_record_only_real_events():
    trail = AutomaticAuditTrail()
    trail.start(True)
    ledger = SubstepLedger()
    for route in ROUTES:
        key = ACTIVITIES[route][0][0]
        ledger.set(route, key, 'Çalışıyor')
        assert trail.observe(ledger, (route,)) == 1
    assert len(trail.view()) == 8
    assert {r['route'] for r in trail.view()} == set(ROUTES)
    trail.start(False)
    assert not trail.records


def test_bound_and_unknown_routes_are_safe():
    trail = AutomaticAuditTrail(max_records=2)
    trail.start(True)
    ledger = SubstepLedger()
    ledger.set('expert-test', 'run', 'Çalışıyor')
    assert trail.observe(ledger, ('unknown', 'expert-test', 'expert-test')) == 1
    ledger.set('expert-test', 'run', 'Tamamlandı')
    trail.observe(ledger, ('expert-test',))
    ledger.set('expert-build', 'run', 'Çalışıyor')
    assert trail.observe(ledger, ('expert-build',)) == 0
    assert len(trail.records) == 2
