"""Release Center PR journal events and compact layout contracts."""
from pathlib import Path
from source_pr_stage_feedback import stage_footer, source_pr_step_for_worker

ROOT = Path(__file__).resolve().parents[1]


def test_pr_preview_steps_preserve_order_and_domain():
    assert [source_pr_step_for_worker(i, uploading=False) for i in range(1, 5)] == [2, 2, 3, 3]
    assert source_pr_step_for_worker(5, uploading=False) is None
    assert [source_pr_step_for_worker(i, uploading=True) for i in range(1, 4)] == [2, 4, 4]
    assert source_pr_step_for_worker(4, uploading=True) is None


def test_footer_follows_current_stage_not_previous_completion():
    rows = [dict(title='Kaynak hazır', status='Tamamlandı'),
            dict(title='GitHub farkı karşılaştır', status='Çalışıyor'),
            dict(title='Taslak PR', status='Bekliyor')]
    assert stage_footer(rows) == 'GitHub farkı karşılaştır · devam ediyor'
    rows[1]['status'] = 'Tamamlandı'
    assert stage_footer(rows) == 'GitHub farkı karşılaştır · tamamlandı'
    rows[2]['status'] = 'Başarısız'
    assert stage_footer(rows) == 'Taslak PR · başarısız'


def test_footer_no_fake_success_when_unobserved():
    assert 'bekleniyor' in stage_footer([dict(title='Doğrula', status='Bekliyor')])
    assert 'başarıyla' not in stage_footer([dict(title='Doğrula', status='Bekliyor')], outcome=0)


def test_source_stage_journal_is_bound_to_live_worker_events():
    panel = (ROOT / 'packpilot_core/ui/release_center_source_mixin.py').read_text(encoding='utf-8')
    worker = (ROOT / 'src/runner/worker_event_handlers.py').read_text(encoding='utf-8')
    main = (ROOT / 'packpilot_core/ui/journal_progress_mixin.py').read_text(encoding='utf-8')
    assert 'def observe_source_pr_worker_step(' in panel
    assert 'def source_pr_preview_verified(' in panel
    assert 'def source_pr_draft_verified(' in panel
    assert 'panel.observe_source_pr_worker_step(number, self.operation_description)' in worker
    assert 'panel.source_pr_preview_verified()' in worker
    assert 'panel.source_pr_draft_verified()' in worker
    assert "getattr(self, 'operation_kind', None) == 'github_source_pr'" in main
    assert 'stage_footer(' in main


def test_compact_repo_verification_stacks_and_does_not_expand_buttons():
    panel = (ROOT / 'packpilot_core/ui/release_center_source_mixin.py').read_text(encoding='utf-8') + (ROOT / 'packpilot_core/ui/release_center_tabs_mixin.py').read_text(encoding='utf-8')
    assert 'self.source_target_row.setDirection(direction)' in panel
    assert "self.source_repo_verify_button.setProperty('skipButtonStandardization', True)" in panel
    assert 'self.source_repo_verify_button.setFixedWidth(106)' in panel
    assert 'self.source_repo_verification_status.setMinimumWidth(0)' in panel


def test_validated_dots_only_not_ui_clicks():
    panel = (ROOT / 'packpilot_core/ui/release_center_source_mixin.py').read_text(encoding='utf-8')
    assert "dot.setProperty('verifiedStep', index in getattr(self, '_source_flow_verified', set()))" in panel
    assert 'self._source_flow_verified.add(2)' in panel
    assert 'self._source_flow_verified.add(3)' in panel
    assert 'self._source_flow_verified.add(4)' in panel


def test_source_pr_does_not_restore_previous_expert_release_substeps():
    worker = (ROOT / 'src/runner/worker_event_handlers.py').read_text(encoding='utf-8')
    assert "route in changed_routes\n                        and getattr(self, 'operation_kind', None) != 'github_source_pr'" in worker


def test_windows_long_git_add_fix_is_retained():
    source = (ROOT / 'src/github/local_github_pr.py').read_text(encoding='utf-8')
    assert 'def stage_git_paths(' in source
    assert 'budget = 6000' in source
    assert 'len(batch) >= 64' in source
