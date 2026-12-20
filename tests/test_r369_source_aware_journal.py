"""r369 source-aware workflow event and explicit test reuse regression."""
from pathlib import Path
from automatic_workflow_state import can_reuse_verified_test
from workflow_substep_journal import (source_bound_identity, SubstepLedger,
                                      observe_all_stage_events, observation_routes)
ROOT=Path(__file__).resolve().parents[1]


def test_github_commit_isolation():
    a=source_bound_identity(('kapcatch','github','owner/kapcatch'),commit='a'*40)
    b=source_bound_identity(('kapcatch','github','owner/kapcatch'),commit='b'*40)
    assert a!=b
    assert a[1]=='github'


def test_local_receipt_vs_github_distinct_and_changes():
    ctx=('kapcatch','computer','C:/project')
    a=source_bound_identity(ctx,local_receipt={'source_type':'local','tree_sha256':'a'*64})
    b=source_bound_identity(ctx,local_receipt={'source_type':'local','tree_sha256':'b'*64})
    c=source_bound_identity(('kapcatch','github','owner/kapcatch'),commit='a'*40)
    assert a!=b!=c
    assert a[1]=='local'


def test_local_receipt_unknown_cannot_claim_verified_identity():
    ctx=('kapcatch','computer','C:/project')
    assert source_bound_identity(ctx)[-3]=='unverified'


def test_backend_updates_other_stage_while_page_open():
    ledger=SubstepLedger()
    ledger.bind(('kapcatch','github','repo','sha'))
    assert set(observe_all_stage_events(ledger,'FINAL_OUTPUT_VERIFIED=path'))=={'expert-build','expert-package'}
    assert ledger.rows('expert-build')[2]['status']=='Tamamlandı'
    assert ledger.rows('expert-package')[-1]['status']=='Tamamlandı'


def test_github_and_local_events_are_not_confused():
    assert observation_routes('LOCAL_SOURCE_RECEIPT={}')==('expert-source',)
    assert observation_routes('PROJECT_TESTS_PASSED=1')==('expert-test',)
    assert observation_routes('hello from test stdout')==()


def test_explicit_reuse_verified_commit_only():
    ctx=('app','github','owner/repo')
    pending={'context':ctx,'reuse_test':True}
    assert can_reuse_verified_test(pending,ctx,'a'*40,(ctx,'a'*40,0))
    assert not can_reuse_verified_test(pending,ctx,'b'*40,(ctx,'a'*40,0))
    assert not can_reuse_verified_test({**pending,'reuse_test':False},ctx,'a'*40,(ctx,'a'*40,0))
    assert not can_reuse_verified_test(pending,ctx,'a'*40,(ctx,'a'*40,'compiled-test-required'))


def test_local_reuse_needs_matching_content_receipt():
    ctx=('app','computer','C:/src')
    pending={'context':ctx,'reuse_test':True}
    kw={'local_fingerprint_now':'sha1','local_fingerprint_verified':(ctx,'sha1')}
    assert can_reuse_verified_test(pending,ctx,'',(ctx,'',0),**kw)
    assert not can_reuse_verified_test(pending,ctx,'',(ctx,'',0),local_fingerprint_now='sha2',local_fingerprint_verified=(ctx,'sha1'))
    assert not can_reuse_verified_test(pending,ctx,'',(ctx,'',0),local_fingerprint_now=None,local_fingerprint_verified=(ctx,'sha1'))


def test_no_rerun_via_auto_only_and_no_bypass_of_safety():
    main=(ROOT/'packpilot_core/ui/automatic_mode_mixin.py').read_text(encoding='utf8')
    assert 'if can_reuse_verified_test(' in main
    assert "self._continue_automatic_build(pending)" in main
    assert 'self._run_expert_action(\'test\')' in main


def test_real_build_and_test_events_render_correct_status():
    ledger=SubstepLedger()
    assert observe_all_stage_events(ledger,'BUILD_WORK_STEP={"phase":"compile","label":"PyInstaller"}')==('expert-build',)
    assert ledger.rows('expert-build')[0]['status']=='Çalışıyor'
    assert observe_all_stage_events(ledger,'PROJECT_TESTS_REUSED=existing-proof')==('expert-test',)
    assert ledger.rows('expert-test')[0]['status']=='Atlandı'
    assert ledger.rows('expert-test')[2]['status']=='Tamamlandı'
    assert observe_all_stage_events(ledger,'PACKAGE_REVIEW_STAGE=integrity')==('expert-package',)
    assert ledger.rows('expert-package')[-1]['status']=='Çalışıyor'
    assert observe_all_stage_events(ledger,'PACKAGE_REVIEW_STAGE=integrity-verified')==('expert-package',)
    assert ledger.rows('expert-package')[-1]['status']=='Tamamlandı'


def test_deferred_tests_are_not_misreported_success():
    ledger=SubstepLedger()
    observe_all_stage_events(ledger,'PROJECT_TESTS_DEFERRED=windows tests later')
    assert ledger.rows('expert-test')[0]['status']=='Atlandı'
    assert ledger.rows('expert-test')[1]['status']=='Bekliyor'


def test_publication_choice_never_approves_release_automatically():
    ledger=SubstepLedger()
    assert not observe_all_stage_events(ledger, 'GitHub release created in test output')
    rows=ledger.rows('expert-release')
    assert next(x for x in rows if x['key']=='approval')['status']=='Bekliyor'
