"""Initialize a desktop operation and connect its existing Qt worker lifecycle.

The caller supplies the PackageWorker class to avoid importing main.py or
creating a second PackageWorker when PackPilot starts as __main__.
The GUI thread still owns the state, signals, cancellation and permissions.
"""
import sys
import time
from pathlib import Path
from PySide6.QtCore import QTimer, QThread, Qt
from catalog import APPLICATIONS

ROOT = Path(__file__).resolve().parents[2]
OPERATION_STATE = (Path.home() / '.package-pilotage' / 'local-state'
                   if getattr(sys, 'frozen', False) else ROOT / 'local-state')

def start_operation(self, command, description, *, worker_class, workflow_stages=None, extra_env=None, release_app=None):
        from worker_operation_classification import classify_operation
        operation = classify_operation(command, ROOT)
        generic, tool_diagnostics = operation.generic, operation.tool_diagnostics
        if not (generic or tool_diagnostics or release_app) and not self._require_application():
            return
        if self.thread is not None:
            self.log.appendPlainText('Önce çalışan işlemin tamamlanmasını bekleyin.')
            return
        self._project_retry_command = tuple(command)
        if (self._ready_package_pending is not None
                and tuple(command) != self._ready_package_pending['command']):
            self._ready_package_pending = None
        self.result_ready_package_button.hide()
        if hasattr(self, 'result_launch_button'):
            self.result_launch_button.hide()
        self._verified_result_exe = None
        self._required_project_file = None
        self._required_project_fields = ()
        self.result_input_button.hide()
        self._awaiting_project_input = False
        self._packaging_technology = ''
        self._active_work_detail = None
        self._source_test_running = False
        from operation_feedback import Feedback
        self.feedback = Feedback(OPERATION_STATE / 'operations.json')
        self.operation_app = ('generic-project' if generic else 'system-tools' if tool_diagnostics
                              else release_app or APPLICATIONS[self.app_choice.currentText()])
        self._operation_control = None
        self._operation_pause_requested = False
        try:
            self.feedback.start(self.operation_app, description)
        except ValueError as exc:
            self.log.appendPlainText(str(exc))
            return
        from safe_cancel_policy import can_cancel
        self._current_cancel_allowed = can_cancel(command, ROOT)
        self._workflow_cancel_file = None
        if len(command) > 1 and Path(str(command[1])) in {ROOT / 'src' / 'release' / 'workflow.py', ROOT / 'src' / 'release' / 'local_delivery.py', ROOT / 'src' / 'packaging' / 'generic_exe.py',
                                                        ROOT / 'src' / 'release' / 'automatic_draft_pipeline.py', ROOT / 'src' / 'release' / 'ready_package_pipeline.py'}:
            import uuid
            self._workflow_cancel_file = OPERATION_STATE / ('cancel-' + uuid.uuid4().hex)
            command = list(command) + ['--cancel-file', str(self._workflow_cancel_file)]
            self._current_cancel_allowed = True
            from operation_control import Control
            self._operation_control = Control.create(OPERATION_STATE / 'controls', self.operation_app)
        if generic:
            self._input_response_file = self._workflow_cancel_file.with_suffix('.input.json')
            command = list(command) + ['--input-response-file', str(self._input_response_file)]
        # Check-only workflows deliberately produce no installer. Keep their
        # result distinct from a build with a missing output artifact.
        program = operation.program
        self.progress_phase_title.setText(operation.phase_title)
        self.progress_phase_title.show()
        self.progress_status.clear()
        self.progress_status.hide()  # No duplicate 'starting' / 'preparing' status.
        self.progress_stage_count.show()
        self._overall_progress = None
        self._final_overall_percent = 0
        self._final_stage_percent = (None, None)
        self._expert_test_only = operation.test_only
        if program == 'generic_exe.py' and not self._expert_test_only:
            self._remember_packaging_source(command)
            from overall_progress import OverallProgress, profile_key
            self._overall_profile_key = profile_key(command)
            history = self.config.get('packaging_duration_profiles', {}).get(self._overall_profile_key)
            self.progress_status.setText('')
            self._overall_progress = OverallProgress(history)
            if not hasattr(self, '_overall_progress_timer'):
                self._overall_progress_timer = QTimer(self)
                self._overall_progress_timer.setInterval(500)
                self._overall_progress_timer.timeout.connect(self._render_overall_progress)
            self._overall_progress_timer.start()
        self._measured_progress = None
        self._journal_measured_substeps = {}
        self._cleanup_detail = None
        # Every new build/test attempt invalidates prior forward-navigation
        # evidence until its actual completion is verified again.
        if generic:
            self._expert_build_verified_context = None
            self._expert_build_verified_result = None
            self._expert_build_verified_version = None
            self._expert_sign_verified_context = None
        if self.usage_mode == 'automatic':
            from automatic_stage_session import begin_automatic_session
            begin_automatic_session(self, description, operation.kind,
                                    getattr(self, '_automatic_stages', None))
        self.operation_kind = operation.kind
        self._record_main_workflow = operation.record_main_workflow
        self._local_delivery_mode = operation.local_delivery_mode
        self._local_delivery_build_only = operation.local_delivery_build_only
        self._local_delivery_cleanup = operation.local_delivery_cleanup
        self._generic_managed_required = operation.generic_managed_required
        self._source_recipe_prompted = False
        self._candidate_draft_result = None
        self.operation_description = description
        self._journal_cleanup_generation += 1  # Invalidate a previous run's 30-second expiry.
        # A new real operation automatically reveals the journal on any page.
        # The user may still hide it afterwards without stopping the work.
        self._journal_open = True
        # Preserve detailed evidence between automatic build → draft → publish jobs.
        # This history is presentation-only, never submitted as worker verification.
        automatic_plan = getattr(self, '_automatic_stages', None)
        in_automatic_chain = (self.usage_mode == 'automatic' and
                              isinstance(automatic_plan, dict) and
                              automatic_plan.get('phase') in ('test', 'build'))
        is_release_continuation = bool(
            getattr(self, '_automatic_release_journal_pending_launch', False)
            or (in_automatic_chain and getattr(self, 'operation_log_lines', ())))
        if self.usage_mode == 'automatic' and is_release_continuation:
            self._automatic_full_log_history = [
                *getattr(self, '_automatic_full_log_history', ()),
                *getattr(self, 'operation_log_lines', ()),
                '--- Sonraki otomatik işlem: ' + description + ' ---']
        else:
            self._automatic_full_log_history = (
                list(getattr(self, '_source_inspection_events', ()))
                if self.usage_mode == 'automatic' else [])
        # Only a release continuation may reuse completed automatic stages.
        # Every unrelated job clears the display-only continuity context.
        if not self.__dict__.pop('_automatic_release_journal_pending_launch', False):
            self._automatic_release_journal_prefix = ()
            self._automatic_release_journal_waiting = None
            self.__dict__.pop('_automatic_release_journal_next_prefix', None)
        self._release_verified_completion = None
        self._release_decision_journal_active = False
        self._release_journal_verification_failed = False
        self._automatic_release_journal_preparing = False
        self._workflow_stage_plan = tuple(workflow_stages or ())
        self._external_sign_journal_active = (operation.kind == 'local_sign' and '--external-journal' in command)
        self._expert_build_operation_context = None
        if generic and not self._expert_test_only and hasattr(self, 'expert_profile_inputs'):
            context = self._expert_profile_context()
            option = '--source' if context[1] == 'computer' else '--github'
            if context[2] and option in command:
                actual = str(command[command.index(option) + 1])
                if actual == context[2] or (option == '--github' and actual.casefold() == context[2].casefold()):
                    self._expert_build_operation_context = context
        self.journal_stage_panel.hide()
        self._release_review_requested = '--release-review' in command
        self._local_source_receipt = None
        self._signing_evidence = None
        self._release_readiness = None
        self.operation_started_at = time.time()
        self.operation_description = description
        self._test_progress_snapshot = None
        self._project_test_duration = None
        self._project_test_started_at = None
        # A user-driven external signature starts *before* the worker: file,
        # identity, key and user approval are real GUI steps. Preserve that
        # journal instead of resetting it when the signer subprocess starts.
        preflight = self.__dict__.pop('_external_sign_preflight_history', None)
        if (getattr(self, '_external_sign_journal_active', False)
                and '--external-preflight-ui' in command
                and isinstance(preflight, list)
                and preflight == list(getattr(self, 'operation_log_lines', ()) )[:len(preflight)]
                and preflight):
            self.operation_log_lines = list(preflight)
        else:
            self.operation_log_lines = []
        self._summary_log_lines.clear()
        self._pending_log_lines.clear()
        self._log_flush_scheduled = False
        self.operation_output_dir = self._output_destination(self.operation_app)
        current_page = self.stage_stack.currentWidget()
        if current_page is not self.result_panel:
            self._operation_return_view = current_page, self.current_stage_title.text(), self.current_stage_hint.text()
        self._job_origin_page = current_page
        self.result_panel.setVisible(False)
        self._journal_report_open = False
        self._journal_report_ready = False
        self.journal_report_view.clear()
        self._update_compact_journal()
        if current_page is self.result_panel:
            self._return_from_result()
        self.result_home_button.setVisible(False)
        self.work_surface.setVisible(True)
        self._update_workflow_visibility()
        self._update_primary_navigation_layout()
        self.stage_stack.setVisible(True)
        self._automatic_operation_active = self.usage_mode == 'automatic'
        if self._automatic_operation_active:
            self._reset_automatic_progress()
            self.automatic_action_grid.setVisible(True)
            self.automatic_progress_panel.setVisible(False)
            self._set_detail_log_visible(False)
            self.progress_status.setText('')
        else:
            self.automatic_progress_panel.setVisible(False)
            self.automatic_action_grid.setVisible(True)
        self.log.clear()
        start_line = 'Başlatılıyor: ' + description
        self.operation_log_lines.append(start_line)
        if not self._refresh_stage_journal():
            self._append_summary_log(start_line)
        if self.log_detail_visible:
            self.log.appendPlainText(start_line)
        self._set_operation_controls(False)
        self.operation_phase.setText('Başlatılıyor…')
        self.progress_stage_count.setText(f'Aşama 1 / {len(self._workflow_stage_plan)}' if self._workflow_stage_plan else 'Hazırlanıyor')
        self.progress_operation_label.setText(description)
        self.operation_progress.setFormat('')
        self.operation_progress.setTextVisible(False)
        self.operation_progress.setRange(0, 100)
        self.operation_progress.setValue(0)
        self.operation_progress.setVisible(False)
        self.quick_status.setStyleSheet('')
        self.quick_status.setText('● İşlem sürüyor')
        self.quick_status.setToolTip(description)
        self._cancel_pending = False
        self._close_after_stop = False
        self._last_worker_activity = time.monotonic()
        self._idle_warning_issued = False
        self.cancel_button.setText('İptal Et')
        self.cancel_button.setVisible(True)
        self.cancel_button.setEnabled(True)
        if not hasattr(self, '_operation_watchdog'):
            self._operation_watchdog = QTimer(self)
            self._operation_watchdog.setInterval(15000)
            self._operation_watchdog.timeout.connect(self._check_operation_activity)
        self._operation_watchdog.start()
        self.statusBar().clearMessage()  # Progress count is the persistent status text.
        self.thread = QThread(self)
        self.worker = worker_class(command)
        self.worker.measure_workload = self._overall_progress is not None
        self.worker.batch_output = True
        self.worker.extra_env = dict(extra_env or {})
        if generic and self.config.get('build_python'):
            self.worker.extra_env['PILOTAGE_BUILD_PYTHON'] = self.config['build_python']
        if self._operation_control is not None:
            self.worker.control = self._operation_control
            self.worker.extra_env = {**self.worker.extra_env, **self._operation_control.environment()}
            self.pause_button.setText('Duraklat')
            self.pause_button.setVisible(True)
            self.pause_button.setEnabled(True)
            self._control_timer.start()
        self.worker.cancel_file = self._workflow_cancel_file
        self.worker.moveToThread(self.thread)
        self.thread.started.connect(self.worker.run)
        self.worker.line.connect(self._receive_worker_line, Qt.ConnectionType.QueuedConnection)
        self.worker.lines.connect(self._receive_worker_lines, Qt.ConnectionType.QueuedConnection)
        self.worker.completed.connect(self._receive_worker_result, Qt.ConnectionType.QueuedConnection)
        # quit() is thread-safe. Invoke it directly from the worker so native
        # QThread shutdown never depends on the GUI event loop processing a
        # queued quit request (which can deadlock during orderly wait/close).
        self.worker.completed.connect(self.thread.quit, Qt.ConnectionType.DirectConnection)
        self.thread.finished.connect(self.worker.deleteLater)
        self.thread.finished.connect(self._clear_thread)
        if operation.kind == 'github_source_pr':
            from pr_freeze_diagnostics import StallMonitor
            # QTimer beats only when the main Qt event loop is actually responsive.
            old_monitor = getattr(self, '_pr_gui_stall_monitor', None)
            if old_monitor is not None:
                old_monitor.stop()
            monitor = StallMonitor('qt-gui', threshold=2.5).start()
            self._pr_gui_stall_monitor = monitor
            heartbeat = getattr(self, '_pr_gui_heartbeat_timer', None)
            if heartbeat is None:
                heartbeat = QTimer(self)
                heartbeat.setInterval(150)
                self._pr_gui_heartbeat_timer = heartbeat
                heartbeat.timeout.connect(self._beat_pr_gui_heartbeat)
            heartbeat.start()
        self.thread.start()
        QTimer.singleShot(0, self._refresh_stage_journal)
