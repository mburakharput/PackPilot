from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
MAIN = "\n".join(
    (ROOT / filename).read_text(encoding="utf-8-sig")
    for filename in ('packpilot_core/ui/background_workers.py', 'packpilot_core/ui/automatic_mode_mixin.py',
                     'packpilot_core/ui/settings_github_mixin.py', 'packpilot_core/ui/expert_source_mixin.py', 'main.py', 'src/ui/expert_stage_controls.py', 'src/ui/main_page_builders.py', 'src/publishing/release_workflow_actions.py', 'src/runner/worker_event_handlers.py', 'src/runner/worker_operation_start.py', 'src/runner/worker_result_details.py')
)
WORKER = (ROOT / 'src/runner/worker_event_handlers.py').read_text(encoding='utf-8')
PAGE = (ROOT / 'src/ui/main_page_builders.py').read_text(encoding='utf-8')
WORKFLOW = (ROOT / 'src/ui/main_workflow_actions.py').read_text(encoding='utf-8')
WORKER_START = (ROOT / 'src/runner/worker_operation_start.py').read_text(encoding='utf-8')
RESULT_DETAILS = (ROOT / 'src/runner/worker_result_details.py').read_text(encoding='utf-8')


def test_automatic_mode_is_default_and_persisted_separately_from_executor_mode():
    assert "self.config.get('usage_mode', 'automatic')" in MAIN
    assert "self.config['usage_mode'] = mode" in MAIN
    assert "self.execution_mode = self.config.get('default_execution_mode', 'local')" in MAIN


def test_automatic_continues_with_shared_builder_only_after_matching_test():
    from types import SimpleNamespace
    from unittest.mock import Mock
    from main import MainWindow

    context = (None, 'github', 'owner/project')
    pending = {'context': context, 'phase': 'test', 'release': True, 'version': '1.3.29'}
    host = SimpleNamespace(
        version=SimpleNamespace(text=lambda: '1.3.29'),
        _expert_profile_context=lambda: context,
        _expert_source_commit='tested-commit',
        _expert_last_test=(context, 'tested-commit', 1),
        _start_expert_stage_package=Mock(),
        thread=None,
    )
    MainWindow._continue_automatic_build(host, pending)
    host._start_expert_stage_package.assert_not_called()
    host._expert_last_test = (context, 'older-commit', 0)
    MainWindow._continue_automatic_build(host, pending)
    host._start_expert_stage_package.assert_not_called()
    host._expert_last_test = (context, 'tested-commit', 0)
    MainWindow._continue_automatic_build(host, pending)
    host._start_expert_stage_package.assert_called_once_with(automatic=True)


def test_automatic_publication_uses_verified_approval_without_second_prompt(tmp_path, monkeypatch):
    from types import SimpleNamespace
    from unittest.mock import Mock
    import recovery_storage
    import release_preparation_dialog as dialog
    import universal_release

    package = {'artifact': tmp_path / 'PackPilot.exe', 'receipt': tmp_path / 'receipt.json',
               'destination': object(), 'app': 'PackPilot', 'version': '1.3.25'}
    approval = 'PUBLISH owner/release v1.3.25 verified-digest'
    context = {'profile': str(tmp_path / 'profile.json'), 'key': str(tmp_path / 'key.pem'),
               'universal_approval': approval, 'evidence': 'test.json',
               'signature': 'test.sig', 'test_key': 'test.pem'}
    host = SimpleNamespace(config={}, _save_config=Mock())
    monkeypatch.setattr(universal_release, 'load_profile', lambda *a, **k: {'trusted_fingerprint': 'verified'})
    monkeypatch.setattr(universal_release, 'trusted_public', Mock())
    monkeypatch.setattr(recovery_storage, 'read', lambda _path: {'delivery': {}})
    prompt = Mock(side_effect=AssertionError('Extra publication prompt'))
    launch = Mock(return_value=True)
    monkeypatch.setattr(dialog, 'ask_publication_approval', prompt)
    monkeypatch.setattr(dialog, 'launch', launch)
    monkeypatch.setattr(dialog, 'check_update_available', lambda *_: True)
    monkeypatch.setattr(dialog, 'publication_windows_test_args',
                        lambda *_: ['--test-evidence', 'test.json', '--test-signature', 'test.sig',
                                    '--trusted-test-key', 'test.pem'])

    assert dialog.start_universal(host, tmp_path, tmp_path / 'signing.json', package, context,
                                  'universal-publish', automatic_first_release=False)
    options = launch.call_args.args[4]
    assert options[options.index('--approval') + 1] == approval
    assert options[-6:] == ['--test-evidence', 'test.json', '--test-signature', 'test.sig',
                            '--trusted-test-key', 'test.pem']
    assert dialog.start_universal(host, tmp_path, tmp_path / 'signing.json', package, context,
                                  'universal-publish', automatic_first_release=True)
    options = launch.call_args.args[4]
    assert options[options.index('--approval') + 1] == 'PUBLISH FIRST owner/release v1.3.25 verified-digest'
    assert '--first-release' in options
    prompt.assert_not_called()


