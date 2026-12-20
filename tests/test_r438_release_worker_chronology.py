from types import SimpleNamespace

import pytest

from release_progress_ui import (release_worker_journal_active, release_worker_stages,
                                 release_worker_footer)
from universal_release import DRAFT_STAGES, PUBLISH_STAGES
from workflow_substep_journal import ACTIVITIES, SubstepLedger, observe_all_stage_events


@pytest.mark.parametrize('plan', [DRAFT_STAGES, PUBLISH_STAGES])
def test_exact_current_worker_sequence(plan):
    for count in range(1, 6):
        messages = [f'[{i}] {title}' for i, title in enumerate(plan[:count], 1)]
        rows = release_worker_stages(messages, None, plan)
        assert [x['title'] for x in rows] == list(plan)
        assert [x['status'] for x in rows] == ['Tamamlandı'] * (count - 1) + ['Çalışıyor'] + ['Bekliyor'] * (5-count)
        assert release_worker_footer(rows, plan) != 'Yayın işlemi başlatılıyor'
    rows = release_worker_stages(messages, 1, plan)
    assert rows[-1]['status'] == 'Başarısız'
    assert 'tamamlanamadı' in release_worker_footer(rows, plan, 1)


def test_unrelated_or_out_of_order_events_do_not_advance_current_release():
    rows = release_worker_stages([f'[1] {PUBLISH_STAGES[0]}', f'[3] {PUBLISH_STAGES[2]}',
                                 '[2] unrelated output'], None, PUBLISH_STAGES)
    assert [x['status'] for x in rows] == ['Çalışıyor'] + ['Bekliyor']*4


def test_worker_plan_owns_journal_in_both_modes_until_user_decision():
    for mode in ('manual', 'automatic'):
        host = SimpleNamespace(usage_mode=mode, operation_kind='universal_release_review',
                               _workflow_stage_plan=PUBLISH_STAGES)
        assert release_worker_journal_active(host)
        host._release_decision_journal_active = True
        assert not release_worker_journal_active(host)
        host._release_decision_journal_active = False
        host.operation_kind = 'github_source_pr'
        assert not release_worker_journal_active(host)


def test_verified_draft_and_approval_do_not_reopen_on_publish_recheck():
    route = 'expert-release'
    assert [key for key, _ in ACTIVITIES[route]] == ['target','draft','mode','approval','verify']
    ledger = SubstepLedger()
    for key in ('target', 'draft', 'mode', 'approval'):
        ledger.set(route, key, 'Tamamlandı')
    for i in range(1, 6):
        observe_all_stage_events(ledger, f'EXPERT_RELEASE_STAGE=publish:{i}')
        assert all(ledger.events[route,key][0] == 'Tamamlandı' for key in ('target','draft','mode','approval'))
    assert ledger.events[route,'verify'][0] == 'Çalışıyor'


@pytest.mark.parametrize('mode', ['first', 'update'])
def test_backend_restores_confirmed_mode_and_draft_evidence(mode):
    ledger = SubstepLedger()
    observe_all_stage_events(ledger, 'EXPERT_RELEASE_CHECK=mode:' + mode)
    observe_all_stage_events(ledger, 'EXPERT_RELEASE_CHECK=approval')
    observe_all_stage_events(ledger, 'EXPERT_RELEASE_CHECK=draft')
    assert ledger.events['expert-release','mode'] == ('Tamamlandı','İlk yayın' if mode == 'first' else 'Güncelleme')
    assert ledger.events['expert-release','draft'][0] == 'Tamamlandı'
    assert ('expert-release','verify') not in ledger.events
