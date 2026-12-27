import json
from datetime import datetime, timedelta, timezone

from automatic_audit_review import AutomaticAuditTrail
from workflow_substep_journal import SubstepLedger, ROUTES, ACTIVITIES


def test_disabled_creates_no_records(tmp_path):
    trail = AutomaticAuditTrail(storage_path=tmp_path / 'audit.jsonl')
    ledger = SubstepLedger()
    ledger.set('expert-test', 'run', 'Çalışıyor')
    assert trail.observe(ledger, ('expert-test',)) == 0
    assert not trail.records
    assert not trail.storage_path.exists()


def test_events_are_persisted_and_reloaded_without_freeform_details(tmp_path):
    path = tmp_path / 'audit.jsonl'
    trail = AutomaticAuditTrail(storage_path=path)
    trail.start(True)
    ledger = SubstepLedger()
    ledger.set('expert-test', 'run', 'Çalışıyor', detail='C:/private/.aws/credentials')
    assert trail.observe(ledger, ('expert-test',)) == 1
    ledger.set('expert-test', 'run', 'Tamamlandı')
    assert trail.observe(ledger, ('expert-test',)) == 1
    raw = path.read_text(encoding='utf-8')
    assert '.aws' not in raw and 'credentials' not in raw
    previous_id = trail.records[0]['operation_id']
    loaded = AutomaticAuditTrail(storage_path=path)
    assert len(loaded.view('expert-test')) == 2
    assert loaded.records[0]['operation_id'] == previous_id
    assert loaded.records[0]['rows'][0]['status'] == 'Çalışıyor'


def test_disabled_start_preserves_prior_history_and_new_run_is_correlated(tmp_path):
    path = tmp_path / 'audit.jsonl'
    trail = AutomaticAuditTrail(storage_path=path)
    trail.start(True)
    ledger = SubstepLedger()
    ledger.set('expert-test', 'run', 'Çalışıyor')
    trail.observe(ledger, ('expert-test',))
    first_id = trail.records[0]['operation_id']
    trail.start(False)
    assert trail.records
    assert trail.observe(ledger, ('expert-test',)) == 0
    trail.start(True)
    ledger.set('expert-test', 'run', 'Tamamlandı')
    trail.observe(ledger, ('expert-test',))
    assert trail.records[-1]['operation_id'] != first_id


def test_all_eight_routes_record_only_real_events(tmp_path):
    trail = AutomaticAuditTrail(storage_path=tmp_path / 'audit.jsonl')
    trail.start(True)
    ledger = SubstepLedger()
    for route in ROUTES:
        key = ACTIVITIES[route][0][0]
        ledger.set(route, key, 'Çalışıyor')
        assert trail.observe(ledger, (route,)) == 1
    assert len(trail.view()) == 8
    assert {r['route'] for r in trail.view()} == set(ROUTES)


def test_bounded_memory_does_not_silently_lose_persistent_events(tmp_path):
    path = tmp_path / 'audit.jsonl'
    trail = AutomaticAuditTrail(max_records=2, storage_path=path)
    trail.start(True)
    ledger = SubstepLedger()
    ledger.set('expert-test', 'run', 'Çalışıyor')
    trail.observe(ledger, ('expert-test',))
    ledger.set('expert-test', 'run', 'Tamamlandı')
    trail.observe(ledger, ('expert-test',))
    ledger.set('expert-build', 'run', 'Çalışıyor')
    trail.observe(ledger, ('expert-build',))
    assert len(trail.records) == 2
    assert len(path.read_text(encoding='utf-8').splitlines()) == 3
    assert len(AutomaticAuditTrail(max_records=10, storage_path=path).records) == 3


def test_retention_cleanup_and_jsonl_export_are_available(tmp_path):
    path = tmp_path / 'audit.jsonl'
    old = {'schema': 1, 'operation_id': 'old',
           'time': (datetime.now(timezone.utc)-timedelta(days=100)).isoformat(),
           'route': 'expert-test', 'stage': 'Test', 'active': 'run',
           'rows': [{'key': 'run', 'title': 'Run', 'status': 'Tamamlandı'}]}
    path.write_text(json.dumps(old) + '\n', encoding='utf-8')
    trail = AutomaticAuditTrail(storage_path=path)
    assert not trail.records
    trail.start(True)
    ledger = SubstepLedger()
    ledger.set('expert-test', 'run', 'Çalışıyor')
    trail.observe(ledger, ('expert-test',))
    exported = trail.export(tmp_path / 'export.jsonl')
    assert exported.exists()
    assert len(exported.read_text(encoding='utf-8').splitlines()) == 1
    assert trail.clean() == 1
