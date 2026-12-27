"""Real r438 backend markers drive the immutable expert rows' live footer."""
import json
import pytest
from workflow_substep_journal import (
    ACTIVITIES, SubstepLedger, current_substep_footer,
    observe_all_stage_events,
)

@pytest.mark.parametrize('route,event,key,status', [
    ('expert-source','SOURCE_INSPECTED={"sha256":"x"}','inspect','Çalışıyor'),
    ('expert-source','LOCAL_SOURCE_VERIFIED=ok','inspect','Tamamlandı'),
    ('expert-config','PROJECT_TECHNOLOGY=python','technology','Tamamlandı'),
    ('expert-config','SOURCE_RECIPE_DISCOVERED={}','recipe','Çalışıyor'),
    ('expert-config','SOURCE_RECIPE_IDENTITY_BOUND=ok','identity','Çalışıyor'),
    ('expert-customize','SOURCE_RECIPE_VERSION_BOUND={}','version','Tamamlandı'),
    ('expert-customize','SOURCE_RESOURCE_AUDIT=ok','icon','Çalışıyor'),
    ('expert-customize','SOURCE_RECIPE_SETUP_VERIFIED=exe','output','Çalışıyor'),
    ('expert-test','PROJECT_TESTS_STARTED=recipe','run','Çalışıyor'),
    ('expert-build','BUILD_STARTED=recipe','run','Çalışıyor'),
    ('expert-package','SOURCE_RECIPE_SETUP_BUILT=exe','produce','Çalışıyor'),
    ('expert-package','PACKAGE_REVIEW_STAGE=integrity','integrity','Çalışıyor'),
    ('expert-sign','SIGNING_STAGE=signing','sign','Çalışıyor'),
    ('expert-sign','SIGNING_STAGE=integrity-check','verify','Çalışıyor'),
    ('expert-release','EXPERT_RELEASE_STAGE=draft:1','target','Çalışıyor'),
    ('expert-release','EXPERT_RELEASE_STAGE=draft:4','draft','Çalışıyor'),
    ('expert-release','EXPERT_RELEASE_STAGE=publish:2','approval','Çalışıyor'),
    ('expert-release','EXPERT_RELEASE_STAGE=publish:5','verify','Çalışıyor'),
])
def test_real_event_reaches_expected_substep(route,event,key,status):
    ledger=SubstepLedger()
    assert route in observe_all_stage_events(ledger,event)
    assert ledger.events[(route,key)][0] == status
    assert ACTIVITIES[route]
    assert current_substep_footer(ledger,route,ledger.rows(route))


def test_newer_running_step_beats_older_failure_and_same_key_heartbeat_refreshes():
    ledger=SubstepLedger()
    ledger.set('expert-package','method','Başarısız','Önceki yöntem hatası')
    ledger.set('expert-package','produce','Çalışıyor')
    assert current_substep_footer(ledger,'expert-package',ledger.rows('expert-package')) == 'Kurulum paketi ve gerekli uygulama dosyaları hazırlanıyor.'
    ledger.set('expert-package','method','Çalışıyor')
    assert current_substep_footer(ledger,'expert-package',ledger.rows('expert-package')) == 'Proje için uygun kurulum biçimi değerlendiriliyor.'
    ledger.set('expert-package','produce','Çalışıyor')
    assert current_substep_footer(ledger,'expert-package',ledger.rows('expert-package')) == 'Kurulum paketi ve gerekli uygulama dosyaları hazırlanıyor.'


def test_draft_receipt_never_claims_final_published():
    ledger=SubstepLedger()
    message = 'UNIVERSAL_RELEASE_VERIFIED=' + json.dumps({'verified':True,'draft':True})
    assert observe_all_stage_events(ledger,message) == ('expert-release',)
    assert ledger.events[('expert-release','draft')][0] == 'Tamamlandı'
    assert ('expert-release','verify') not in ledger.events


def test_unverified_publish_receipt_never_claims_final_published():
    ledger=SubstepLedger()
    message = 'UNIVERSAL_RELEASE_VERIFIED=' + json.dumps({'verified':False,'draft':False})
    observe_all_stage_events(ledger,message)
    assert ('expert-release','verify') not in ledger.events


def test_verified_publish_receipt_completes_final_verify_display_only():
    ledger=SubstepLedger()
    message = 'UNIVERSAL_RELEASE_VERIFIED=' + json.dumps({'verified':True,'draft':False})
    assert observe_all_stage_events(ledger,message) == ('expert-release',)
    assert ledger.events[('expert-release','verify')][0] == 'Tamamlandı'
    assert current_substep_footer(ledger,'expert-release',ledger.rows('expert-release')) == 'Sürüm yayımlandı ve doğrulandı.'


def test_unrelated_test_output_cannot_impersonate_release_stage():
    ledger=SubstepLedger()
    assert observe_all_stage_events(ledger,'[5] Yayımlanan dosyaları doğrula') == ()
    assert observe_all_stage_events(ledger,'EXPERT_RELEASE_STAGE=unknown:5') == ()
    assert not ledger.events
