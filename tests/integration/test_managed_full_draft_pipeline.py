import pytest
from managed_full_draft_pipeline import prepare_full_draft


def test_full_draft_orders_steps(tmp_path):
    seen=[]
    def build(jobs,app,version):
        seen.append('build')
        assert jobs==tmp_path
        return {'job':str(tmp_path/'job-1')}
    def draft(job,config,trusted,*,app,authorized):
        seen.append('draft')
        assert authorized and app=='mizansen'
        return {'remote_verified':True,'draft':True,'published':False}
    result=prepare_full_draft(tmp_path,'mizansen','1.2','config','key',authorized=True,candidate_builder=build,draft_builder=draft)
    assert seen==['build','draft'] and result['published'] is False


def test_requires_explicit_authorization(tmp_path):
    with pytest.raises(ValueError,match='onay'):
        prepare_full_draft(tmp_path,'mizansen','1.2','config','key')


def test_failed_build_never_drafts(tmp_path):
    def fail(*args): raise RuntimeError('CI failure')
    def no_draft(*args,**kwargs): raise AssertionError('unexpected upload')
    with pytest.raises(RuntimeError,match='CI failure'):
        prepare_full_draft(tmp_path,'mizansen','1.2','config','key',authorized=True,candidate_builder=fail,draft_builder=no_draft)


def test_failed_draft_keeps_job_path(tmp_path):
    def build(*args): return {'job':str(tmp_path/'job-1')}
    def fail(*args,**kwargs): raise RuntimeError('remote verification failed')
    with pytest.raises(RuntimeError,match='Testli aday hazır'):
        prepare_full_draft(tmp_path,'mizansen','1.2','config','key',authorized=True,candidate_builder=build,draft_builder=fail)


def test_unverified_draft_refused(tmp_path):
    def build(*args): return {'job':str(tmp_path/'job-1')}
    def bad(*args,**kwargs): return {'remote_verified':False,'draft':True,'published':False}
    with pytest.raises(ValueError,match='güvenlik'):
        prepare_full_draft(tmp_path,'mizansen','1.2','config','key',authorized=True,candidate_builder=build,draft_builder=bad)
