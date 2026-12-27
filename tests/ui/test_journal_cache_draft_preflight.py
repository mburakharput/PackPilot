"""r327: connected automatic/expert draft preflight and section-level journal."""
from tests.helpers.paths import contract_anchor
from ui_contract_sources import read_window_sources
import ast
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def text(name):
    result = (ROOT / name).read_text('utf8')
    ast.parse(result)
    return result


def test_local_tests_and_builds_do_not_wait_for_release_listing():
    main = read_window_sources(contract_anchor(__file__))
    automatic = main.split('    def _automatic_source_ready(', 1)[1].split('    def _continue_automatic_build(', 1)[0]
    expert = main.split('    def _run_expert_action(', 1)[1].split('    def _check_expert_source(', 1)[0]
    assert 'begin_tests()' in automatic
    assert '_check_existing_draft_then_continue(' not in automatic
    assert '_check_existing_draft_then_continue(' not in expert
    assert "return self._start_expert_stage_package()" in expert
    assert "'--test-only', '--authorized'" in expert


def test_draft_preflight_is_async_and_only_publishes_after_approval():
    main = read_window_sources(contract_anchor(__file__))
    worker = text('src/release/draft_resume_preflight.py')
    assert 'DraftResumeWorker(app, version, ROOT, self)' in main
    assert 'worker.start()' in main
    assert 'QMessageBox.question(self, \'Mevcut taslaktan devam et\'' in main
    assert 'require_reviewed_candidate(job, app=app, version=version)' in main
    assert 'adopt_job(self._release_session, job, app)' in main
    assert 'self._publish_release_job()' in main
    assert 'list_versions(self.app)' in worker
    assert 'resumable_drafts(self.app, self.version, records,' in worker


def test_each_section_is_scoped_to_active_work_and_full_log_continues():
    main = read_window_sources(contract_anchor(__file__))
    worker = text('src/runner/worker_operation_start.py')
    assert 'section_for_operation(' in main
    assert 'stages = compose(' not in main.split('    def _refresh_stage_journal(',1)[1].split('    def _render_overall_progress(',1)[0]
    assert "automatic_plan.get('phase') in ('test', 'build')" in worker
    assert 'self._automatic_full_log_history' in worker


def test_cached_navigation_preserves_source_preview_and_manual_refresh():
    from ui_contract_sources import read_release_sources
    panel = read_release_sources(contract_anchor(__file__))
    main = read_window_sources(contract_anchor(__file__))
    assert 'panel.refresh(force=False)' in main
    assert "getattr(self, '_navigation_cache_ready', False)" in panel
    assert "getattr(self, '_source_preview_signature', None) == signature" in panel
    assert 'def refresh(self, *, force=True):' in panel
    assert 'self.refresh_source_intelligence(force=changed)' in panel


def test_source_discovery_reuse_does_not_bypass_backend_tests():
    main = read_window_sources(contract_anchor(__file__))
    section = main.split('    def _start_automatic_stages(',1)[1].split('    def _remember_automatic_build(',1)[0]
    assert 'same_profile' in section
    assert 'self._automatic_source_ready(context)' in section
    assert 'self._check_expert_source()' in section
    assert "self._run_expert_action('test')" in main
    assert 'can_reuse_verified_test(' in main
    assert 'matching_test_evidence(' in text('src/release/automatic_workflow_state.py')


def test_section_classification():
    from automatic_section_journal import section_for_operation
    assert section_for_operation('Proje testlerini çalıştır') == 'Test Merkezi'
    assert section_for_operation('Kurulum EXE oluştur', pending={'phase':'build'}) == 'Derleme ve Paketleme'
    assert section_for_operation('GitHub yayın doğrulama') == 'GitHub Yayını'
    assert section_for_operation('Kaynakları kontrol et') == 'Kaynakları Hazırlama'


def test_remote_draft_must_match_recorded_owned_job(monkeypatch, tmp_path):
    import release_center_jobs, release_draft_recovery
    from draft_resume_preflight import resumable_drafts
    monkeypatch.setattr(release_center_jobs, 'list_managed_jobs',
                        lambda directory, app: [{'app':app,'version':'1.3.26','path':'safe'}])
    monkeypatch.setattr(release_draft_recovery, 'matching_jobs',
                        lambda jobs, remote, reader: ['safe'] if remote['tag'] == 'Safe-v1.3.26' else [])
    records = [
        dict(draft=True,version='1.3.26',tag='Safe-v1.3.26'),
        dict(draft=False,version='1.3.26',tag='Unsafe-v1.3.26'),
        dict(draft=True,version='1.3.25',tag='Safe-v1.3.25')]
    result = resumable_drafts('test-app', '1.3.26', records,
                              tmp_path/'Jobs', read_state=lambda p: {})
    assert result == [(records[0], ['safe'])]
    assert resumable_drafts('test-app', '', records, tmp_path/'Jobs') == []


def test_discovery_fingerprint_rechecks_contents_and_refuses_symlinks(tmp_path):
    from source_discovery_fingerprint import local_fingerprint
    source = tmp_path/'project'
    source.mkdir()
    target = source/'app.py'
    target.write_text('print(1)')
    one = local_fingerprint(source)
    assert len(one) == 64
    target.write_text('print(2)')
    assert local_fingerprint(source) != one
    outside = tmp_path/'outside'
    outside.write_text('secret')
    (source/'link').symlink_to(outside)
    assert local_fingerprint(source) is None
