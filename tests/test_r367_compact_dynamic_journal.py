from pathlib import Path

import pytest

from workflow_substep_journal import (ROUTES, ACTIVITIES, SubstepLedger,
                                      verified_stage_rows, publication_choice)

ROOT = Path(__file__).resolve().parents[1]


def test_each_of_eight_stages_has_own_substeps():
    assert len(ROUTES) == 8
    assert len(set(ROUTES)) == 8
    assert all(len(ACTIVITIES[route]) >= 3 for route in ROUTES)


def test_missing_signing_key_and_existing_key_have_different_rows():
    ledger = SubstepLedger()
    missing = ledger.rows('expert-sign', key_ready=False)
    present = ledger.rows('expert-sign', key_ready=True)
    assert 'key' in [r['key'] for r in missing]
    assert missing[0]['status'] == 'İşlem bekleniyor'
    assert 'key' not in [r['key'] for r in present]
    assert [r['key'] for r in present] == ['sign', 'verify']


def test_explicit_publication_decision_updates_same_row():
    ledger = SubstepLedger()
    ledger.set('expert-release', 'mode', 'İşlem bekleniyor', 'İlk yayın veya güncelleme')
    row = next(r for r in ledger.rows('expert-release') if r['key'] == 'mode')
    assert row['status'] == 'İşlem bekleniyor'
    ledger.set('expert-release', 'mode', 'Tamamlandı', 'İlk yayın')
    row = next(r for r in ledger.rows('expert-release') if r['key'] == 'mode')
    assert row['status'] == 'Tamamlandı' and row['detail'] == 'İlk yayın'


def test_identity_switch_does_not_reuse_old_step_success():
    ledger = SubstepLedger()
    ledger.bind(('app-one', 'commit-one', '1.0'))
    ledger.set('expert-test', 'results', 'Tamamlandı')
    ledger.bind(('app-two', 'commit-two', '1.0'))
    assert next(r for r in ledger.rows('expert-test') if r['key'] == 'results')['status'] == 'Bekliyor'


def test_failed_step_requires_explicit_retry():
    ledger = SubstepLedger()
    ledger.set('expert-test', 'results', 'Başarısız')
    with pytest.raises(ValueError):
        ledger.set('expert-test', 'results', 'Tamamlandı')
    ledger.set('expert-test', 'results', 'Çalışıyor')
    ledger.set('expert-test', 'results', 'Tamamlandı')


def test_compact_result_only_not_long_section_label():
    main = (ROOT / 'main.py').read_text(encoding='utf-8')
    assert "'Tamamlandı' if result == 0" in main
    assert "f'{section} · Başarılı' if result == 0" not in main
    setup = (ROOT / 'src/ui/operation_journal_setup.py').read_text(encoding='utf-8')
    assert 'self.progress_status.setSizePolicy(QSizePolicy.Fixed, QSizePolicy.Fixed)' in setup
    assert 'self.progress_status.setMaximumWidth(160)' in setup
    label = (ROOT / 'src/ui/stage_status_label.py').read_text(encoding='utf-8')
    assert 'min(160, QFontMetrics' in label
    assert 'Onay bekliyor' in label
