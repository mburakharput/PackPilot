"""Actual operation entry points and read-only delivery checks; no live release."""
from threading import Thread
from pathlib import Path
import pytest
from common_job_workspace import create, validate, record, state, invalidate
from job_lock import locked, operation_scope, operation_status
from packpilot_core.managed_lease import assert_held
from packpilot_core.services.job_review import reviewed_job_snapshot
from packpilot_core.services.execution_engine import require_local_evidence
from tests.security.test_portable_distribution_integrity import managed
from generic_job_evidence import finish, verify_delivery


@pytest.mark.parametrize('outer,inner', [('test','sign'),('build','draft'),('draft','publish'),('sign','cleanup')])
def test_unrelated_nested_mutations_rejected(tmp_path,outer,inner):
    job=create(tmp_path/'Jobs','packpilot','1.3.29')
    with locked(job,operation=outer):
        with pytest.raises(ValueError,match='aşamasına'):
            with operation_scope(job,operation=inner): pytest.fail('unrelated stage entered')
        assert operation_status(job)['operation']==outer


def test_gate_requires_matching_active_stage(tmp_path):
    job=create(tmp_path/'Jobs','packpilot','1.3.29')
    with locked(job,operation='test'), pytest.raises(ValueError,match='aşamasına'):
        require_local_evidence(job,'sign')


def test_nested_sign_is_only_active_substage(tmp_path):
    job=create(tmp_path/'Jobs','packpilot','1.3.29'); _,owner=validate(job)
    with locked(job,operation='draft'):
        with operation_scope(job,operation='sign'):
            assert_held(job,owner,operation='sign')
            with pytest.raises(ValueError): assert_held(job,owner,operation='draft')
        assert_held(job,owner,operation='draft')


def test_review_excludes_cooperating_writer_without_mutation_marker(tmp_path):
    job=create(tmp_path/'Jobs','packpilot','1.3.29'); outcomes=[]
    def mutate():
        try:
            with locked(job,operation='build'): outcomes.append('entered')
        except ValueError: outcomes.append('blocked')
    with reviewed_job_snapshot(job) as report:
        assert not report['operation_status']['marker_present']
        thread=Thread(target=mutate); thread.start(); thread.join(5)
        assert outcomes==['blocked']
    with locked(job,operation='build'): pass


def test_delivery_rejects_receipt_change_during_adoption(tmp_path,monkeypatch):
    staged,receipt,ctx,_=managed(tmp_path)
    artifact=staged['target_exe']; job=finish(ctx,artifact,receipt,tested=False)
    receipt['managed_job']=str(job)
    from packpilot_core.services import job_review as module
    original=module._review
    def changed(*args,**kwargs):
        result=original(*args,**kwargs)
        assert 'build' in result['verified_steps']
        with (job/'generic-build.json').open('a') as stream: stream.write(' ')
        return result
    monkeypatch.setattr(module,'_review',changed)
    with pytest.raises(ValueError,match='derleme kaydı değişti'):
        verify_delivery(artifact,receipt,required=True)


@pytest.mark.parametrize('name',['.job-owner.json','job-state.json','.operation.lock'])
def test_hardlinked_records_are_not_trusted(tmp_path,name):
    job=create(tmp_path/'Jobs','packpilot','1.3.29')
    record(job,'source',{'kind':'fixture'})
    if name=='.operation.lock': (job/name).write_text('fixture')
    alias=tmp_path/'alias'
    try: alias.hardlink_to(job/name)
    except OSError: pytest.skip('Hard link creation unavailable')
    with pytest.raises(ValueError):
        if name=='.operation.lock': operation_status(job)
        else: state(job)
    assert alias.exists()


def test_hardlinked_evidence_is_rejected(tmp_path):
    from managed_job_evidence import regular_child
    source=tmp_path/'report.xml'; source.write_text('<tests/>')
    folder=tmp_path/'proof'; folder.mkdir()
    try: (folder/'report.xml').hardlink_to(source)
    except OSError: pytest.skip('Hard link creation unavailable')
    with pytest.raises(ValueError): regular_child(folder,'report.xml')


@pytest.mark.parametrize('stage',['source','test','build','sign','draft'])
def test_invalidation_preserves_remote_records(tmp_path,stage):
    job=create(tmp_path/'Jobs','packpilot','1.3.29')
    record(job,'draft',{'plan':{'id':'fixture'}}); before=state(job)
    with pytest.raises(ValueError,match='Uzak yayın'): invalidate(job,stage)
    assert state(job)==before


@pytest.mark.parametrize('case',['same','changed','published','remote-failure'])
def test_draft_retry_never_erases_existing_record(tmp_path,monkeypatch,case):
    import common_release_job as release
    from packpilot_core.services import execution_engine
    job=create(tmp_path/'Jobs','packpilot','1.3.29')
    plan={'repository':'a/b','tag':'v1.3.29','files':[]}
    record(job,'draft',{'plan':plan,'verification':{'verified':True}})
    if case=='published': record(job,'publish',{'verified':True})
    before=state(job)
    monkeypatch.setattr(execution_engine,'require_local_evidence',lambda *a,**k: None)
    monkeypatch.setattr(release,'release_plan',lambda *a: {**plan,'tag':'v2'} if case=='changed' else plan)
    monkeypatch.setattr(release,'create',lambda *a,**k: pytest.fail('duplicate upload'))
    def verify(*a,**k):
        if case=='remote-failure': raise ValueError('remote unavailable')
        assert case=='same'
        return {'verified':True,'draft':True}
    monkeypatch.setattr(release,'verify_draft',verify)
    if case=='same': assert release.draft(job,(),None,authorized=True)['verified']
    else:
        with pytest.raises(ValueError): release.draft(job,(),None,authorized=True)
    assert state(job)==before


@pytest.mark.parametrize('saved_id,remote_id,ok',[(42,42,True),(42,43,False),(None,42,False)])
def test_saved_draft_identity_must_match_fresh_remote(tmp_path,monkeypatch,saved_id,remote_id,ok):
    import common_release_job as release
    import common_release_signature_review
    job=create(tmp_path/'Jobs','packpilot','1.3.29')
    plan={'repository':'a/b','tag':'v1.3.29','files':[]}
    record(job,'draft',{'plan':plan,'verification':{'release_id':saved_id}})
    monkeypatch.setattr(common_release_signature_review,'review',lambda *a:None)
    monkeypatch.setattr(release,'verify',lambda *a,**k:{'release_id':remote_id,'verified':True,'draft':True})
    if ok: assert release.verify_draft(job,None)['release_id']==saved_id
    else:
        with pytest.raises(ValueError,match='taslak kimliği'): release.verify_draft(job,None)
