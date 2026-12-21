"""r368: layouts, eight-stage state transitions and worker event contracts."""
from pathlib import Path
from workflow_substep_journal import (ROUTES, ACTIVITIES, SubstepLedger,
                                      verified_stage_rows, observe_backend_line)
ROOT = Path(__file__).resolve().parents[1]


def test_source_expansion_uses_one_scroll_for_cards_and_details():
    source = (ROOT/'src/packaging/source_intelligence_detail.py').read_text(encoding='utf8')
    assert 'group_layout.addWidget(card_container)' in source
    assert 'group_layout.addWidget(self.evidence)' in source
    assert 'body_layout.addWidget(self.evidence)' not in source
    assert 'ensureWidgetVisible(self.selected_caption' in source


def test_verified_source_skips_optional_component_without_lying():
    ledger = SubstepLedger()
    rows = verified_stage_rows(ledger, 'expert-source', identity=('kapcatch','sha','1.0'),
                               evidence={'expert-source': True})
    assert [r['status'] for r in rows] == ['Tamamlandı','Tamamlandı','Atlandı']


def test_release_choice_and_approval_wait_for_real_user_action():
    ledger = SubstepLedger()
    statuses = {r['key']:r['status'] for r in ledger.rows('expert-release')}
    assert statuses['mode'] == statuses['approval'] == 'Bekliyor'
    ledger.set('expert-release','mode','Tamamlandı','İlk yayın')
    assert ledger.rows('expert-release')[2]['status'] == 'Tamamlandı'
    assert {r['key']:r['status'] for r in ledger.rows('expert-release')}['approval'] == 'Bekliyor'


def test_signing_existing_key_skips_provision_and_tracks_real_events():
    ledger=SubstepLedger()
    assert [r['key'] for r in ledger.rows('expert-sign',key_ready=True)] == ['sign','verify']
    assert observe_backend_line(ledger,'expert-sign','SIGNING_STAGE=signing')
    assert ledger.rows('expert-sign',key_ready=True)[0]['status']=='Çalışıyor'
    assert observe_backend_line(ledger,'expert-sign','SIGNING_STAGE=integrity-check')
    assert observe_backend_line(ledger,'expert-sign','UZMAN_IMZA_DOGRULANDI=ok')
    assert all(r['status']=='Tamamlandı' for r in ledger.rows('expert-sign',key_ready=True))


def test_test_build_and_package_have_separate_real_status_events():
    ledger=SubstepLedger()
    assert observe_backend_line(ledger,'expert-test','PROJECT_TESTS_STARTED=1')
    assert ledger.rows('expert-test')[0]['status']=='Çalışıyor'
    assert observe_backend_line(ledger,'expert-test','PROJECT_TESTS_PASSED=1')
    assert all(r['status']=='Tamamlandı' for r in ledger.rows('expert-test'))
    assert observe_backend_line(ledger,'expert-build','BUILD_STARTED=1')
    assert observe_backend_line(ledger,'expert-build','FINAL_OUTPUT_VERIFIED=/tmp/a.exe')
    assert all(r['status']=='Tamamlandı' for r in ledger.rows('expert-build'))
    assert observe_backend_line(ledger,'expert-package','PACKAGE_REVIEW_STAGE=integrity')
    assert ledger.rows('expert-package')[-1]['status']=='Çalışıyor'


def test_identity_reset_prevents_stale_green_rows():
    ledger=SubstepLedger()
    verified_stage_rows(ledger,'expert-test',identity=('one','sha1'),evidence={'expert-test':True})
    assert all(r['status']=='Tamamlandı' for r in ledger.rows('expert-test'))
    rows=verified_stage_rows(ledger,'expert-test',identity=('two','sha2'),evidence={})
    assert all(r['status']=='Bekliyor' for r in rows)


def test_worker_live_events_feed_journal_renderer():
    text=(ROOT/'src/runner/worker_event_handlers.py').read_text(encoding='utf8')
    assert 'changed_routes = observe_all_stage_events(ledger, message)' in text
    assert 'display_expert_substeps(self, r)' in text
    assert len(ROUTES)==8 and all(ACTIVITIES[r] for r in ROUTES)
