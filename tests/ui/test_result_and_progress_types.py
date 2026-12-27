"""Shared workflow contracts: no UI or release network required."""
import ast
import json
from pathlib import Path
from types import SimpleNamespace

import pytest

from core_workflow_evidence import (ROUTES, normalize_exit_code, process_succeeded,
                                    stage_progress, navigation_allowed,
                                    matching_release_receipt, release_draft_approval)
from automatic_workflow_state import can_continue_automatic_build
from automatic_release_journal import matching_universal_receipt
from operation_result_summary import result_text, stage_summary
from release_progress_ui import verified_release_completion
from external_signing_journal import completed_external_signature, stage_message
from automatic_stage_session import end_automatic_session
from workflow_substep_journal import SubstepLedger

CTX = ('app', 'github', 'owner/source')
COMMIT = 'a' * 40
TARGET = ('owner/releases', 'app-v1.2.3')
ROOT = Path(__file__).resolve().parents[2]


@pytest.mark.parametrize('value', [False, True, 0.0, '0', None, [], {}, 130.0])
def test_noninteger_result_cannot_be_success(value):
    assert normalize_exit_code(value) == 1
    assert not process_succeeded(value)
    assert 'başarısız' in result_text(value, '', None)
    if value is not None:
        assert stage_summary(['[1] Test'], value, ['Test'])[0]['status'] == 'Başarısız'
    assert not completed_external_signature({'external': True, 'artifact': 'app.exe',
                                            'app': 'app', 'sha256': 'b'*64}, value, True)


@pytest.mark.parametrize('value', [0, 1, 2, 130, -1])
def test_integer_codes_keep_contract(value):
    assert normalize_exit_code(value) == value
    assert process_succeeded(value) is (value == 0)


def test_progress_and_navigation_require_literal_true():
    for value in (1, 'False', [], {'verified': True}, 0.0):
        assert stage_progress({ROUTES[0]: value}) == (False,) * 8
        assert not navigation_allowed({ROUTES[0]: value}, ROUTES[0], ROUTES[1])
    assert navigation_allowed({ROUTES[0]: True}, ROUTES[0], ROUTES[1])
    assert not navigation_allowed({ROUTES[0]: True}, ROUTES[0], ROUTES[1], busy=True)
    assert navigation_allowed({}, ROUTES[1], ROUTES[0], busy=True)
    # Local/external sign may open the review page without fabricating prior proof.
    assert navigation_allowed({ROUTES[6]: True}, ROUTES[6], ROUTES[7])
    assert not navigation_allowed({ROUTES[6]: True}, ROUTES[0], ROUTES[7])
    with pytest.raises(ValueError):
        stage_message(True)


def receipt(**changes):
    value = dict(app='app', version='1.2.3', verified=True, draft=True,
                 repository=TARGET[0], tag=TARGET[1], approval_text='approved-target-token')
    return 'UNIVERSAL_RELEASE_VERIFIED=' + json.dumps({**value, **changes})


def match(lines, target=TARGET):
    return matching_release_receipt(lines, app='app', version='1.2.3', draft=True,
                                    target=target, require_target=True)


def test_one_release_matcher_for_all_views():
    assert matching_universal_receipt is matching_release_receipt
    assert release_draft_approval(match([receipt()])) == 'approved-target-token'
    assert release_draft_approval(match([receipt(approval_text='  ')])) is None
    assert release_draft_approval(match([receipt(approval_text=7)])) is None
    assert release_draft_approval({'draft': False, 'verified': True, 'approval_text': 'token'}) is None
    # A newer receipt wins; no fallback to the earlier valid one.
    assert release_draft_approval(match([receipt(), receipt(approval_text='latest')])) == 'latest'


@pytest.mark.parametrize('last', [receipt(tag='wrong'), receipt(verified=1), receipt(app='other'),
                                  receipt(draft=False), 'UNIVERSAL_RELEASE_VERIFIED={broken',
                                  receipt(version='2.0')])
def test_latest_invalid_receipt_blocks_all_views(last):
    lines = [receipt(), last]
    assert match(lines) is None
    assert verified_release_completion(lines, app='app', version='1.2.3', target=TARGET,
                                       draft=True, stages=['draft']) is None


@pytest.mark.parametrize('target', [None, (), ('owner/releases',), ('', TARGET[1]),
                                  'owner/releases', (TARGET[0], 7)])
def test_live_release_requires_complete_target(target):
    assert match([receipt()], target=target) is None
    assert verified_release_completion([receipt()], app='app', version='1.2.3', target=target,
                                       draft=True, stages=['draft']) is None


