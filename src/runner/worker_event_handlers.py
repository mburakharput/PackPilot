"""MainWindow's worker-output journal and completion handlers.

The handlers remain Qt GUI-thread slots, with no main.py import and with the
same callbacks, authorization gates and state owned by MainWindow.
"""
import json
import time
from pathlib import Path
from PySide6.QtCore import Slot, QTimer
from PySide6.QtGui import QColor, QTextCharFormat, QTextCursor
from PySide6.QtWidgets import QLabel
from catalog import APPLICATIONS, SELF_APP


def format_source_plan_summary(plan):
    """Compact, non-sensitive human summary for a structured source diff."""
    added = plan.get('added', [])
    modified = plan.get('modified', [])
    deleted = plan.get('deleted', [])
    protected = plan.get('protected', [])
    workflows = plan.get('workflow_changes', [])
    return (f"GitHub farkı: {len(added)} eklendi, {len(modified)} değiştirildi, "
            f"{len(deleted)} silinecek, {len(protected)} korundu, "
            f"{len(workflows)} Actions değişikliği.")


class WorkerEventHandlersMixin:
    @Slot(str)
    def _worker_line(self, message):
        import re
        self._last_worker_activity = time.monotonic()
        if getattr(self, '_idle_warning_issued', False):
            self.statusBar().clearMessage()
            self._set_idle_stage_warning(False)
        self._idle_warning_issued = False
        if message.startswith('PACKAGING_WORKLOAD='):
            self._record_automatic_progress(message)
            return
        if message.startswith('PROJECT_TESTS_STARTED=') and getattr(self, '_project_test_started_at', None) is None:
            self._project_test_started_at = time.monotonic()
        if not message.startswith('SOURCE_PR_PLAN='):
            self.operation_log_lines.append(message)
        if message.startswith('PROJECT_TEST_DURATION='):
            try:
                duration = json.loads(message.split('=', 1)[1])
                if (isinstance(duration, dict) and isinstance(duration.get('seconds'), (int, float))
                        and duration['seconds'] >= 0 and isinstance(duration.get('formatted'), str)
                        and duration.get('status') in ('passed', 'failed', 'cancelled')):
                    self._project_test_duration = duration
                    self.progress_estimate_hint.setText('Proje test süresi: ' + duration['formatted'])
                    self.progress_estimate_hint.show()
            except (ValueError, TypeError):
                pass
        from active_operation_status import observed_work
        active_work = observed_work(message)
        if active_work is not None:
            self._active_work_detail = active_work
            # The operation phase is the live, truthful status; never a fake percent.
            if hasattr(self, 'operation_phase'):
                self.operation_phase.setText(active_work)
            # The footer heading is a different widget from operation_phase.
            # A release worker emits one real [n] event per stage. Mirror these
            # events so the footer never remains on the initial generic label.
            if (getattr(self, 'operation_kind', None) == 'universal_release_review'
                    and message.lstrip().startswith('[')
                    and hasattr(self, 'progress_phase_title')):
                from release_progress_ui import release_stage_heading
                heading = release_stage_heading(message, getattr(self, '_workflow_stage_plan', ()))
                if heading is not None:
                    self.progress_phase_title.setText(heading)
                    self.progress_phase_title.show()
        # An imported artifact has its own observed, numbered signature steps.
        # Do not retain the generic 'Kaynak dosyaları hazırlanıyor' heading.
        if (getattr(self, 'operation_kind', None) == 'local_sign'
                and getattr(self, '_expert_local_sign_pending', None)
                and self._expert_local_sign_pending.get('external')
                and message.lstrip().startswith('[')):
            if active_work is not None and hasattr(self, 'progress_phase_title'):
                self.progress_phase_title.setText(active_work + ' · devam ediyor')
                self.progress_phase_title.show()
        # A project-test-only operation has two stages. Its live footer must
        # never retain the source-copy byte counter after the test runner starts.
        # These values come only from actual worker lines, not elapsed time.
        if getattr(self, 'operation_kind', None) == 'source_test':
            from active_operation_status import is_test_execution_event, source_test_stage
            stage_number = source_test_stage(message)
            if stage_number == 2 or is_test_execution_event(message):
                self._source_test_running = True
                self._measured_progress = None if stage_number == 2 else getattr(self, '_measured_progress', None)
                self.progress_phase_title.setText('Proje testleri çalıştırılıyor')
                self.progress_phase_title.show()
                self.progress_stage_count.setText('Aşama 2 / 2')
                self.progress_stage_count.show()
                if stage_number == 2:
                    self.progress_estimate_hint.clear()
                    self.progress_estimate_hint.hide()
                    self.progress_status.clear()
                    self.progress_status.hide()
                if active_work is not None and is_test_execution_event(message):
                    self.progress_estimate_hint.setText(active_work)
                    self.progress_estimate_hint.setToolTip(active_work)
                    self.progress_estimate_hint.show()
            elif stage_number == 1:
                self._source_test_running = False
                self.progress_phase_title.setText('Kaynak dosyaları hazırlanıyor')
                self.progress_stage_count.setText('Aşama 1 / 2')
        # A worker is the authority for live substeps; line starts alone are
        # never treated as successful build/sign/release evidence.
        route = getattr(self, '_expert_journal_route', None)
        if getattr(self, 'usage_mode', '') == 'automatic':
            # One source-bound ledger for the entire automatic chain, never
            # observe the same backend line twice in separate caches.
            from automatic_stage_session import record_automatic_event
            record_automatic_event(self, message)
        elif getattr(self, 'usage_mode', '') == 'manual':
            ledger = getattr(self, '_expert_substep_ledger', None)
            if ledger is not None:
                from workflow_substep_journal import observe_all_stage_events, store_host_journal
                changed_routes = observe_all_stage_events(ledger, message)
                # The universal release worker reports its five actual steps
                # as [n] lines. Bind them to the expert release footer only
                # for that specific operation; never infer stage completion.
                if (getattr(self, 'operation_kind', None) == 'universal_release_review'
                        and message.lstrip().startswith('[')):
                    import re
                    from universal_release import DRAFT_STAGES, PUBLISH_STAGES
                    match = re.fullmatch(r'\[(\d+)\] (.+)', message.strip())
                    if match:
                        number = int(match[1])
                        label = match[2]
                        action = ('draft' if 1 <= number <= 5 and label == DRAFT_STAGES[number - 1]
                                  else 'publish' if 1 <= number <= 5 and label == PUBLISH_STAGES[number - 1]
                                  else None)
                        if action:
                            changed_routes = tuple(dict.fromkeys((
                                *changed_routes, *observe_all_stage_events(
                                    ledger, f'EXPERT_RELEASE_STAGE={action}:{number}'))))
                if changed_routes:
                    store_host_journal(self)
                if (route in changed_routes
                        and getattr(self, 'operation_kind', None) != 'github_source_pr'):
                    # Source PR work belongs to the Release Center journal, not
                    # the last visited Expert Mode (often its 8th release stage).
                    from workflow_substep_journal import display_expert_substeps
                    QTimer.singleShot(0, lambda r=route: display_expert_substeps(self, r))
        # A real job's output owns the operation journal. A previous read-only
        # source preview must never mask hundreds of build/test diagnostic lines.
        self._source_inspection_journal_active = False
        if message.startswith('SOURCE_PR_PLAN='):
            request = getattr(self, '_source_pr_preview_request', None)
            if request:
                try:
                    plan = json.loads(message.split('=', 1)[1])
                    if (isinstance(plan, dict) and all(isinstance(plan.get(key), list)
                            and all(isinstance(item, str) for item in plan[key])
                            for key in ('added', 'modified', 'deleted', 'protected'))
                            and isinstance(plan.get('workflow_changes', []), list)
                            and all(isinstance(item, str) for item in plan.get('workflow_changes', []))):
                        self._source_pr_plan = (request, plan)
                        self.operation_log_lines.append(format_source_plan_summary(plan))
                        panel = getattr(self, 'release_center_panel', None)
                        if panel is not None:
                            panel.show_source_plan(plan)
                except (ValueError, TypeError):
                    self._source_pr_plan = None
        if message.startswith('SOURCE_PR_PREVIEW='):
            digest = message.split('=', 1)[1]
            request = getattr(self, '_source_pr_preview_request', None)
            if request and len(digest) == 64 and all(char in '0123456789abcdef' for char in digest):
                self._source_pr_preview = (request, digest)
                panel = getattr(self, 'release_center_panel', None)
                if panel is not None and hasattr(panel, 'source_pr_preview_verified'):
                    panel.source_pr_preview_verified()
            self._source_pr_preview_request = None
        if (message.startswith('TASLAK PR OLUŞTURULDU: #')
                and getattr(self, 'operation_kind', None) == 'github_source_pr'):
            panel = getattr(self, 'release_center_panel', None)
            if panel is not None and hasattr(panel, 'source_pr_draft_verified'):
                panel.source_pr_draft_verified()
        if message.startswith(('PROJECT_TECHNOLOGY=','PACKAGING_TECHNOLOGY=')):
            try:
                info=json.loads(message.split('=',1)[1])
                technology=info['label']
                if not isinstance(technology,str) or not 0<len(technology)<=100:
                    raise ValueError('Geçersiz teknoloji etiketi')
                packager=info.get('packager','')
                if not isinstance(packager,str) or len(packager)>80:
                    raise ValueError('Geçersiz paketleyici etiketi')
                self._packaging_technology=technology+(' · '+packager if packager else '')
                origin=getattr(self,'_job_origin_page',None)
                if origin is not None:
                    for field in origin.findChildren(QLabel,'packageDetectedTechnology'):
                        field.setText(self._packaging_technology)
                self._refresh_stage_journal()
            except (ValueError,KeyError,TypeError):
                pass
        # Source recipes now run on the explicit Build action, without an
        # extra dialog. An old approval message is never auto-accepted.
        if message.startswith('PROJECT_INPUT_REQUIRED='):
            try:
                request = json.loads(message.split('=', 1)[1])
                if request.get('waiting') and self.operation_app == 'generic-project':
                    from project_build_inputs import TEMPLATES
                    if request['filename'] not in TEMPLATES.values():
                        raise ValueError('Bilinmeyen yapılandırma dosyası')
                    self._required_project_file = request['filename']
                    self._required_project_fields = tuple(request['fields'])
                    self._awaiting_project_input = True
                    self._input_wait_started = time.monotonic()
                    self._overall_progress_timer.stop()
                    self.progress_phase_title.setText('Proje yapılandırma dosyası bekleniyor')
                    self.result_heading.setText('Proje yapılandırma dosyası gerekli')
                    self.result_description.setPlainText('Eksik dosya: ' + request['filename'] + '\nGerekli alanlar: ' + ', '.join(request['fields']))
                    self.result_input_button.setText('Yapılandırma dosyasını seç ve devam et')
                    self.result_input_button.show()
                    self.stage_stack.setCurrentWidget(self.result_panel)
                    QTimer.singleShot(0, self._retry_with_project_input)
            except (ValueError, TypeError, KeyError):
                pass
        if message.startswith('PROJECT_INPUT_RESUMED='):
            self._required_project_file = None
            self._required_project_fields = ()
            self._awaiting_project_input = False
            self.result_input_button.hide()
            self.result_heading.setText('İşlem devam ediyor')
            self.result_description.setPlainText('Yapılandırma doğrulandı; aynı çalışma alanında devam ediliyor.')
            origin = getattr(self, '_job_origin_page', None)
            if origin is not None and self.stage_stack.currentWidget() is self.result_panel:
                self.stage_stack.setCurrentWidget(origin)
        if getattr(self, '_automatic_operation_active', False) or getattr(self, '_overall_progress', None) is not None or message.startswith(('PACKAGING_PROGRESS=', 'WORKSPACE_CLEANUP_DETAIL=')):
            self._record_automatic_progress(message)
        self._append_detailed_log(message)
        if message.startswith('CANDIDATE_DRAFT_VERIFIED='):
            try:
                candidate = json.loads(message.split('=', 1)[1])
                from common_job_workspace import validate
                from recovery_storage import read
                path, _ = validate(candidate['job'], self.operation_app)
                if (read(path / 'candidate-upload-verified.json') != candidate
                        or candidate.get('verified') is not True or candidate.get('draft') is not True
                        or candidate.get('published') is not False):
                    raise ValueError('Aday taslak kanıtı doğrulanamadı')
                self._candidate_draft_result = candidate
                self.operation_output_dir = path / 'output'
            except (ValueError, KeyError, OSError) as exc:
                self._append_detailed_log('Taslak sonuç kaydı okunamadı: ' + str(exc))
        if message.startswith('LOCAL_SOURCE_RECEIPT='):
            try:
                receipt = json.loads(message.split('=', 1)[1])
                if receipt.get('app') != self.operation_app or receipt.get('source_type') != 'local':
                    raise ValueError('Yerel kaynak kaydı uygulama profiliyle uyuşmuyor')
                self._local_source_receipt = receipt
                technologies = ', '.join(receipt.get('technology', {}).get('all', [])) or 'tanınmadı'
                self.operation_phase.setText('Yerel proje tanındı · ' + technologies)
                if self.usage_mode == 'automatic':
                    self.automatic_home_status.setText(
                        f'{receipt.get("application_name", self.operation_app)} · Yerel kaynak doğrulandı · {technologies}')
            except (ValueError, TypeError) as exc:
                self._local_source_receipt = None
                self._append_detailed_log('Yerel kaynak metadata doğrulanamadı: ' + str(exc))
        elif message.startswith('LOCAL_SOURCE_VERIFIED='):
            self.operation_phase.setText('Yerel kaynak kopyası doğrulandı')
        elif message.startswith('PACKAGE_REVIEW_STAGE='):
            stage = message.split('=', 1)[1]
            labels = {
                'found': 'Paket bulundu',
                'integrity': 'Dosya sağlamlığı doğrulanıyor',
                'integrity-verified': 'Dosya sağlamlığı doğrulandı',
                'signature': 'Güvenlik imzası kontrol ediliyor',
                'signature-check': 'Güvenlik imzası kontrol ediliyor',
                'previous-evidence': 'Önceki işlem kanıtları inceleniyor',
                'resume-sign': 'Doğrulanmış imza aşaması sürdürülüyor',
                'resume-verify': 'Devam edilen imza doğrulanıyor',
            }
            self.operation_phase.setText(labels.get(stage, 'Paket kanıtları kontrol ediliyor'))
        elif message.startswith('PACKAGE_REVIEW_STAGE='):
            stage = message.split('=', 1)[1]
            labels = {'found': 'Paket bulundu', 'integrity': 'Dosya sağlamlığı doğrulanıyor',
                      'integrity-verified': 'Dosya sağlamlığı doğrulandı',
                      'signature': 'Güvenlik imzası kontrol ediliyor',
                      'signature-check': 'Güvenlik imzası kontrol ediliyor',
                      'previous-evidence': 'Önceki işlem kanıtları inceleniyor'}
            self.operation_phase.setText(labels.get(stage, 'Paket kanıtları kontrol ediliyor'))
        elif message == 'SIGNING_STAGE=key-check':
            self.operation_phase.setText('Güvenlik anahtarı kontrol ediliyor')
        elif message.startswith('SIGNING_STAGE=key-verified:'):
            self.operation_phase.setText('Güvenlik anahtarı doğrulandı')
        elif message == 'SIGNING_STAGE=signing':
            self.operation_phase.setText('Kurulum dosyası imzalanıyor')
        elif message == 'SIGNING_STAGE=integrity-check':
            self.operation_phase.setText('Dosyanın sağlamlığı doğrulanıyor')
        elif message == 'SIGNING_STAGE=verified':
            self.operation_phase.setText('Güvenlik kontrolü tamamlandı')
        elif message.startswith('AUTO_SIGNING_EVIDENCE='):
            try:
                evidence = json.loads(message.split('=', 1)[1])
                if (evidence.get('app') != self.operation_app or evidence.get('status') != 'verified'
                        or evidence.get('published') is not False
                        or evidence.get('package_signature_verified') is not True
                        or evidence.get('manifest_signature_verified') is not True):
                    raise ValueError('İmza doğrulama sonucu uygulama profiliyle uyuşmuyor')
                self._signing_evidence = evidence
                self.operation_phase.setText('Güvenlik kontrolü tamamlandı')
            except (ValueError, TypeError) as exc:
                self._signing_evidence = None
                self._append_detailed_log('İmza kanıtı doğrulanamadı: ' + str(exc))
        elif message.startswith('AUTO_SIGNING_UNAVAILABLE='):
            try:
                evidence = json.loads(message.split('=', 1)[1])
                if (evidence.get('app') == self.operation_app
                    and evidence.get('status') in {'unsupported', 'skipped'}):
                    self._signing_evidence = evidence
                    self._append_detailed_log('İmza durumu: ' + str(evidence.get('reason') or 'desteklenmiyor'))
            except (ValueError, TypeError):
                self._signing_evidence = None
        elif (message.startswith('AUTO_RELEASE_READINESS=')
              and getattr(self, '_release_review_requested', False)):
            try:
                report = json.loads(message.split('=', 1)[1])
                required = {'identity', 'source', 'tests', 'build', 'artifact', 'signature',
                            'manifest', 'windows-test', 'target'}
                keys = {item.get('key') for item in report.get('checks', [])
                        if isinstance(item, dict)}
                if (report.get('schema') != 1 or report.get('app') != self.operation_app
                        or report.get('published') is not False
                        or report.get('publication_authorized') is not False
                        or keys != required
                        or type(report.get('ready_for_approval')) is not bool
                        or report.get('ready_for_approval') and
                        (report.get('reasons') or any(item.get('status') != 'verified'
                                                     for item in report['checks']))):
                    raise ValueError('Yayın öncesi raporu uygulama veya yetki profiliyle uyuşmuyor')
                self._release_readiness = report
                self.operation_phase.setText('Yayın öncesi kanıtlar değerlendirildi')
                if report.get('reasons'):
                    self._append_detailed_log('Yayın öncesi teknik ayrıntılar: ' +
                                              ' · '.join(map(str, report['reasons'])))
            except (ValueError, TypeError, AttributeError) as exc:
                self._release_readiness = None
                self._append_detailed_log('Yayın öncesi raporu doğrulanamadı: ' + str(exc))
        if message.startswith('PROJECT_DEPENDENCY_GRAPH='):
            try:
                self._last_dependency_graph = json.loads(message.split('=', 1)[1])
            except (ValueError, TypeError):
                pass
        from operation_stages import stage_from_line
        phase = stage_from_line(message)
        if phase:
            self.operation_phase.setText(phase)
        import re
        explicit_progress = re.search(r'(?<!\d)(100|[1-9]?\d)\s*%', message)
        if explicit_progress and (message.startswith(('İlerleme:', 'Progress:', 'İndirme:'))):
            value = int(explicit_progress.group(1))
            self.operation_phase.setText(f'İşlem bildirimi: %{value} (uygulama tarafından raporlandı)')
        stage_match = re.fullmatch(r'\[(\d+)(?:/\d+)?\]\s+(.+)', message.strip())
        if (stage_match or message.startswith(('FINAL_OUTPUT_VERIFIED=',
                                               'PACKAGE_REVIEW_STAGE=integrity-verified'))):
            self._refresh_stage_journal()
        if stage_match and self._workflow_stage_plan:
            number = int(stage_match.group(1))
            if getattr(self, 'operation_kind', None) == 'github_source_pr':
                panel = getattr(self, 'release_center_panel', None)
                if panel is not None and hasattr(panel, 'observe_source_pr_worker_step'):
                    panel.observe_source_pr_worker_step(number, self.operation_description)
            preparation = getattr(self, '_release_preparation_running', None)
            if preparation and hasattr(self, 'release_center_panel'):
                self.release_center_panel.update_artifact_release_step(
                    self._release_preparation_context, preparation[2], stage=number)
            total = len(self._workflow_stage_plan)
            from operation_result_summary import stage_summary
            stages = stage_summary(self.operation_log_lines, None, self._workflow_stage_plan,
                                   preserve_titles=getattr(self, 'operation_kind', None) in
                                   ('universal_release_review', 'github_source_pr'))
            current = next((stage for stage in stages if stage['number'] == number), None)
            if current:
                self.operation_phase.setText(current['title'])
                # Stage counter and percentage are updated centrally.
        match = re.fullmatch(r'VERSION_SUGGESTION=(\d+\.\d+\.\d+)', message)
        if match and self.operation_app == APPLICATIONS.get(self.app_choice.currentText()):
            self.version.setText(match.group(1))
        from release_session_bridge import job_from_worker_line, adopt_job
        created_job = job_from_worker_line(message)
        if created_job:
            try:
                self._release_session = adopt_job(self._release_session, created_job, self.operation_app)
                if (getattr(self, '_local_delivery_mode', False)
                        or getattr(self, 'operation_kind', None) == 'common_draft_flow'):
                    self.operation_output_dir = Path(created_job) / 'output'
                if hasattr(self, 'recovery_panel'):
                    self.recovery_panel.job.setText(self._release_session['job'])
                if self.operation_app == SELF_APP:
                    return
                self.release_notice.setText('Yayın işi otomatik devralındı: ' +
                                            Path(created_job).name + ' · Her yayın adımı yeniden doğrulanır.')
                self._append_detailed_log('Yönetilen yayın işi seçildi; tekrar klasör aramanız gerekmiyor.')
            except (ValueError, OSError, KeyError) as exc:
                self._append_detailed_log('Yayın işi devralınamadı: ' + str(exc))

    @Slot(int)
    def _finished(self, result):
        from core_workflow_evidence import normalize_exit_code
        from workflow_substep_journal import record_verification_failure
        from cryptography.exceptions import InvalidSignature
        result = normalize_exit_code(result)
        self._control_timer.stop()
        self.pause_button.setEnabled(False)
        if hasattr(self, '_operation_watchdog'):
            self._operation_watchdog.stop()
        self.cancel_button.setEnabled(False)
        self_archive = None
        verified_format = None
        verified_version = ''
        verified_receipt = None
        self._verified_result_exe = None
        if (result == 0 and isinstance(getattr(self, '_signing_evidence', None), dict)
                and self._signing_evidence.get('status') == 'verified'
                and self._signing_evidence.get('package_signature_verified') is True
                and self._signing_evidence.get('manifest_signature_verified') is True
                and getattr(self, '_expert_build_verified_context', None) == self._expert_profile_context()):
            self._expert_sign_verified_context = self._expert_profile_context()
        # A local signature is NOT a signed release manifest.  It can mark the
        # expert signing step only after the exact build receipt, pinned key,
        # detached signature and post-sign bytes are checked once more.
        pending_sign = getattr(self, '_expert_local_sign_pending', None)
        if pending_sign and getattr(self, 'operation_kind', '') == 'local_sign':
            self._expert_local_sign_pending = None
            try:
                if result != 0:
                    raise ValueError('İmzalama komutu başarısız')
                from expert_verified_signing import verify_local_sign_result
                line = next(line for line in reversed(self.operation_log_lines)
                            if line.startswith('EXPERT_LOCAL_SIGNATURE='))
                proof = json.loads(line.split('=', 1)[1])
                if pending_sign.get('external'):
                    from external_local_signing import verify_external_local_signature
                    verify_external_local_signature(pending_sign, proof)
                    self.operation_log_lines.append(
                        'DIS_PAKET_YEREL_IMZA=İmza doğrulandı; uygulama, test, derleme ve GitHub yayın kanıtı OLUŞTURULMADI.')
                else:
                    verify_local_sign_result(self, pending_sign, proof)
                if pending_sign.get('external'):
                    from external_signing_journal import completed_external_signature
                    if completed_external_signature(pending_sign, result, True):
                        self._expert_external_signed = (
                            pending_sign['artifact'], pending_sign['sha256'], pending_sign['app'])
                        self.operation_log_lines.append(
                            'DIS_PAKET_IMZA_TAMAMLANDI=Yerel imza doğrulandı; yayın için bağımsız kanıtlar gerekiyor.')
                    else:
                        raise ValueError('Dış paket imzalama doğrulanamadı')
                elif pending_sign.get('recovered'):
                    # The verified local signature permits navigation to the
                    # publication REVIEW screen. It does not authorize release
                    # or manufacture missing source/test/build attestations.
                    self._expert_recovered_signed = (
                        pending_sign['context'],
                        self.version.text().strip(),
                        pending_sign['artifact'], pending_sign['sha256'])
                    self.operation_log_lines.append(
                        'UZMAN_IMZA_KURTARILDI=Önceki paket makbuzuyla yerel imzalandı;'
                        ' kaynak/test/yayın kanıtları ayrıca doğrulanmalı.')
                else:
                    self._expert_sign_verified_context = pending_sign['context']
                self.operation_log_lines.append('UZMAN_IMZA_DOGRULANDI=Yerel Ed25519 imzası doğrulandı; resmî yayın kanıtı değildir.')
                from workflow_substep_journal import observe_all_stage_events, store_host_journal
                ledger = getattr(self, '_automatic_live_ledger' if self.usage_mode == 'automatic'
                                 else '_expert_substep_ledger', None)
                if ledger is not None:
                    observe_all_stage_events(ledger, self.operation_log_lines[-1])
                    store_host_journal(self)
            except (ValueError, OSError, KeyError, StopIteration, TypeError, AttributeError, InvalidSignature) as exc:
                result = 130 if result == 130 else 1
                self._expert_sign_verified_context = None
                self._expert_recovered_signed = None
                if pending_sign.get('external'):
                    self._expert_external_signed = None
                detail = ('İmzalama durduruldu' if result == 130 else
                          'İmzalama kanıtı geçersiz: ' + (str(exc) or type(exc).__name__))
                self.operation_log_lines.append(detail)
                record_verification_failure(self, 'expert-sign', ('verify',), detail,
                                            cancelled=result == 130)
        if getattr(self, '_expert_test_only', False):
            deferred = bool(result == 0 and getattr(self, '_automatic_stages', None)
                            and any(line.startswith('PROJECT_TESTS_DEFERRED=')
                                    for line in self.operation_log_lines))
            if result == 0 and not deferred and not any(line.startswith('PROJECT_TESTS_PASSED=')
                                                        for line in self.operation_log_lines):
                result = 1
            self._expert_last_test = (*self._expert_test_context,
                                      'compiled-test-required' if deferred else result)
        elif result in (0, 2) and self.operation_app == 'generic-project':
            try:
                from generic_exe import verified_result_receipt
                line = next(line for line in reversed(self.operation_log_lines)
                            if line.startswith('FINAL_OUTPUT_VERIFIED='))
                package, receipt = verified_result_receipt(
                    json.loads(line.split('=', 1)[1]),
                    require_managed=getattr(self, '_generic_managed_required', False))
                verified_version = receipt.get('version', '')
                verified_format = receipt.get('delivery', {}).get('format')
                verified_receipt = receipt
                if package.suffix.casefold() == '.exe':
                    self._verified_result_exe = str(package)
                if getattr(self, '_expert_build_operation_context', None) is not None:
                    self._expert_build_verified_context = self._expert_build_operation_context
                    self._expert_build_verified_result = json.loads(line.split('=', 1)[1])
                    self._expert_build_verified_version = verified_version
                    self._expert_build_verified_commit = receipt.get('source_git', {}).get('commit_sha')
                self_archive = str(package)
                self.operation_output_dir = package.parent
            except (OSError, ValueError, KeyError, StopIteration, TypeError, AttributeError) as exc:
                result = 1
                self.operation_log_lines[:] = [line for line in self.operation_log_lines
                                              if not line.startswith('FINAL_OUTPUT_VERIFIED=')]
                detail = 'Paket yeniden doğrulanamadı: ' + str(exc)
                self.operation_log_lines.append(detail)
                self._expert_build_verified_context = None
                self._expert_build_verified_result = None
                self._expert_sign_verified_context = None
                record_verification_failure(self, 'expert-build', ('receipt',), detail)
                record_verification_failure(self, 'expert-package', ('integrity',), detail)
        if result == 0 and self.operation_app == SELF_APP and getattr(self, '_local_delivery_build_only', False):
            try:
                from common_job_workspace import validate, state
                from common_artifact_receipt import verify
                job, _ = validate(self._release_session.get('job') or '', SELF_APP)
                built = state(job)['steps']['build']
                package = job / 'output' / built['artifact']
                verify(package, built['receipt'])
                self_archive = str(package)
                self.operation_output_dir = package.parent
            except (OSError, ValueError, KeyError) as exc:
                result = 1
                self.operation_log_lines[:] = [line for line in self.operation_log_lines
                                              if not line.startswith('FINAL_OUTPUT_VERIFIED=')]
                detail = 'Paket bütünlüğü yeniden doğrulanamadı: ' + str(exc)
                self.operation_log_lines.append(detail)
                record_verification_failure(self, 'expert-build', ('receipt',), detail)
                record_verification_failure(self, 'expert-package', ('integrity',), detail)
        # A successful process exit alone must not advance the visible
        # signature / publication stage. Require an exact backend verification
        # receipt before recording a completed release operation.
        preparing = getattr(self, '_release_preparation_running', None)
        if (result == 0 and preparing and preparing[2] in
                ('universal-draft', 'universal-publish')):
            from automatic_release_journal import verified_universal_stage
            if not verified_universal_stage(
                    self.operation_log_lines, app=preparing[0], version=preparing[1],
                    draft=preparing[2] == 'universal-draft',
                    target=self._release_preparation_context.get('target'), require_target=True):
                result = 1
                detail = 'Yayın/taslak tamamlanma kanıtı doğrulanamadı.'
                self.operation_log_lines.append('PAKET_HATASI=' + detail)
                record_verification_failure(self, 'expert-release',
                    ('draft' if preparing[2] == 'universal-draft' else 'verify',), detail)
        # A finished publication must update the footer after checking the
        # backend receipt. The initial 'Yayın dosyaları hazırlanıyor' text
        # must not survive a completed publish, or imply success on failure.
        release_close = None
        if result == 0 and preparing and preparing[2] in ('universal-draft', 'universal-publish'):
            from release_progress_ui import verified_release_completion
            release_close = verified_release_completion(
                self.operation_log_lines, app=preparing[0], version=preparing[1],
                target=self._release_preparation_context.get('target'),
                draft=preparing[2] == 'universal-draft',
                stages=getattr(self, '_workflow_stage_plan', ()))
        if release_close is not None:
            from workflow_substep_journal import store_host_journal
            ledger = getattr(self, '_automatic_live_ledger' if self.usage_mode == 'automatic'
                             else '_expert_substep_ledger', None)
            if ledger is not None:
                for key, detail in release_close['substeps'].items():
                    if ledger.events.get(('expert-release', key), ('',))[0] != 'Başarısız':
                        ledger.set('expert-release', key, 'Tamamlandı', detail)
                store_host_journal(self)
            self.progress_phase_title.setText(release_close['heading'])
            self.progress_phase_title.show()
            self._active_work_detail = release_close['heading']
        elif preparing and preparing[2] in ('universal-draft', 'universal-publish'):
            self.progress_phase_title.setText(
                'Yayın işlemi durduruldu' if result == 130 else 'Yayın işlemi tamamlanamadı')
            self.progress_phase_title.show()
        # Close the shared live ledger only AFTER independently checking the
        # signing/build/release receipts; a failed verification must not look
        # like a successful worker exit in Automatic Mode.
        if getattr(self, 'usage_mode', '') == 'automatic':
            from automatic_stage_session import end_automatic_session
            end_automatic_session(self, result)
        self._support_result_code = result
        control = getattr(self, '_operation_control', None)
        if control is not None:
            try:
                control.finish(result)
            except (OSError, ValueError) as exc:
                self._append_detailed_log('İşlem kontrol kapanış kaydı yazılamadı: ' + str(exc))
        self._finish_automatic_progress(result)
        if hasattr(self, 'feedback'):
            self.feedback.finish(self.operation_app, result)
        if hasattr(self, 'recovery_panel'):
            self.recovery_panel.refresh_job_status()
        message = ('Tamamlandı' if result == 0 else 'Kısmen tamamlandı · temizlik başarısız'
                   if result == 2 and self_archive else 'Kullanıcı tarafından durduruldu'
                   if result == 130 else f'Hata (kod {result})')
        if self.usage_mode == 'automatic':
            self.operation_progress.setRange(0, 100)
            self.operation_progress.setTextVisible(False)
            from automatic_section_journal import section_for_operation
            section = section_for_operation(
                getattr(self, 'operation_description', ''),
                getattr(self, 'operation_kind', ''),
                getattr(self, '_automatic_stages', None))
            self.progress_status.setText(
                f'{section} · Başarılı' if result == 0 else
                f'{section} · Kısmen tamamlandı' if result == 2 and self_archive else
                f'{section} · Durduruldu' if result == 130 else
                f'{section} · Başarısız')
            self.progress_phase_title.setText(
                f'{section} başarıyla tamamlandı' if result == 0 else
                f'{section} kısmen tamamlandı' if result == 2 and self_archive else
                f'{section} durduruldu' if result == 130 else
                f'{section} başarısız oldu')
            self.automatic_progress_panel.setVisible(False)
        else:
            self.progress_status.setText(message)
            self.operation_progress.setRange(0, 100)
        if not self._workflow_stage_plan:
            self.progress_stage_count.clear()
        self.operation_phase.setText(
            'Sonuç hazırlandı' if result == 0 else
            'İşlem durduruldu' if result == 130 else
            'Başarısız aşama')
        self.quick_status.setText('● Başarılı' if result == 0 else '● Durduruldu' if result == 130 else '● Hata')
        self.quick_status.setToolTip(message)
        if self._workflow_stage_plan:
            self.statusBar().clearMessage()
        else:
            self.statusBar().showMessage(message)
        if self.usage_mode != 'automatic' or self.log_detail_visible:
            self._append_detailed_log('')
        from operation_result_summary import (recent_artifact, result_text, stage_summary,
                              append_stage_summary, automatic_result_text)
        output_dir = getattr(self, 'operation_output_dir', self._output_destination(self.operation_app))
        artifact = self_archive or (recent_artifact(output_dir, getattr(self, 'operation_started_at', time.time()))
                    if result == 0 and self.operation_app != 'system-tools'
                    and not getattr(self, '_expert_test_only', False) else None)
        candidate = getattr(self, '_candidate_draft_result', None)
        if result == 0 and candidate:
            try:
                from common_job_workspace import validate, state
                from common_artifact_receipt import verify
                job, _ = validate(candidate['job'], self.operation_app)
                built = state(job)['steps']['build']
                checked = job / 'output' / built['artifact']
                verify(checked, built['receipt'])
                artifact = str(checked)
            except (OSError, ValueError, KeyError) as exc:
                self._append_detailed_log('Paket bütünlüğü yeniden doğrulanamadı: ' + str(exc))
        workflow_stages = getattr(self, '_workflow_stage_plan', ())
        preserve_titles = getattr(self, 'operation_kind', None) in ('universal_release_review', 'github_source_pr')
        stage_results = stage_summary(getattr(self, 'operation_log_lines', ()), result, workflow_stages,
                                      preserve_titles=preserve_titles)
        if getattr(self, '_release_review_requested', False) and (
            getattr(self, '_release_readiness', None) is None):
            from auto_release_readiness import blocked_report
            self._release_readiness = blocked_report(
            self.operation_app, '',
            'Paketleme/kanıt incelemesi tamamlanmadı; yayın uygunluğu doğrulanmadı.')
        # Main workflow results join the same persistent queue/history as queue-tab
        # operations.  Never execute any pending queued action here.
        if getattr(self, '_record_main_workflow', False):
            try:
                from common_operation_queue import OperationQueue
                from operation_history import OperationHistory
                queue = OperationQueue(self._queue_dialog.queue.path)
                is_source = getattr(self, 'operation_kind', None) == 'source_check'
                source_receipt = getattr(self, '_local_source_receipt', None)
                signing_evidence = getattr(self, '_signing_evidence', None)
                from worker_result_details import prepare_history_details
                details, queue_stages = prepare_history_details(
                    self.operation_log_lines, stage_results, is_source=is_source,
                    cleanup_detail=getattr(self, '_cleanup_detail', None),
                    release_readiness=getattr(self, '_release_readiness', None),
                    source_receipt=source_receipt,
                    candidate=getattr(self, '_candidate_draft_result', None))
                job_id = queue.record_external_result(
                    self.operation_app,
                    'main-source-test' if getattr(self, '_expert_test_only', False) else
                    'main-source-check' if is_source else 'main-local-source-cleanup'
                    if getattr(self, '_local_delivery_cleanup', False) else 'main-local-candidate-build'
                    if getattr(self, '_local_delivery_build_only', False) else 'main-local-candidate-draft'
                    if getattr(self, '_local_delivery_mode', False) else 'main-local-test-package',
                    result == 0,
                    queue_stages,
                    detail=' · '.join(details) or ('Ana iş akışı tamamlandı' if result == 0 else 'Ana iş akışı başarısız'),
                    error=(next((line.removeprefix("PAKET_HATASI=") for line in reversed(self.operation_log_lines)
                                 if line.startswith("PAKET_HATASI=")), message) if result not in (0, 130) else message),
                    cancelled=result == 130,
                    source_evidence=source_receipt, signing_evidence=signing_evidence)
                history = OperationHistory(queue.path)
                history.record_log(job_id, list(self.operation_log_lines))
                if result == 0 and not is_source and artifact:
                    history.record_file(job_id, artifact)
                    if signing_evidence and signing_evidence.get('status') == 'verified':
                        for file_path in signing_evidence.get('evidence_files', []):
                            history.record_file(job_id, file_path)
                self._queue_dialog.refresh()
                self._history_page_widget.refresh()
            except (OSError, ValueError, KeyError) as exc:
                self._append_detailed_log('İşlem geçmişine kanıt kaydedilemedi: ' + str(exc))
        # Results are recorded once in the bottom log; no duplicate top panel.
        signing_evidence = getattr(self, '_signing_evidence', None)
        release_readiness = getattr(self, '_release_readiness', None)
        from worker_result_details import build_result_summary, required_project_input
        summary, failure_reason = build_result_summary(
            result=result, application_id=self.operation_app, usage_mode=self.usage_mode,
            application_name=('Seçilen proje' if self.operation_app == 'generic-project'
                              else self.app_choice.currentText()),
            version=(verified_version or (release_readiness or {}).get('version') or
                     (self.version.text().strip() if self.operation_app != 'generic-project' else '')),
            description=getattr(self, 'operation_description', 'Otomatik işlem'),
            lines=self.operation_log_lines, output_dir=output_dir, artifact=artifact,
            operation_kind=getattr(self, 'operation_kind', None),
            workflow_stages=workflow_stages, preserve_titles=preserve_titles,
            signing_evidence=signing_evidence, release_readiness=release_readiness,
            candidate=getattr(self, '_candidate_draft_result', None),
            local_delivery_cleanup=getattr(self, '_local_delivery_cleanup', False))
        if failure_reason and not self._workflow_stage_plan:
            self._append_summary_log(failure_reason)
        if result not in (0, 130):
            required_file, required_fields = required_project_input(
                self.operation_app, self.operation_log_lines)
            if required_file:
                self._required_project_file = required_file
                self._required_project_fields = required_fields
        if self._required_project_file:
            filename = self._required_project_file
            fields = getattr(self, '_required_project_fields', ())
            field_note = ('\nGerekli alanlar: ' + ', '.join(fields)) if fields else ''
            summary = (f'Dosya bekleniyor: {filename}.{field_note}\n'
                       'Dosyayı seçtiğinizde mevcut ayarlarla işlem otomatik yeniden başlatılır. '
                       'Dosya değerleri günlüğe yazılmaz.')
            self.result_input_button.setText(f'{filename} dosyasını seç ve devam et')
            self.result_input_button.show()
        if result == 0 and verified_receipt and verified_receipt.get('delivery_mode') == 'portable_exe' and artifact:
            from portable_exe_support import format_portable_completion_summary
            portable_block = format_portable_completion_summary(verified_receipt, Path(artifact))
            summary = portable_block + '\n\n' + summary
        from operation_result_summary import compact_result_display
        self.result_description.setPlainText(compact_result_display(summary))
        self.journal_report_view.setPlainText(self.result_description.toPlainText())
        self._journal_report_ready = True
        self._journal_report_open = False
        self.result_status_hint.setText(
            'Doğrulanan çıktı ve eksik güvenlik adımlarını aşağıda inceleyin.' if result == 0 else
            'Paket başarıyla yayımlanmadı. Tamamlanan kontroller korunuyor; hatalı adım ve sonraki işlem aşağıda.'
            if result != 130 else 'İşlem durduruldu. Mevcut kanıtlar korunuyor; yayın yapılmadı.')
        self.result_heading.setText('İşlem sonucu' if result == 0 else
                        'İşlem durduruldu' if result == 130 else
                        'İşlem tamamlanamadı')
        self.result_folder_button.setText(
            'Klasörü aç' if (result == 0 and verified_format == 'portable') else 'Paket klasörünü aç')
        self.result_folder_button.setVisible(result == 0 and artifact is not None)
        # Managed job gates below remain authoritative. Do not manufacture
        # unified-stage evidence from an artifact path or version string.
        if hasattr(self, 'result_launch_button'):
            can_launch = (
                result == 0
                and getattr(self, '_verified_result_exe', None) is not None
                and verified_format == 'portable'
            )
            self.result_launch_button.setVisible(can_launch)
        preparation = self._release_preparation_running
        self._release_journal_verification_failed = False
        if (preparation and preparation[2] in ('universal-draft', 'universal-publish')
                and result == 0):
            from automatic_release_journal import verified_universal_stage
            self._release_journal_verification_failed = not verified_universal_stage(
                self.operation_log_lines, app=preparation[0], version=preparation[1],
                draft=preparation[2] == 'universal-draft',
                target=self._release_preparation_context.get('target'), require_target=True)
        self._release_verified_completion = release_close
        self._release_preparation_running = None
        if preparation and preparation[2] == 'draft':
            from common_job_workspace import state, validate
            from managed_job_evidence import regular_child
            self._release_preparation_context['draft_verified'] = False
            try:
                path, _ = validate(self._release_session.get('job') or '', preparation[0], preparation[1])
                self._release_preparation_context['job'] = str(path)
                steps = state(path)['steps']
                if result == 0 and steps.get('draft'):
                    built = regular_child(path / 'output', steps['build']['artifact'])
                    self._release_preparation_context.update(draft_verified=True, draft_artifact=str(built))
            except (OSError, ValueError, KeyError):
                pass
        automatic = getattr(self, '_automatic_stages', None)
        if automatic and automatic['phase'] == 'build':
            if result in (0, 2) and self_archive:
                if self.config.pop('pending_automatic_build', None):
                    self._save_config()
                    self._refresh_pending_build_button()
            if automatic['release'] and result == 0 and self_archive and verified_format == 'setup':
                automatic['release_artifact'] = self_archive
        if result == 0 and self_archive and self.operation_app == 'generic-project':
            if verified_format == 'setup':
                context = {'artifact': self_archive}
                command = self._project_retry_command
                for option, key in (('--source', 'source'), ('--entry', 'entry')):
                    if option in command:
                        context[key] = command[command.index(option) + 1]
                self._release_preparation_context = context
        if preparation and preparation[2] == 'universal-draft':
            automatic_draft = self.__dict__.pop('_automatic_draft_running', False)
            self._release_preparation_context.pop('universal_approval', None)
            if result == 0:
                from core_workflow_evidence import matching_release_receipt, release_draft_approval
                context = self._release_preparation_context
                report = matching_release_receipt(
                    self.operation_log_lines, app=preparation[0], version=preparation[1],
                    draft=True, target=context.get('target'), require_target=True)
                approval = release_draft_approval(report)
                if approval is not None:
                    context['universal_approval'] = approval
                    self._automatic_verified_draft = automatic_draft
                    if automatic_draft and getattr(self, '_automatic_release_journal_prefix', ()):
                        from automatic_release_journal import completed_prefix
                        from operation_result_summary import stage_summary
                        observed = stage_summary(self.operation_log_lines, 0, self._workflow_stage_plan)
                        self._automatic_release_journal_next_prefix = (
                            *self._automatic_release_journal_prefix, *completed_prefix(observed))
                        self._automatic_release_journal_waiting = (
                            'Son yayın onayı ve Windows test kontrolü', 'Bekliyor')
                    from pending_release import draft_key
                    key = draft_key(preparation[0], context['artifact_sha256'])
                    self.config.setdefault('release_draft_links', {})[key] = {
                        'sha256': context['artifact_sha256'], 'repository': report['repository'],
                        'tag': report['tag'], 'approval_text': approval}
                    self._save_config()
        verified_publish = True
        if preparation and preparation[2] == 'universal-publish' and result == 0:
            from automatic_release_journal import verified_universal_stage
            verified_publish = verified_universal_stage(
                self.operation_log_lines, app=preparation[0],
                version=preparation[1], draft=False,
                target=self._release_preparation_context.get('target'), require_target=True)
            if not verified_publish:
                self._append_detailed_log(
                    'Yayın doğrulama makbuzu eksik veya uyuşmuyor; işlem yayınlandı sayılmadı.')
        if (preparation and preparation[2] in ('publish', 'universal-publish')
                and result == 0 and verified_publish):
            self._release_preparation_context['published'] = True
            from pending_release import draft_key, finish
            drafts = self.config.get('release_draft_links', {})
            digest = self._release_preparation_context.get('artifact_sha256')
            draft = drafts.pop(draft_key(preparation[0], digest), None)
            if drafts.get(preparation[0], {}).get('sha256') == digest:
                draft = drafts.pop(preparation[0])
            finished_pending = finish(self.config, preparation[0], digest)
            if finished_pending:
                self._refresh_pending_release_button()
            if draft or finished_pending:
                self._save_config()
        if preparation and preparation[2] in ('universal-draft', 'universal-publish') and hasattr(self, 'release_center_panel'):
            from core_workflow_evidence import matching_release_receipt
            context = self._release_preparation_context
            verified = matching_release_receipt(
                self.operation_log_lines, app=preparation[0], version=preparation[1],
                draft=preparation[2] == 'universal-draft', target=context.get('target'),
                require_target=True) is not None
            self.release_center_panel.update_artifact_release_step(
                context, preparation[2], result=result, verified=verified)
        ready = (bool(preparation and (preparation[2] in ('draft', 'universal-draft') or result != 0))
                 or bool(result == 0 and self_archive
                         and self._release_preparation_context.get('artifact') == self_archive))
        self.result_release_preparation.setText('Yayına devam et' if preparation or automatic else 'Bu paketle yayına hazırlan')
        self.result_release_preparation.setVisible(ready)
        self.result_windows_test.setVisible(ready and bool(self._release_preparation_context.get('artifact')))
        self.result_ready_package_button.setVisible(result == 0
            and self._ready_package_pending is not None
            and self.operation_app == self._ready_package_pending['app'])
        self.work_surface.show()
        self.stage_stack.show()
        self._update_workflow_visibility()
        if self.operation_app == 'system-tools':
            self.tools_report.setPlainText(summary)
            self._refresh_prechecks()
            if self.stage_stack.currentWidget() is not self.settings_page:
                self._settings_return_stage = self.stage_stack.currentIndex()
                self._settings_snapshot = self._settings_form_values()
                self._select_stage(self.stage_stack.indexOf(self.settings_page))
            self.settings_tabs.setCurrentWidget(self.tools_tab)
            self.automatic_progress_panel.hide()
        elif self.stage_stack.currentWidget() is getattr(self, '_job_origin_page', None):
            # Keep the page and its navigation context after success/failure.
            # The report is an opt-in view inside the compact journal.
            self.result_home_button.hide()
        duration = getattr(self, '_project_test_duration', None)
        # The worker can be terminated while a child is blocked; its finally
        # block will then not emit an end marker. Use the observed start time
        # so even cancelled/failed jobs retain an honest *elapsed* test time.
        if not duration and getattr(self, '_project_test_started_at', None) is not None:
            seconds = max(0., time.monotonic() - self._project_test_started_at)
            duration = {'seconds': round(seconds, 3),
                        'formatted': f'{int(seconds // 60)} dk {int(seconds % 60):02d} sn',
                        'status': 'cancelled' if result == 130 else 'passed' if result == 0 else 'failed'}
            self._project_test_duration = duration
            self.operation_log_lines.append('PROJECT_TEST_DURATION=' + json.dumps(duration, ensure_ascii=False))
        duration_note = ('Proje test süresi: ' + duration['formatted']
                         if isinstance(duration, dict) and duration.get('formatted') else '')
        if duration_note:
            message += ' · ' + duration_note
            self.progress_estimate_hint.setText(duration_note)
            self.progress_estimate_hint.show()
            self.result_description.appendPlainText(duration_note)
        final_detail = message + '\n' + self.result_description.toPlainText()
        self.operation_log_lines.extend(('', final_detail))
        if not self._refresh_stage_journal(result):
            self._append_summary_log(message)
        if (result == 0 and getattr(self, 'operation_kind', None) == 'local_sign'
                and getattr(self, '_expert_external_signed', None)
                and any(line.startswith('DIS_PAKET_IMZA_TAMAMLANDI=')
                        for line in self.operation_log_lines)):
            self.progress_phase_title.setText(
                'Dış paket yerel Ed25519 imzasıyla imzalandı ve doğrulandı')
            self.progress_phase_title.show()
        self._journal_open = True
        self._update_compact_journal()
        if not preserve_titles:
            self._schedule_journal_auto_hide()
        if self.log_detail_visible:
            self._append_detailed_log('')
            self._append_detailed_log(final_detail)
            self._flush_detailed_log()
            cursor = self.log.textCursor()
            cursor.movePosition(QTextCursor.End)
            cursor.select(QTextCursor.BlockUnderCursor)
            fmt = QTextCharFormat()
            fmt.setForeground(QColor('#48d597' if result == 0 else '#f87171'))
            cursor.mergeCharFormat(fmt)
            self.log.setTextCursor(cursor)
            self.log.ensureCursorVisible()
        self.quick_status.setStyleSheet('color: #48d597;' if result == 0 else 'color: #f87171;')
        if self._required_project_file:
            self.result_heading.setText('Dosya bekleniyor')
            self.quick_status.setText('Dosya bekleniyor')
            self.quick_status.setStyleSheet('color: #eab308;')
            self.progress_status.setText('Dosya bekleniyor')
            self.progress_status.setProperty('progressState', 'waiting')
            self.progress_status.setProperty('statusBadge', True)
            self.progress_status.style().unpolish(self.progress_status)
            self.progress_status.style().polish(self.progress_status)
            self._prompt_project_input = True
            for row in self.journal_stage_rows:
                if row.property('stageStatus') == 'Başarısız':
                    row.setProperty('stageStatus', 'Dosya bekleniyor')
                    row.update()
