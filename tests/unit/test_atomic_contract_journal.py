"""A contract with multiple outputs cannot look completed early."""
import pytest
from build_contracts import resolve_contract, DELIVERABLES
from contract_workflow_executor import prepare_workflow, execute_workflow
from workflow_substep_journal import SubstepLedger, observe_contract_stage_event


def _plan():
    return prepare_workflow(resolve_contract(
        'full_patch', {'full': True, 'delta': True, 'patch_exe': False},
        app_id='tr.example.app', base_version='1.0.0', target_version='1.0.1'))


def test_multifamily_only_completes_after_final_handoff(tmp_path):
    ledger, snapshots = SubstepLedger(), []
    def producer(contract, family):
        result = {}
        for role in DELIVERABLES[family]:
            file = tmp_path / (role + '.bin')
            file.write_bytes(role.encode())
            result[role] = file
        return result
    def callback(event):
        observe_contract_stage_event(ledger, event)
        snapshots.append((event['stage'], event['family'],
                          ledger.events.get(('expert-build','run'), ('Bekliyor',))[0]))
    execute_workflow(_plan(), producers={f: lambda c, f=f: producer(c, f) for f in ('full','delta')},
                     verifiers={f: lambda c, paths: True for f in ('full','delta')}, on_stage=callback)
    assert snapshots[-1] == ('local-handoff', None, 'Çalışıyor')
    assert all(state != 'Tamamlandı' for _, _, state in snapshots)
    assert ('expert-build', 'receipt') not in ledger.events
    assert not any(route in ('expert-release', 'expert-sign') for route, _ in ledger.events)


def test_second_family_failure_cannot_leave_success(tmp_path):
    ledger = SubstepLedger()
    def producer(c, family):
        result = {}
        for role in DELIVERABLES[family]:
            file = tmp_path / (role + '.bin')
            file.write_bytes(role.encode())
            result[role] = file
        return result
    def second_family_verifier(c, paths):
        return False
    with pytest.raises(ValueError):
        execute_workflow(_plan(), producers={f: lambda c, f=f: producer(c, f) for f in ('full','delta')},
                         verifiers={'full': lambda c,p: True, 'delta': second_family_verifier},
                         on_stage=lambda e: observe_contract_stage_event(ledger, e))
    assert ledger.events[('expert-build', 'run')][0] == 'Başarısız'
    assert ('expert-build', 'output') not in ledger.events
    assert ('expert-build', 'receipt') not in ledger.events


def test_family_scoped_handoff_cannot_complete():
    ledger = SubstepLedger()
    assert observe_contract_stage_event(ledger, {'stage':'local-handoff','family':'delta','result':'success'}) == ()
    assert ledger.events == {}


def test_queue_commit_required_to_show_success():
    ledger = SubstepLedger()
    assert observe_contract_stage_event(ledger, {'stage':'local-handoff','family':None,'result':'success'}) == ('expert-build',)
    assert ledger.events[('expert-build','run')][0] == 'Çalışıyor'
    assert observe_contract_stage_event(ledger, {'stage':'queue-committed','family':None,'result':'success'}) == ('expert-build',)
    assert ledger.events[('expert-build','run')][0] == 'Tamamlandı'
    assert ledger.events[('expert-build','receipt')][0] == 'Tamamlandı'


def test_failed_queue_receipt_is_not_a_completed_build(tmp_path, monkeypatch):
    from common_operation_queue import OperationQueue
    from contract_queue_bridge import enqueue_contract, execute_queued_contract
    import contract_queue_bridge
    contract = resolve_contract('delta', {'full': True, 'delta': True, 'patch_exe': False},
                                app_id='tr.example.app', base_version='1.0.0', target_version='1.0.1')
    q = OperationQueue(tmp_path / 'queue.json')
    job_id = enqueue_contract(q, contract)
    ledger = SubstepLedger()
    def producer(_):
        result = {}
        for role in DELIVERABLES['delta']:
            path = tmp_path / (role+'.bin')
            path.write_bytes(role.encode())
            result[role] = path
        return result
    def deny_disk_write(*args, **kwargs):
        raise OSError('simulated receipt disk failure')
    monkeypatch.setattr(contract_queue_bridge, '_write_atomic', deny_disk_write)
    with pytest.raises(OSError):
        execute_queued_contract(q, tmp_path / 'receipts',
                                producers={'delta':producer}, verifiers={'delta':lambda *_:True},
                                on_stage=lambda event: observe_contract_stage_event(ledger,event))
    assert ledger.events[('expert-build','run')][0] != 'Tamamlandı'
    assert ('expert-build','receipt') not in ledger.events
    assert not any(event['id']==job_id and event['status']=='completed' for event in q.list())
