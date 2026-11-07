import pytest
from approved_pr_candidate import merge_then_prepare


def test_merge_before_fresh_candidate(tmp_path):
    events = []
    def merge(app, pr, sha):
        events.append('merge')
        return 'owner/repo', 'merged'
    def prepare(jobs, app, version):
        events.append('prepare')
        assert jobs == tmp_path
        return {'job': 'new'}
    result = merge_then_prepare('mizansen', 5, 'a'*40, '1.0', tmp_path, merger=merge, preparer=prepare)
    assert events == ['merge', 'prepare']
    assert result['merged_pr'] == 5


def test_ci_failure_does_not_start_build(tmp_path):
    def fail(*args):
        raise RuntimeError('CI failed')
    def forbidden(*args):
        raise AssertionError('build started')
    with pytest.raises(RuntimeError, match='CI failed'):
        merge_then_prepare('mizansen', 5, 'a'*40, '1.0', tmp_path, merger=fail, preparer=forbidden)


def test_build_failure_acknowledges_merge(tmp_path):
    def merge(*args):
        return 'owner/repo', ''
    def fail(*args):
        raise RuntimeError('build failed')
    with pytest.raises(RuntimeError, match='PR birleştirildi'):
        merge_then_prepare('mizansen', 5, 'a'*40, '1.0', tmp_path, merger=merge, preparer=fail)


def test_no_version_prevents_merge(tmp_path):
    def forbidden(*args):
        raise AssertionError('merged without version')
    with pytest.raises(ValueError):
        merge_then_prepare('mizansen', 5, 'a'*40, '', tmp_path, merger=forbidden)