def test_home_cards_route_to_existing_workflows():
    for label in ('Kurulum dosyası oluştur', 'Yeni sürüm hazırla',
                  'Hazır paketi kontrol et', 'Önceki işlemler'):
        assert label in MAIN
    assert 'self._automatic_build, QStyle.SP_DialogSaveButton' in PAGE
    assert 'button.clicked.connect(handler)' in PAGE
    assert "str(ROOT / 'src' / 'publishing' / 'recovery_cli.py'), 'import-package'" in MAIN
    assert 'self._open_history_page(automatic=True)' in MAIN
    assert "QLabel('Hedef sürüm')" in MAIN
    assert 'self._suggest_version' in MAIN
    assert 'self.version.setText(value)' in MAIN


def test_automatic_workflow_tracks_planned_stages_without_leaving_home():
    automate = MAIN.split('    def _check_registered_source(', 1)[1].split('    def ', 1)[0]
    worker_line = WORKER.split('    def _worker_line(', 1)[1].split('    def ', 1)[0]
    # The registered-source button now delegates to the Expert Source check.
    # It does not launch a package operation or claim a completed test stage.
    assert 'return self._check_expert_source()' in automate
    expert_check = MAIN.split('    def _check_expert_source(', 1)[1].split('    def ', 1)[0]
    assert 'self._expert_source_check_requested = context' in expert_check
    assert 'self._refresh_expert_profile(force=True)' in expert_check
    assert 'self._launch(' not in automate
    assert 'self._workflow_stage_plan = tuple(workflow_stages or ())' in WORKER_START
    assert 'self._refresh_stage_journal()' in worker_line
    percent = MAIN.split('    def _set_stage_percentage(', 1)[1].split('    def ', 1)[0]
    assert "self.progress_stage_count.setText(f'{completed}/{total} tamamlandı')" in percent
    assert '(completed * 100 // total)' not in percent
    assert 'self._render_overall_progress()' in percent
    assert "self.operation_phase.setText(current['title'])" in worker_line
    assert 'self.stage_stack.setCurrentIndex' not in automate


def test_worker_streams_workflow_stage_output_while_process_is_running():
    worker = MAIN.split('    def run(self):', 1)[1].split('class GitHubLoginWorker', 1)[0]
    from worker_launch_plan import prepare_worker_launch
    launch_source = (Path(__file__).resolve().parents[1] / 'src/runner/worker_launch_plan.py').read_text(encoding='utf-8')
    assert "environment['PYTHONUNBUFFERED'] = '1'" in launch_source
    assert 'prepare_worker_launch(' in worker
    assert 'for message in process.stdout:' in worker


def test_cancel_result_and_stage_plan_reach_persistent_and_visible_summaries(tmp_path):
    """Verify actual persisted statuses rather than a specific source-code string."""
    import ast
    from common_operation_queue import OperationQueue

    tree = ast.parse(WORKER)
    finished = next(node for node in ast.walk(tree)
                    if isinstance(node, ast.FunctionDef) and node.name == '_finished')
    calls = [node for node in ast.walk(finished)
             if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)
             and node.func.attr == 'record_external_result']
    assert len(calls) == 1
    keywords = {keyword.arg: keyword.value for keyword in calls[0].keywords}
    assert {'error', 'cancelled', 'source_evidence', 'signing_evidence'} <= keywords.keys()
    assert 'result == 130' in ast.unparse(keywords['cancelled'])
    assert 'PAKET_HATASI=' in ast.unparse(keywords['error'])
    finished_source = ast.get_source_segment(WORKER, finished)
    assert 'stage_results = stage_summary' in finished_source
    assert 'workflow_stages=workflow_stages, preserve_titles=preserve_titles,' in finished_source

    queue_path = tmp_path / 'history.json'
    queue = OperationQueue(queue_path)
    failed_id = queue.record_external_result(
        'sample-app', 'main-source-test', False, ['source', 'test'],
        error='Test başarısız: kritik doğrulama')
    cancelled_id = queue.record_external_result(
        'sample-app', 'main-source-test', False, ['source', 'test'],
        error='Kullanıcı tarafından durduruldu', cancelled=True)
    successful_id = queue.record_external_result(
        'sample-app', 'main-source-test', True, ['source', 'test'])
    records = {item['id']: item for item in OperationQueue(queue_path).list()}
    assert records[failed_id]['status'] == 'failed'
    assert records[failed_id]['error'] == 'Test başarısız: kritik doğrulama'
    assert records[failed_id]['completed'] == []
    assert records[cancelled_id]['status'] == 'cancelled'
    assert records[cancelled_id]['error'] == 'Kullanıcı tarafından durduruldu'
    assert records[cancelled_id]['completed'] == []
    assert records[successful_id]['status'] == 'completed'
    assert records[successful_id]['error'] is None
    assert records[successful_id]['completed'] == ['source', 'test']


