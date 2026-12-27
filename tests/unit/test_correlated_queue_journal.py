"""Correlated queue events must not complete a newer job from stale callbacks."""
from workflow_substep_journal import SubstepLedger, observe_contract_stage_event


def send(ledger, job, stage, result='running', family=None):
    return observe_contract_stage_event(ledger, {
        'stage': stage, 'family': family, 'result': result, 'job_id': job,
    })


def test_old_job_success_cannot_complete_new_job():
    ledger = SubstepLedger()
    first, second = 'a' * 32, 'b' * 32
    assert send(ledger, first, 'queue-started') == ('expert-build',)
    send(ledger, first, 'queue-failed', 'failed')
    assert ledger.events[('expert-build', 'run')][0] == 'Başarısız'
    send(ledger, second, 'queue-started')
    assert ledger.events[('expert-build', 'run')][0] == 'Çalışıyor'
    assert send(ledger, first, 'queue-committed', 'success') == ()
    assert ledger.events[('expert-build', 'run')][0] == 'Çalışıyor'
    send(ledger, second, 'queue-committed', 'success')
    assert ledger.events[('expert-build', 'run')][0] == 'Tamamlandı'


def test_uncorrelated_and_malformed_events_cannot_override_correlated_job():
    ledger = SubstepLedger()
    send(ledger, 'a'*32, 'queue-started')
    assert observe_contract_stage_event(ledger, {
        'stage': 'queue-committed', 'family': None, 'result': 'success'}) == ()
    assert send(ledger, '../unsafe', 'queue-committed', 'success') == ()
    assert ledger.events[('expert-build', 'run')][0] == 'Çalışıyor'


def test_reuse_only_queue_can_finish_after_correlated_start():
    ledger = SubstepLedger()
    job = 'c'*32
    send(ledger, job, 'queue-started')
    # A cache hit still needs durable queue handoff before UI success.
    assert send(ledger, job, 'verified-reuse', 'success') == ()
    assert ledger.events[('expert-build', 'run')][0] == 'Çalışıyor'
    send(ledger, job, 'queue-committed', 'success')
    assert ledger.events[('expert-build', 'run')][0] == 'Tamamlandı'
