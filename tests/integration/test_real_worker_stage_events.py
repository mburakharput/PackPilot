"""r376: display-only stage lifecycle is driven by actual worker markers."""
from tests.helpers.paths import contract_anchor
from ui_contract_sources import read_builder_sources
from pathlib import Path
from workflow_substep_journal import SubstepLedger, observe_all_stage_events


def test_test_lifecycle_and_failure_are_visible_to_both_modes():
    ledger = SubstepLedger()
    assert observe_all_stage_events(ledger, 'PROJECT_TESTS_STARTED=project-recipe') == ('expert-test',)
    assert ledger.events['expert-test', 'run'][0] == 'Çalışıyor'
    observe_all_stage_events(ledger, 'PROJECT_TESTS_TIMEOUT=900')
    assert ledger.events['expert-test', 'run'][0] == 'Başarısız'
    assert ledger.events['expert-test', 'results'][0] == 'Başarısız'
    # Failure cannot be overwritten by a stale success line.
    observe_all_stage_events(ledger, 'PROJECT_TESTS_PASSED=stale')
    assert ledger.events['expert-test', 'results'][0] == 'Başarısız'
    observe_all_stage_events(ledger, 'PROJECT_TESTS_STARTED=retry')
    # A retried test must reset result slots before the next success marker.
    assert ledger.events['expert-test', 'run'][0] == 'Çalışıyor'
    assert ('expert-test', 'results') not in ledger.events
    observe_all_stage_events(ledger, 'PROJECT_TESTS_PASSED=new-attempt')
    assert ledger.events['expert-test', 'results'][0] == 'Tamamlandı'


def test_verified_signature_and_failure_are_separate_from_publication():
    ledger = SubstepLedger()
    observe_all_stage_events(ledger, 'SIGNING_STAGE=signing')
    assert ledger.events['expert-sign', 'sign'][0] == 'Çalışıyor'
    observe_all_stage_events(ledger, 'SIGNING_STAGE=integrity-check')
    assert ledger.events['expert-sign', 'verify'][0] == 'Çalışıyor'
    observe_all_stage_events(ledger, 'SIGNING_STAGE=verified')
    assert ledger.events['expert-sign', 'verify'][0] == 'Tamamlandı'
    assert not any(route == 'expert-release' for route, _ in ledger.events)
    other = SubstepLedger()
    observe_all_stage_events(other, 'SIGNING_STAGE=signing')
    observe_all_stage_events(other, 'İmza başarısız; yayın kanıtı oluşturulmadı')
    assert other.events['expert-sign', 'sign'][0] == 'Başarısız'
    assert not any(route == 'expert-release' for route, _ in other.events)


def test_package_found_does_not_imply_integrity_success():
    ledger = SubstepLedger()
    observe_all_stage_events(ledger, 'PACKAGE_REVIEW_STAGE=found')
    assert ledger.events['expert-package', 'produce'][0] == 'Çalışıyor'
    assert ('expert-package', 'integrity') not in ledger.events
    observe_all_stage_events(ledger, 'PACKAGE_REVIEW_STAGE=integrity')
    assert ledger.events['expert-package', 'integrity'][0] == 'Çalışıyor'
    observe_all_stage_events(ledger, 'PACKAGE_REVIEW_STAGE=integrity-verified')
    assert ledger.events['expert-package', 'integrity'][0] == 'Tamamlandı'


def test_real_producers_emit_test_start_before_recipe_execution():
    src = read_builder_sources(contract_anchor(__file__))
    assert "PROJECT_TESTS_STARTED=project-recipe" in src
    assert "PROJECT_TESTS_STARTED=managed-prebuild" in src
    electron = Path(__file__).resolve().parents[2].joinpath('src/packaging/next_electron_adapter.py').read_text(encoding='utf-8')
    assert 'PROJECT_TESTS_STARTED=next-electron-recipe' in electron


def test_explicit_sign_retry_resets_failed_verification():
    ledger = SubstepLedger()
    observe_all_stage_events(ledger, 'SIGNING_STAGE=signing')
    observe_all_stage_events(ledger, 'İmza başarısız; yayın kanıtı oluşturulmadı')
    observe_all_stage_events(ledger, 'SIGNING_STAGE=signing')
    assert ('expert-sign', 'verify') not in ledger.events
    assert ledger.events['expert-sign', 'sign'][0] == 'Çalışıyor'
    observe_all_stage_events(ledger, 'SIGNING_STAGE=verified')
    assert ledger.events['expert-sign', 'verify'][0] == 'Tamamlandı'
