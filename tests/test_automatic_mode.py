from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
MAIN = (ROOT / 'main.py').read_text(encoding='utf-8')


def test_automatic_mode_is_default_and_persisted_separately_from_executor_mode():
    assert "self.config.get('usage_mode', 'automatic')" in MAIN
    assert "self.config['usage_mode'] = mode" in MAIN
    assert "self.execution_mode = self.config.get('default_execution_mode', 'local')" in MAIN


def test_home_cards_route_to_existing_workflows():
    for label in ('Kurulum dosyası oluştur', 'Yeni sürüm hazırla',
                  'Hazır paketi kontrol et', 'Önceki işlemler'):
        assert label in MAIN
    assert 'self.automate.clicked.connect(self._automatic_build)' in MAIN
    assert 'self._prepare_full_draft' in MAIN
    assert "str(ROOT / 'recovery_cli.py'), 'import-package'" in MAIN
    assert 'self._open_history_page(automatic=True)' in MAIN
    assert "QLabel('Sürüm')" in MAIN
    assert 'self._suggest_version' in MAIN
    assert 'self.version.setText(value)' in MAIN


def test_automatic_workflow_tracks_planned_stages_without_leaving_home():
    automate = MAIN.split('    def _automate(', 1)[1].split('    def ', 1)[0]
    launch = MAIN.split('    def _launch(', 1)[1].split('    def ', 1)[0]
    worker_line = MAIN.split('    def _worker_line(', 1)[1].split('    def ', 1)[0]
    assert 'workflow_stages=workflow_stages' in automate
    assert 'self._workflow_stage_plan = tuple(workflow_stages or ())' in launch
    assert 'self._refresh_stage_journal()' in worker_line
    percent = MAIN.split('    def _set_stage_percentage(', 1)[1].split('    def ', 1)[0]
    assert "self.progress_stage_count.setText(f'{completed}/{total} aşama tamamlandı')" in percent
    assert 'self.operation_progress.setValue(percent)' in percent
    assert "self.operation_phase.setText(current['title'])" in worker_line
    assert 'self.stage_stack.setCurrentIndex' not in automate


def test_worker_streams_workflow_stage_output_while_process_is_running():
    worker = MAIN.split('    def run(self):', 1)[1].split('class GitHubLoginWorker', 1)[0]
    assert "child_env['PYTHONUNBUFFERED'] = '1'" in worker
    assert 'for message in process.stdout:' in worker


def test_cancel_result_and_stage_plan_reach_persistent_and_visible_summaries():
    finished = MAIN.split('    def _finished(self, result):', 1)[1].split('    def ', 1)[0]
    assert 'error=message, cancelled=result == 130' in finished
    assert 'stage_results = stage_summary' in finished
    assert 'workflow_stages)' in finished


def test_local_source_entrypoint_flows_through_auto_worker_without_ui_scan():
    choose = MAIN.split('    def _choose_local_source(', 1)[1].split('    def ', 1)[0]
    args = MAIN.split('    def _local_source_argument(', 1)[1].split('    def ', 1)[0]
    automate = MAIN.split('    def _automate(', 1)[1].split('    def ', 1)[0]
    assert "self._local_source_entries[app] = str(entry)" in choose
    assert "'--local-entrypoint', entrypoint" in args
    assert 'workflow.py' in automate
    assert 'inspect_project(' not in choose
    assert 'QFileDialog.getExistingDirectory' not in choose


def test_local_receipt_is_consumed_on_worker_and_not_dumped_to_log():
    worker_line = MAIN.split('    def _worker_line(', 1)[1].split('    def ', 1)[0]
    assert 'self.operation_log_lines.append(message)' in worker_line
    assert 'self._append_detailed_log(message)' in worker_line
    assert "receipt.get('source_type') != 'local'" in worker_line
    assert 'self._local_source_receipt = receipt' in worker_line


def test_auto_mode_signs_only_apps_with_pinned_updater_profiles():
    automate = MAIN.split('    def _automate(', 1)[1].split('    def ', 1)[0]
    assert 'from automatic_signing import signing_support' in automate
    assert 'sign_update = not check_only and signing_support(app)' in automate
    assert "'--sign-update', '--signing-config'" in automate
    assert 'key_status(SIGNING_SETTINGS, app)' in automate


def test_automatic_package_review_uses_pinned_key_and_existing_status_ui():
    import_package = MAIN.split('    def _automatic_import_package(', 1)[1].split('    def ', 1)[0]
    worker = MAIN.split('    def _worker_line(', 1)[1].split('    def ', 1)[0]
    assert "'--expected-version', self.version.text().strip()" in import_package
    assert '_release_public_key()' not in import_package
    assert 'Önceki işlem kanıtları inceleniyor' in import_package
    assert "message.startswith('PACKAGE_REVIEW_STAGE=')" in worker
    assert "'Dosya sağlamlığı doğrulanıyor'" in worker
    assert "'Güvenlik imzası kontrol ediliyor'" in worker


def test_unsupported_windows_signing_is_reported_as_unsigned():
    worker = MAIN.split('    def _worker_line(', 1)[1].split('    def ', 1)[0]
    finished = MAIN.split('    def _finished(self, result):', 1)[1].split('    def ', 1)[0]
    assert "message.startswith('AUTO_SIGNING_UNAVAILABLE=')" in worker
    assert "signing_evidence.get('status') in {'unsupported', 'skipped'}" in finished
    assert "summary += '\\n\\nİmza: '" in finished
    assert 'Windows Authenticode imzası' in finished
    assert "evidence.get('status') in {'unsupported', 'skipped'}" in worker
    assert "signing_evidence.get('status') == 'verified'" in finished


def test_supported_windows_auto_sign_requires_existing_enrolled_key_before_build():
    automate = MAIN.split('    def _automate(', 1)[1].split('    def ', 1)[0]
    assert "sign_update = not check_only and signing_support(app)" in automate
    assert 'if key_status(SIGNING_SETTINGS, app) is None:' in automate
    assert "'--sign-update', '--signing-config'" in automate
    assert 'yeni anahtar oluşturulmadı' in automate.casefold()


def test_both_modes_keep_stage_navigation_available():
    method = MAIN.split('    def _set_usage_mode(', 1)[1].split('    def ', 1)[0]
    assert 'self.nav_scroll.setVisible(not automatic)' in method
    assert 'self._update_workflow_visibility()' in method
    assert 'self._update_primary_navigation_layout()' in method
    assert "self._select_stage(0)" in method
    assert "self.stage_stack.setCurrentIndex(self.home_page_index)" in method


def test_changing_project_keeps_automatic_home_visible():
    method = MAIN.split('    def _update_category_workflow(self):', 1)[1].split('    def ', 1)[0]
    assert "getattr(self, 'usage_mode', 'manual') == 'automatic'" in method
    assert 'self.stage_stack.setCurrentIndex(self.home_page_index)' in method
    assert 'self.mode_switch.setVisible(not extension and not automatic)' in method
    assert 'self.mode_summary.setVisible(not extension and not automatic)' in method


def test_settings_return_to_automatic_home():
    method = MAIN.split('    def _close_settings(self):', 1)[1].split('    def ', 1)[0]
    assert "if self.usage_mode == 'automatic':" in method
    assert 'self.stage_stack.setCurrentIndex(self.home_page_index)' in method