def test_stale_automatic_callback_cannot_override_active_or_changed_plan():
    pending = {'context': CTX, 'phase': 'test', 'version': '1.2.3'}
    proof = (CTX, COMMIT, 0)
    def ready(plan=pending, ctx=CTX, commit=COMMIT, last=proof, **kw):
        return can_continue_automatic_build(plan, ctx, commit, last,
                   **{'version': '1.2.3', **kw})
    assert ready()
    assert ready(active_plan=pending)
    assert not ready(active_plan=dict(pending))
    assert not ready(busy=True)
    assert not ready(version='1.2.4')
    assert not ready(version='')
    assert not ready(ctx=('app','github','owner/other'))
    assert not ready(commit='b'*40)
    assert not ready(last=(CTX, COMMIT, False))
    assert not ready(plan={**pending, 'phase': 'build'})
    assert ready(last=(CTX, COMMIT, 'compiled-test-required'))


def test_bad_customization_receipt_does_not_crash_expert_navigation():
    from tests.ui.test_expert_navigation_gate import Fake
    from expert_stage_gate import evidence
    host = Fake()
    for malformed in (True, [CTX], (CTX,), {}, 'abc'):
        host._expert_package_customization_verified = malformed
        result = evidence(host)
        assert result['expert-config'] is True
        assert result['expert-customize'] is False
        assert result['expert-build'] is False


def test_automatic_session_bad_exit_closes_running_row_as_failed(monkeypatch):
    ledger = SubstepLedger()
    ledger.set('expert-build', 'run', 'Çalışıyor')
    host = SimpleNamespace(_automatic_live_ledger=ledger, _refresh_stage_journal=lambda: None)
    monkeypatch.setattr('workflow_substep_journal.store_host_journal', lambda _: True)
    assert end_automatic_session(host, False)
    assert ledger.events['expert-build', 'run'][0] == 'Başarısız'


def test_actual_worker_uses_common_receipt_and_finalizes_after_checks():
    tree = ast.parse((ROOT/'src/runner/worker_event_handlers.py').read_text(encoding='utf-8'))
    finished = next(n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef) and n.name == '_finished')
    text = ast.unparse(finished)
    assert text.index('normalize_exit_code(result)') < text.index('result == 0')
    assert text.index('end_automatic_session(self, result)') > text.index('verified_release_completion(')
    assert text.count('matching_release_receipt(') == 2
    assert 'release_draft_approval(report)' in text
    assert 'require_target=True' in text
    main = (ROOT/'packpilot_core/ui/automatic_mode_mixin.py').read_text(encoding='utf-8')
    assert 'if not can_continue_automatic_build(' in main


@pytest.mark.parametrize('mode', ['manual', 'automatic'])
def test_failed_terminal_check_revokes_only_its_own_green_rows(mode, monkeypatch):
    from workflow_substep_journal import record_verification_failure, verified_stage_rows
    ledger = SubstepLedger()
    ledger.set('expert-test', 'receipt', 'Tamamlandı')
    ledger.set('expert-package', 'integrity', 'Tamamlandı')
    host = SimpleNamespace(usage_mode=mode, _automatic_live_ledger=ledger,
                           _expert_substep_ledger=ledger)
    writes = []
    monkeypatch.setattr('workflow_substep_journal.store_host_journal', lambda _: writes.append(1))
    assert record_verification_failure(host, 'expert-package', ('integrity',), 'SHA-256 değişti')
    assert ledger.events['expert-test', 'receipt'][0] == 'Tamamlandı'
    assert ledger.events['expert-package', 'integrity'] == ('Başarısız', 'SHA-256 değişti')
    assert len(writes) == 1
    assert record_verification_failure(host, 'expert-sign', ('verify',), 'İptal', cancelled=True)
    assert ledger.events['expert-sign', 'verify'][0] == 'Durduruldu'
    rows = verified_stage_rows(ledger, 'expert-build', identity=ledger.identity,
                               evidence={'expert-build': 'False'})
    assert all(r['status'] == 'Bekliyor' for r in rows)


def test_gui_signing_boundary_handles_invalid_signature_and_preserves_cancel():
    tree = ast.parse((ROOT/'src/runner/worker_event_handlers.py').read_text(encoding='utf-8'))
    finished = next(n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef) and n.name == '_finished')
    handlers = [node for node in ast.walk(finished) if isinstance(node, ast.ExceptHandler)]
    caught = next(handler for handler in handlers if 'InvalidSignature' in ast.unparse(handler.type))
    text = ast.unparse(caught)
    assert 'result = 130 if result == 130 else 1' in text
    assert 'self._expert_recovered_signed = None' in text
    assert "record_verification_failure(self, 'expert-sign'" in text
