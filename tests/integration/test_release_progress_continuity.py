from release_progress_ui import release_stage_heading, release_approval_heading
from universal_release import DRAFT_STAGES, PUBLISH_STAGES


def test_draft_footer_follows_only_real_backend_steps():
    for n, title in enumerate(DRAFT_STAGES, 1):
        assert release_stage_heading(f"[{n}] {title}", DRAFT_STAGES) == title
    assert release_stage_heading("[3] yanlış işlem", DRAFT_STAGES) is None
    assert release_stage_heading("[8] Uydurulmuş adım", DRAFT_STAGES) is None
    assert release_stage_heading("PAKET_HATASI=Kayıt eksik", DRAFT_STAGES) is None


def test_publish_footer_follows_exact_stage_order():
    for n, title in enumerate(PUBLISH_STAGES, 1):
        assert release_stage_heading(f"[{n}] {title}", PUBLISH_STAGES) == title
    assert release_stage_heading(f"[1] {PUBLISH_STAGES[0]}", DRAFT_STAGES) is None


def test_approval_footer_is_status_not_success_authority():
    assert release_approval_heading("İşlem bekleniyor", "Son yayın onayı bekleniyor") == "Son yayın onayı bekleniyor"
    assert release_approval_heading("Tamamlandı", "Son yayın onayı açıkça verildi") == "Son yayın onayı açıkça verildi"
    assert release_approval_heading("Durduruldu", "Yayın türü seçilmedi") == "Yayın türü seçilmedi"
    assert release_approval_heading("Onaylı", "foo") is None


def test_gui_consumes_stage_and_approval_without_granting_publication():
    events = (__import__('pathlib').Path(__file__).resolve().parents[2] / 'src/runner/worker_event_handlers.py').read_text(encoding='utf-8')
    approval = (__import__('pathlib').Path(__file__).resolve().parents[2] / 'src/release/workflow_substep_journal.py').read_text(encoding='utf-8')
    assert "release_stage_heading(message, getattr(self, '_workflow_stage_plan', ()))" in events
    assert 'self.progress_phase_title.setText(heading)' in events
    assert 'release_approval_heading(state, label)' in approval
    assert 'target.progress_phase_title.setText(heading)' in approval


def test_verified_publish_closes_last_stage_and_updates_footer():
    from release_progress_ui import verified_release_completion
    import json
    target = ('mburakharput/Software-Releases', 'PackPilot-v1.3.27')
    receipt = {'verified': True, 'draft': False, 'app': 'packpilot', 'version': '1.3.27',
               'repository': target[0], 'tag': target[1]}
    messages = [f'[1] {PUBLISH_STAGES[0]}',
                'UNIVERSAL_RELEASE_VERIFIED=' + json.dumps(receipt)]
    result = verified_release_completion(messages, app='packpilot', version='1.3.27',
                                         target=target, draft=False, stages=PUBLISH_STAGES)
    assert result['heading'] == 'Sürüm yayımlandı ve doğrulandı'
    assert len(result['stages']) == 5
    assert all(x['status'] == 'Tamamlandı' for x in result['stages'])
    assert result['stages'][-1]['number'] == 5


def test_missing_or_mismatched_release_receipt_never_paints_green():
    from release_progress_ui import verified_release_completion
    import json
    target = ('mburakharput/Software-Releases', 'PackPilot-v1.3.27')
    data = {'verified': True, 'draft': False, 'app': 'packpilot', 'version': '1.3.27',
            'repository': target[0], 'tag': target[1]}
    for altered in ([], ['UNIVERSAL_RELEASE_VERIFIED=' + json.dumps({**data, 'verified': False})],
                    ['UNIVERSAL_RELEASE_VERIFIED=' + json.dumps({**data, 'tag': 'wrong'})],
                    ['UNIVERSAL_RELEASE_VERIFIED=' + json.dumps({**data, 'draft': True})]):
        assert verified_release_completion(altered, app='packpilot', version='1.3.27',
                   target=target, draft=False, stages=PUBLISH_STAGES) is None


def test_fixed_release_rows_follow_the_bound_receipt_across_worker_sessions():
    import json
    from release_progress_ui import verified_release_completion
    from workflow_substep_journal import SubstepLedger
    from automatic_active_stage_journal import compact_snapshot

    target = ('owner/releases', 'PackPilot-v1.3.28')
    def close(**fields):
        receipt = dict(app='packpilot', version='1.3.28', repository=target[0],
                       tag=target[1], verified=True, **fields)
        return verified_release_completion(
            ['UNIVERSAL_RELEASE_VERIFIED=' + json.dumps(receipt)], app='packpilot',
            version='1.3.28', target=target, draft=fields['draft'],
            stages=DRAFT_STAGES if fields['draft'] else PUBLISH_STAGES)['substeps']

    assert set(close(draft=True)) == {'target', 'draft'}
    assert set(close(draft=False)) == {'target', 'verify'}
    windows = {'status': 'verified', 'artifact_sha256': 'a' * 64}
    for first in (True, False):
        rows = close(draft=False, first_release=first, windows_test=windows)
        ledger = SubstepLedger()
        for key, detail in rows.items():
            ledger.set('expert-release', key, 'Tamamlandı', detail)
        visible = compact_snapshot(ledger, 'expert-release')['rows']
        assert [item['status'] for item in visible] == ['Tamamlandı'] * 5
        assert rows['mode'] == ('İlk yayın' if first else 'Güncelleme')
    assert 'draft' not in close(draft=False, first_release=True, reconciled=True, windows_test=windows)


def test_gui_finalization_sets_receipt_based_footer_and_clears_stale_context():
    from pathlib import Path
    events = (Path(__file__).resolve().parents[2] / 'src/runner/worker_event_handlers.py').read_text(encoding='utf8')
    start = (Path(__file__).resolve().parents[2] / 'src/runner/worker_operation_start.py').read_text(encoding='utf8')
    main = (Path(__file__).resolve().parents[2] / 'packpilot_core/ui/journal_progress_mixin.py').read_text(encoding='utf8')
    assert "self.progress_phase_title.setText(release_close['heading'])" in events
    assert 'self._release_verified_completion = release_close' in events
    assert 'self._release_verified_completion = None' in start
    assert "stages = verified['stages']" in main
