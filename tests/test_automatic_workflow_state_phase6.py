"""Contract tests for the Qt-independent automatic stage state helpers."""
from automatic_workflow_state import (new_automatic_plan, saved_automatic_plan,
    pending_source_matches, source_phase_matches, matching_test_evidence)


def test_new_plan_preserves_stage_and_explicit_target():
    ctx = ('app', 'github', 'owner/repo')
    p = new_automatic_plan(ctx, release=True, target_version='1.4.0', setup=True,
                           remembered_target=(ctx, '1.3.25'))
    assert p == {'context': ctx, 'phase': 'source', 'release': True,
                 'version': '1.4.0', 'setup': True, 'reuse_test': False}


def test_remembered_version_only_for_matching_source():
    ctx = ('app', 'computer', 'C:/source')
    assert new_automatic_plan(ctx, release=False,
                              remembered_target=(ctx, '1.4.0'))['version'] == '1.4.0'
    assert new_automatic_plan(ctx, release=False,
                              remembered_target=(('other',), '1.4.0'))['version'] == ''


def test_saved_plan_retains_previous_shape_without_internal_stage_fields():
    p = new_automatic_plan(('app', 'github', 'org/repo'), release=False, setup=True)
    saved = saved_automatic_plan(p)
    assert saved == {'context': ['app', 'github', 'org/repo'],
                     'version': '', 'release': False, 'setup': True}
    assert 'phase' not in saved and 'reuse_test' not in saved


def test_stale_source_and_invalid_saved_records_fail_closed():
    ctx = ('app', 'github', 'org/repo')
    assert not pending_source_matches(None, ctx)
    assert not pending_source_matches({'context': ['other']}, ctx)
    assert pending_source_matches({'context': list(ctx)}, ctx)
    p = new_automatic_plan(ctx, release=True)
    assert source_phase_matches(p, ctx)
    p['phase'] = 'test'
    assert not source_phase_matches(p, ctx)
    assert not source_phase_matches(new_automatic_plan(ctx, release=True), ('other',))


def test_matching_test_evidence_checks_exact_commit_and_receipt():
    ctx = ('app', 'github', 'org/repo')
    p = new_automatic_plan(ctx, release=False)
    assert matching_test_evidence(p, ctx, 'aaa', (ctx, 'aaa', 0))
    assert matching_test_evidence(p, ctx, 'aaa', (ctx, 'aaa', 'compiled-test-required'))
    assert not matching_test_evidence(p, ctx, 'aaa', (ctx, 'bbb', 0))
    assert not matching_test_evidence(p, ctx, 'aaa', (ctx, 'aaa', 1))
    assert not matching_test_evidence(p, ('wrong',), 'aaa', (ctx, 'aaa', 0))
    assert not matching_test_evidence({}, ctx, 'aaa', (ctx, 'aaa', 0))