def test_local_source_entrypoint_flows_through_auto_worker_without_ui_scan():
    select = MAIN.split('    def _accept_automatic_local_source(', 1)[1].split('    def ', 1)[0]
    args = MAIN.split('    def _local_source_argument(', 1)[1].split('    def ', 1)[0]
    automate = MAIN.split('    def _check_registered_source(', 1)[1].split('    def ', 1)[0]
    assert 'self._local_source_entries[app] = str(entrypoint)' in select
    assert "'--local-entrypoint', entrypoint" in args
    assert 'self._check_expert_source()' in automate
    assert 'inspect_project(' not in select
    assert 'QFileDialog.getExistingDirectory' not in select


def test_automatic_local_source_uses_one_visible_picker_and_safe_drop_target():
    segment = PAGE.split('    def _build_automatic_home(', 1)[1].split('    def _refresh_automatic_home(', 1)[0]
    assert "QPushButton('Kaynak dosyası seç…')" in segment
    assert 'AutomaticSourceDropField()' in segment
    assert 'AutomaticSourceDropPage()' in segment
    assert 'self.automatic_folder_browse' not in segment
    assert 'sourceDropped.connect(self._accept_automatic_local_source)' in segment


def test_local_receipt_is_consumed_on_worker_and_not_dumped_to_log():
    worker_line = WORKER.split('    def _worker_line(', 1)[1].split('    def ', 1)[0]
    assert 'self.operation_log_lines.append(message)' in worker_line
    assert 'self._append_detailed_log(message)' in worker_line
    assert "receipt.get('source_type') != 'local'" in worker_line
    assert 'self._local_source_receipt = receipt' in worker_line


def test_registered_source_check_does_not_start_a_build_or_update_signing():
    check = MAIN.split('    def _check_registered_source(', 1)[1].split('    def ', 1)[0]
    assert 'self._check_expert_source()' in check
    assert '--release-review' not in check
    assert '--sign-update' not in check


def test_automatic_package_review_uses_pinned_key_and_existing_status_ui():
    import_package = MAIN.split('    def _automatic_import_package(', 1)[1].split('    def ', 1)[0]
    worker = WORKER.split('    def _worker_line(', 1)[1].split('    def ', 1)[0]
    assert "'--expected-version', self.version.text().strip()" in import_package
    assert '_release_public_key()' not in import_package
    assert 'Önceki işlem kanıtları inceleniyor' in import_package
    assert "message.startswith('PACKAGE_REVIEW_STAGE=')" in worker
    assert "'Dosya sağlamlığı doğrulanıyor'" in worker
    assert "'Güvenlik imzası kontrol ediliyor'" in worker


def test_unsupported_windows_signing_is_reported_as_unsigned():
    worker = WORKER.split('    def _worker_line(', 1)[1].split('    def ', 1)[0]
    assert "message.startswith('AUTO_SIGNING_UNAVAILABLE=')" in worker
    assert "signing_evidence.get('status') in {'unsupported', 'skipped'}" in RESULT_DETAILS
    assert "summary += '\\n\\nİmza: '" in RESULT_DETAILS
    assert 'Windows Authenticode imzası' in RESULT_DETAILS
    assert "evidence.get('status') in {'unsupported', 'skipped'}" in worker
    assert "signing_evidence.get('status') == 'verified'" in RESULT_DETAILS


def test_automatic_setup_enters_common_pipeline_before_release_preparation():
    automatic = MAIN.split('    def _automatic_prepare_publish(', 1)[1].split('    def ', 1)[0]
    assert 'self._start_automatic_stages(release=True)' in automatic
    assert 'self._offer_automatic_release_preparation(' in MAIN


def test_both_modes_keep_stage_navigation_available():
    method = MAIN.split('    def _set_usage_mode(', 1)[1].split('    def ', 1)[0]
    assert 'self.nav_scroll.setVisible(not automatic)' in method
    assert 'self._update_workflow_visibility()' in method
    assert 'self._update_primary_navigation_layout()' in method
    assert "self._select_stage(0)" in method
    assert "self.stage_stack.setCurrentIndex(self.home_page_index)" in method


def test_changing_project_keeps_automatic_home_visible():
    method = WORKFLOW.split('    def _update_category_workflow(self):', 1)[1].split('    def ', 1)[0]
    assert "getattr(self, 'usage_mode', 'manual') == 'automatic'" in method
    assert 'self.stage_stack.setCurrentIndex(self.home_page_index)' in method
    assert 'self.mode_switch.setVisible(not extension and not automatic)' in method
    assert 'self.mode_summary.hide()' in method


def test_settings_return_to_automatic_home():
    method = MAIN.split('    def _close_settings(self):', 1)[1].split('    def ', 1)[0]
    assert 'self._open_dashboard()' in method
