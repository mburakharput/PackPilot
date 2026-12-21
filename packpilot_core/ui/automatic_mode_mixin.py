"""Automatic Mode workflow, drop handling, and delivery chain controls for MainWindow."""
from catalog import APPLICATIONS
from visual_identity import APP_NAME
from pathlib import Path
from PySide6.QtWidgets import QFileDialog
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import QMessageBox
from PySide6.QtGui import QPixmap
from PySide6.QtCore import Qt
ROOT = Path(__file__).resolve().parents[2]
from responsive_layout_rules import automatic_card_columns
from automatic_workflow_state import new_automatic_plan
from automatic_workflow_state import pending_source_matches
from local_source_prepare import project_root_for_entry
from automatic_workflow_state import saved_automatic_plan
from automatic_workflow_state import source_phase_matches
import sys


class AutomaticModeMixin:
    def _refresh_automatic_home(self):
        if not hasattr(self, 'automatic_app_name'):
            return
        scope = getattr(self, '_automatic_package_correction_scope', None)
        if scope is not None and scope != self._automatic_package_identity_scope():
            self._clear_automatic_package_correction()
        name = self.app_choice.currentText()
        app = APPLICATIONS.get(name)
        local_path = self._local_source_entries.get(app) or self._local_source_folders.get(app, '')
        local_ready = self.source_mode == 'computer' and bool(local_path)
        self.automatic_app_name.setText(name if app else Path(local_path).name if local_ready else 'Henüz uygulama seçilmedi')
        index = self.app_choice.currentIndex()
        icon = self.app_choice.itemIcon(index) if index >= 0 else QIcon()
        self.automatic_app_icon.setPixmap(icon.pixmap(32, 32) if app else QPixmap())
        cached = getattr(self, '_source_icon_cache', {}).get(self._expert_profile_context())
        if cached:
            from expert_source_identity import source_icon_pixmap
            self.automatic_app_icon.setPixmap(source_icon_pixmap(cached, 32, self.devicePixelRatioF()))
        version = self.version.text().strip() if app else ''
        self.automatic_home_status.setText(
            'Kaynak: ' + ('Yerel kaynak' if self.source_mode == 'computer' else 'GitHub')
            + ('  ·  Sürüm: ' + (version or 'Seçilmedi') if app else ''))
        from source_intelligence_summary import shared_evidence_summary
        information = self.current_source_information()
        self.automatic_intelligence_summary.setText(shared_evidence_summary(information))
        from source_intelligence_summary import shared_group_details
        from source_preparation_hints import preparation_hint_text
        from source_preparation_audit import preparation_audit_text
        self.automatic_intelligence_summary.setToolTip(shared_group_details(information) + "\n\n" + preparation_hint_text(information) + "\n\n" + preparation_audit_text(information))
        self._refresh_automatic_local_profile()
        release_card = self.automatic_action_cards.get('Yeni sürüm hazırla')
        if release_card:
            if local_ready and not app and not self._automatic_local_release_app:
                release_card.setProperty('cardTitle', 'Paketi hazırla')
                release_card.setProperty('cardHint', 'Kaynağı doğrula, test et ve Windows Setup oluştur.')
            else:
                release_card.setProperty('cardTitle', 'Hazırla ve yayımla')
                release_card.setProperty('cardHint', 'Son yayın onayınızı bekler.')
            allowed = bool(self._expert_profile_context()[2]) or local_ready
            release_card.setEnabled(allowed)
            release_card.setToolTip(
                'Kayıtsız yerel kaynak, önce genel paketleyicide doğrulanır; GitHub taslağı için uygulama/depo eşleşmesi gerekir.' if local_ready and not app and not self._automatic_local_release_app else
                'Önce uygulama seçin.' if not (app or self._automatic_local_release_app) else
                'Bu proje için doğrulanmış derleme tarifi gerekli.' if not allowed else
                'Kaynağı alır, test eder, derler, paketler, imzalar ve taslağı doğrular. Gerçek yayın ayrı son onayınızı gerektirir.')
        build_card = self.automatic_action_cards.get('Kurulum dosyası oluştur')
        if build_card:
            build_card.setEnabled(True)
            build_card.setToolTip('Bir kaynak seçin. Derleme yöntemi proje dosyalarından belirlenir.')
        review_card = self.automatic_action_cards.get('Hazır paketi kontrol et')
        if review_card:
            review_card.setEnabled(bool(app))
            review_card.setToolTip(
                'Önce uygulama/eklenti seçin.' if not app else
                'Var olan imza ve güncelleme kanıtını doğrula; yeniden derleme yapma.')
        self.automatic_suggest_version_button.setVisible(bool(app))
        self.automatic_suggest_version_button.setEnabled(bool(app) and self.thread is None)
        self.automatic_github_source_button.setEnabled(self.thread is None)
        self.automatic_github_source_button.setChecked(self.source_mode == 'github')
        self.automatic_local_source_button.setChecked(self.source_mode == 'computer')
        self.automatic_source_path.setText(Path(local_path).name if local_path else '')
        local = self.source_mode == 'computer'
        self.automatic_github_details.setVisible(not local)
        self.automatic_local_profile_card.setVisible(local_ready)
        self.automatic_local_picker.setVisible(local)
        self.automatic_source_path.setToolTip(local_path or 'Dosya veya klasör seçmek için Kaynak dosyası seç düğmesine tıklayın; sürükleyip bırakabilirsiniz.')
        self._refresh_pending_release_button()
        self._refresh_pending_build_button()
        self._reflow_automatic_cards()

    def _refresh_automatic_local_profile(self):
        """Reuse Expert Mode's read-only source inspection; no GUI-thread scan."""
        if not hasattr(self, 'automatic_local_profile_values'):
            return
        context = self._expert_profile_context()
        is_local = self.source_mode == 'computer'
        raw = context[2] if is_local else ''
        pending = bool(getattr(self, '_expert_source_pending', False))
        valid = (raw and context == getattr(self, '_expert_profile_key', None)
                 and not pending and not getattr(self, '_expert_source_error', False))
        if not raw:
            message = 'Yerel dosya, arşiv veya klasör seçin.'
        elif pending or context != getattr(self, '_expert_profile_key', None):
            message = 'Kaynak bilgileri güvenli biçimde okunuyor…'
        elif not valid:
            message = 'Kaynak bilgileri okunamadı; kaynağı ve erişim izinlerini kontrol edin.'
        else:
            message = ''
        self.automatic_local_profile_status.setText(message)
        self.automatic_local_profile_status.setVisible(bool(message))
        self.automatic_local_details_toggle.setVisible(bool(valid))
        if not valid:
            self.automatic_local_details_toggle.setChecked(False)
        self.automatic_local_source_location.setText(raw)
        self.automatic_local_source_location.setToolTip(raw)
        # Source facts must come from the untouched inspection result, not
        # from editable packaging identity (target version, publisher, name).
        detected = getattr(self, '_expert_source_detected_profile', {}) if valid else {}
        from release_from_result import registered_release_app
        from github_sync import repositories
        app = registered_release_app(detected.get('url'), detected.get('app_id')) if detected else None
        self._automatic_local_release_app = app
        repository = repositories().get(app)
        self.automatic_local_release_target.setText('GitHub projesi · ' + repository if repository else '')
        self.automatic_local_release_target.setVisible(bool(repository))
        for key, label in self.automatic_local_profile_values.items():
            value = str(detected.get(key, '') or '').strip()
            label.setText(value if value else '—')
            label.setToolTip(value)

    def _reset_automatic_progress(self):
        self._automatic_progress_active = None
        for key, (title, row) in self.automatic_progress_rows.items():
            self._automatic_progress_states[key] = 'Bekliyor'
            row.setText(f'○ {title} — Bekliyor')
            row.setVisible(False)
        self._refresh_progress_header()

    def _set_automatic_progress(self, key, status):
        if key not in self.automatic_progress_rows:
            return
        title, row = self.automatic_progress_rows[key]
        self._automatic_progress_states[key] = status
        normalized = status.casefold()
        icon = ('✓' if normalized.startswith(('tamamlandı', 'doğrulandı')) else
                '◌' if normalized.startswith('çalışıyor') else
                '×' if normalized.startswith(('başarısız', 'hazırlanamadı')) else
                '!' if normalized.startswith('durduruldu') else
                '—' if normalized.startswith('atlandı') else '○')
        row.setText(f'{icon} {title} — {status}')
        # Show concise, real stage transitions only; pending steps stay hidden.
        self._refresh_compact_progress_rows()
        self._refresh_progress_header()

    def _sync_automatic_substep_footer(self):
        from release_progress_ui import release_worker_journal_active
        if release_worker_journal_active(self):
            return
        if (getattr(self, 'usage_mode', None) != 'automatic'
                or getattr(self, 'operation_kind', None) == 'github_source_pr'):
            return
        from automatic_active_stage_journal import automatic_footer
        message = automatic_footer(
            getattr(self, '_automatic_live_ledger', None),
            getattr(self, '_automatic_journal_focus', None))
        if message and hasattr(self, 'progress_phase_title'):
            self.progress_phase_title.setText(message)
            self.progress_phase_title.show()

    def _finish_automatic_progress(self, result):
        model = getattr(self, '_overall_progress', None)
        self._final_overall_percent = model.percent() if model is not None else 0
        if model is not None:
            self._final_stage_percent = (model.stage + 1, model.stage_percent())
            self._overall_progress_timer.stop()
            durations = model.finish(result == 0)
            if durations:
                self.config.setdefault('packaging_duration_profiles', {})[self._overall_profile_key] = durations
                self._save_config()
            self._overall_progress = None
        self.progress_estimate_hint.hide()
        if not getattr(self, '_automatic_operation_active', False):
            return
        active = getattr(self, '_automatic_progress_active', None)
        if active and self._automatic_progress_states.get(active) == 'Çalışıyor':
            self._set_automatic_progress(active, 'Tamamlandı' if result == 0 else 'Başarısız')
        self._automatic_progress_active = None
        if self._automatic_progress_states['result'] == 'Bekliyor':
            self._set_automatic_progress('result', 'Tamamlandı' if result == 0 else 'Hazırlanamadı')
        for key, state in tuple(self._automatic_progress_states.items()):
            if state == 'Bekliyor':
                self._set_automatic_progress(key, 'Atlandı' if result == 0 else
                                             'Başlamadı · işlem durduruldu' if result == 130 else
                                             'Başlamadı · önceki aşama başarısız')
        from automatic_section_journal import section_for_operation
        section = section_for_operation(
            getattr(self, 'operation_description', ''),
            getattr(self, 'operation_kind', ''),
            getattr(self, '_automatic_stages', None))
        self.progress_status.setText(
            'Tamamlandı' if result == 0 else
            'Durduruldu' if result == 130 else
            f'{section} · Başarısız')
        self.operation_progress.setRange(0, 100)
        self.operation_progress.setTextVisible(False)
        self.operation_progress.setVisible(True)
        self.automatic_progress_panel.setVisible(False)  # No duplicate header.
        self.automatic_action_grid.setVisible(True)

    def _automatic_version_changed(self, value):
        if self.version.text() != value:
            self.version.setText(value)

    def _remember_automatic_target(self, value):
        self._automatic_target = (self._expert_profile_context(), value.strip())

    def _sync_automatic_version(self, value):
        if self.automatic_version_input.text() != value:
            self.automatic_version_input.setText(value)

    def _return_to_automatic_home(self):
        self.result_panel.setVisible(False)
        self.result_home_button.setVisible(False)
        self.work_surface.setVisible(True)
        self.sidebar.setVisible(False)
        self._update_primary_navigation_layout()
        self._mark_primary_navigation('automatic')
        self.stage_stack.setVisible(True)
        self.stage_stack.setCurrentIndex(self.home_page_index)
        self.current_stage_title.setText(APP_NAME)
        self.current_stage_hint.setText('')
        self._reflow_automatic_cards()

    def _automatic_build(self):
        pending = getattr(self, '_automatic_stages', None)
        context = self._expert_profile_context()
        from automatic_workflow_state import source_phase_matches
        if source_phase_matches(pending, context):
            # A missing source version must not strand the pending source-bound
            # plan. Only an explicit second click retries preparation; it still
            # goes through the ordinary validation and fresh build/test gates.
            typed = self.automatic_version_input.text().strip()
            if not typed:
                self.statusBar().showMessage(
                    'Kaynak sürümü belirlenemedi. Otomatik Modda hedef sürümü girip '
                    'paketlemeyi yeniden başlatın.', 12000)
                return
            pending['version'] = typed
            self._automatic_source_ready(context)
            return
        self._start_automatic_stages(release=False)

    def _show_automatic_audit(self):
        trail = getattr(self, '_automatic_audit_trail', None)
        if trail is None or not trail.records:
            QMessageBox.information(self, 'Aşama denetimi', 'Bu çalıştırmada kaydedilmiş aşama olayı yok.')
            return
        from automatic_audit_review import show_review
        show_review(self, trail)

    def _start_automatic_stages(self, *, release, target_version='', setup=False, reuse_test=False):
        if self.thread is not None or getattr(self, '_automatic_stages', None):
            return
        # Fail before source access/tests when a requested patch cannot be
        # produced by the current generic Windows backend. Never silently
        # build a full installer for a patch-only request.
        from delivery_mode_policy import saved_mode
        from contract_job_runtime import generic_setup_gate
        from package_customization_panel import _app_id
        requested = saved_mode(self.config, _app_id(self))
        if requested == 'patch_exe':
            # r402: explicit PackPilot plan, not an automatic installer or
            # unsupported generic patch pipeline. The same GUI consent gate
            # serves Automatic, Expert and Publishing modes.
            self._build_local_binary_patch_exe()
            return
        if requested == 'delta':
            from output_paths import configured_output_root
            from package_customization_panel import load
            profile = load(self)
            target = str(target_version or profile.get('version') or '').strip()
            output = configured_output_root()
            if output is None:
                QMessageBox.warning(self, 'Delta çıktı klasörü',
                                    'Önce ortak paket çıktı klasörünü yapılandırın.')
                return
            self._launch_signed_delta_contract(
                app_id=_app_id(self), target_version=target,
                output_dir=str(output), mode='delta')
            return
        try:
            generic_setup_gate(requested)
        except ValueError as exc:
            QMessageBox.warning(self, 'Üretim yöntemi desteklenmiyor', str(exc))
            return
        context = self._expert_profile_context()
        if not context[2]:
            QMessageBox.warning(self, 'Kaynak gerekli', 'Önce bir kaynak seçin.')
            return
        if getattr(self, '_automatic_package_correction_scope', None) is not None:
            self._clear_automatic_package_correction()
        if requested == 'portable_exe':
            # Local portable executable only: never require GitHub publication or Setup.
            release = False
            setup = False
        self._automatic_stages = new_automatic_plan(
            context, release=release, target_version=(target_version or self.automatic_version_input.text().strip()),
            setup=setup, reuse_test=reuse_test,
            remembered_target=getattr(self, '_automatic_target', (None, '')))
        self._remember_automatic_build(self._automatic_stages)
        from automatic_audit_review import AutomaticAuditTrail
        if getattr(self, '_automatic_audit_trail', None) is None:
            self._automatic_audit_trail = AutomaticAuditTrail()
        self._automatic_audit_trail.start(self.automatic_audit_choice.isChecked())
        self.automatic_audit_review_button.setEnabled(bool(self._automatic_audit_trail.records))
        # The read-only technology discovery is reusable only for this exact
        # source context. The backend still takes a fresh copy and checks its
        # hashes/recipe before tests or building; this is not evidence reuse.
        same_profile = (getattr(self, '_expert_profile_key', None) == context and
                        not getattr(self, '_expert_source_pending', False) and
                        not getattr(self, '_expert_source_error', False) and
                        bool(getattr(self, '_expert_source_detected_profile', None)) and
                        (context[1] != 'github' or
                         bool(getattr(self, '_expert_source_commit', ''))))
        if context[1] == 'computer':
            from source_discovery_fingerprint import local_fingerprint
            fingerprint = local_fingerprint(context[2])
            same_profile = (same_profile and fingerprint is not None and
                            getattr(self, '_automatic_source_fingerprint', None) ==
                            (context, fingerprint))
        if same_profile:
            self._append_detailed_log('Kaynak ve proje ön tanıma sonuçları devralındı; '
                                      'derleme öncesi bütünlük kontrolleri korunuyor.')
            self._automatic_source_ready(context)
        else:
            self._check_expert_source()

    def _remember_automatic_build(self, pending):
        saved = saved_automatic_plan(pending)
        self.config['pending_automatic_build'] = saved
        self._save_config()
        self._refresh_pending_build_button()

    def _resume_automatic_build(self):
        pending = self.config.get('pending_automatic_build')
        if pending_source_matches(pending, self._expert_profile_context()):
            self._start_automatic_stages(release=bool(pending.get('release')),
                                         target_version=pending.get('version', ''),
                                         setup=bool(pending.get('setup')), reuse_test=True)

    def _automatic_package_identity_scope(self):
        return (self._expert_profile_context(), self._expert_source_commit,
                self.selected_source_component())

    def _clear_automatic_package_correction(self):
        self._automatic_package_correction_scope = None
        self._automatic_package_correction_digest = None
        self.automatic_package_output.clear()
        self.automatic_package_correction.hide()
        for field in self.automatic_package_identity_inputs.values():
            field.clear()

    def _choose_automatic_package_output(self):
        selected = QFileDialog.getExistingDirectory(
            self, 'Çıktı klasörünü seç', self.automatic_package_output.text())
        if selected:
            self.automatic_package_output.setText(selected)

    def _continue_automatic_package_correction(self):
        if self.thread is not None or self._expert_source_pending:
            return
        context = self._expert_profile_context()
        if source_phase_matches(getattr(self, '_automatic_stages', None), context):
            self._automatic_source_ready(context)

    def _show_automatic_package_correction(self, error, *, output=None):
        scope = self._automatic_package_identity_scope()
        if getattr(self, '_automatic_package_correction_scope', None) != scope:
            self._clear_automatic_package_correction()
            if scope[0][1] == 'computer':
                from source_discovery_fingerprint import local_fingerprint
                self._automatic_package_correction_digest = local_fingerprint(scope[0][2])
        self._automatic_package_correction_scope = scope
        self.automatic_package_identity_form.setRowVisible(self.automatic_package_output, output is not None)
        self.automatic_package_output_browse.setVisible(output is not None)
        if output is not None:
            self.automatic_package_output.setText(output)
        self.package_customization_refresh()
        values = self.package_customization_read()
        missing_fields = []
        for key, field in self.automatic_package_identity_inputs.items():
            missing = not values.get(key)
            self.automatic_package_identity_form.setRowVisible(field, missing)
            if missing:
                missing_fields.append(field)
        self.automatic_package_issue.setText(error)
        self.automatic_package_continue.setVisible(bool(missing_fields or output is not None))
        self.automatic_package_correction.show()
        if self.automatic_package_correction.isVisible():
            if output is not None:
                self.automatic_package_output.setFocus()
            elif missing_fields:
                missing_fields[0].setFocus()

    def _automatic_source_ready(self, context):
        pending = getattr(self, '_automatic_stages', None)
        if not source_phase_matches(pending, context):
            return
        if not self._expert_execution_ready():
            # Retain the pending plan so the user can choose the correct
            # component and retry instead of silently losing the job.
            return
        if not self._validate_expert_configuration():
            # Source inspection is not a build receipt. Explain the missing
            # recipe/entry in Automatic Mode without navigating to Expert.
            self.statusBar().showMessage(
                'Otomatik hazırlık eksik: kaynak giriş noktası veya derleme tarifi '
                'doğrulanamadı. Kaynak seçimini gözden geçirip yeniden deneyin.', 12000)
            return
        scope = getattr(self, '_automatic_package_correction_scope', None)
        if scope is not None and scope != self._automatic_package_identity_scope():
            self._clear_automatic_package_correction()
        elif scope is not None and context[1] == 'computer':
            from source_discovery_fingerprint import local_fingerprint
            digest = local_fingerprint(context[2])
            if digest is None and any(field.text().strip() for field in
                                      self.automatic_package_identity_inputs.values()):
                for field in self.automatic_package_identity_inputs.values():
                    field.clear()
                self.automatic_package_issue.setText(
                    'Kaynak içeriği güvenle doğrulanamadı. Girilen kimlik bilgileri temizlendi.')
                return
            if digest is not None and digest != self._automatic_package_correction_digest:
                self._clear_automatic_package_correction()
                self._append_detailed_log('Kaynak içeriği değişti; proje yeniden denetleniyor.')
                self._check_expert_source()
                return
        from package_customization_panel import load
        from package_customization_rules import validate_settings
        from source_package_adapter import supported_customization_adapter
        profile = self._expert_source_detected_profile
        adapter = supported_customization_adapter(profile)
        settings = load(self, keep_invalid_output=True)
        problems = validate_settings(settings, adapter=adapter)
        if problems:
            QMessageBox.warning(self, 'Desteklenmeyen paket seçenekleri', '\n'.join(problems))
            return
        from package_output_folder import ensure_output_folder
        folder = self.expert_package_output_folder
        from output_paths import configured_output_root, save_output_root, validate_output_root
        editing_output = (getattr(self, '_automatic_package_correction_scope', None) is not None
                          and not self.automatic_package_output.isHidden())
        default_target = folder.property('automaticOutputFolder')
        target = self.automatic_package_output.text().strip() if editing_output else ''
        replace_global = False
        try:
            try:
                global_target = configured_output_root(require_existing=True)
            except (OSError, ValueError):
                replace_global = True
                if not editing_output:
                    raise
                global_target = None
            replace_global = replace_global or global_target is not None
            if not editing_output:
                target = str(global_target or settings.get('output') or default_target)
                if global_target is None and not settings.get('output'):
                    ensure_output_folder(target, context[2])
            target = str(validate_output_root(target))
            ensure_output_folder(target, context[2])
            from tempfile import TemporaryFile
            with TemporaryFile(dir=target):
                pass
            if editing_output and replace_global and Path(target) != global_target:
                save_output_root(target)
        except (OSError, ValueError) as exc:
            self._show_automatic_package_correction(
                'Çıktı klasörü düzeltmesi gerekli. ' + str(exc), output=target)
            return
        folder.setText(target)
        version = (pending['version'] or settings.get('version') or profile.get('version')
                   or self.version.text().strip())
        if not version:
            # Never open a blocking dialog from the asynchronous source-inspection
            # callback. A modal prompt can strand the Qt event loop, preventing
            # pytest and the actual user from navigating or cancelling the job.
            # Keep `self._automatic_stages` intact; the user can supply the version
            # on the Automatic Mode page and explicitly retry the build.
            self.statusBar().showMessage(
                'Kaynak sürümü belirlenemedi. Otomatik Modda hedef sürümü girip '
                'paketlemeyi yeniden başlatın.', 12000)
            # Return to the actual Automatic Mode editor without dropping the
            # pending plan; simply displaying a status message on Dashboard
            # would leave the requested version input inaccessible.
            self._set_usage_mode('automatic', persist=False)
            version_field = getattr(self, 'automatic_version_input', None)
            if version_field is not None:
                version_field.setPlaceholderText('Hedef sürüm gerekli (örn. 1.3.25)')
                version_field.setToolTip(
                    'Kaynakta sürüm bulunamadı. Buraya geçerli bir sürüm girip işlemi yeniden başlatın.')
                if version_field.isVisible():
                    version_field.setFocus()
            return
        # The source phase remains pending until all information is available;
        # only then may it advance toward the usual test/build pipeline.
        error = self.package_customization_prepare_automatic(version, target)
        if not self._expert_package_customization_verified:
            self._show_automatic_package_correction(
                error or 'Paket ayarları doğrulanamadı.', output=target if editing_output else None)
            return
        if getattr(self, '_automatic_package_correction_scope', None) is not None:
            self._append_detailed_log('Paket ayarları doğrulandı; bekleyen işlem sürdürülüyor.')
        self._clear_automatic_package_correction()
        pending['version'] = self.version.text().strip()
        previous_fingerprint = getattr(self, '_automatic_source_fingerprint', None)
        current_local_digest = None
        if context[1] == 'computer':
            from source_discovery_fingerprint import local_fingerprint
            current_local_digest = local_fingerprint(context[2])
            self._automatic_source_fingerprint = (
                (context, current_local_digest) if current_local_digest is not None else None)
        self._remember_automatic_build(pending)
        pending['phase'] = 'test'
        self._automatic_stages = pending
        def begin_tests():
            self._automatic_stages = pending
            # Only the user's explicit reuse choice may skip already verified
            # tests; for local sources also compare a fresh bounded tree
            # fingerprint. A remembered path/name alone is never evidence.
            from automatic_workflow_state import can_reuse_verified_test
            if can_reuse_verified_test(
                    pending, context, getattr(self, '_expert_source_commit', ''),
                    getattr(self, '_expert_last_test', None),
                    local_fingerprint_now=current_local_digest,
                    local_fingerprint_verified=previous_fingerprint):
                ledger = getattr(self, '_expert_substep_ledger', None)
                if ledger is not None:
                    from workflow_substep_journal import verified_stage_rows
                    try:
                        ledger.set('expert-test', 'run', 'Atlandı', 'Geçerli önceki test kanıtı kullanıldı')
                    except ValueError:
                        pass
                self._append_detailed_log('Test yeniden çalıştırılmadı: aynı kaynak için doğrulanmış test kanıtı kullanıldı.')
                self._continue_automatic_build(pending)
                return
            self._run_expert_action('test')
            if self.thread is None:
                self._automatic_stages = None
        # A source test must not await remote release listings.
        # Draft collision protection stays in the publish workflow.
        begin_tests()

    def _continue_automatic_build(self, pending):
        from automatic_workflow_state import can_continue_automatic_build
        if not can_continue_automatic_build(
                pending, self._expert_profile_context(), self._expert_source_commit,
                self._expert_last_test, version=self.version.text().strip(),
                active_plan=getattr(self, '_automatic_stages', None),
                busy=self.thread is not None):
            return
        pending['phase'] = 'build'
        self._automatic_stages = pending
        if pending.get('setup'):
            formats = self._expert_stage_sections[4]['package_format_choice']
            formats.setCurrentIndex(formats.findData('setup'))
        self._start_expert_stage_package(automatic=True)
        if self.thread is None:
            self._automatic_stages = None

    def _automatic_import_package(self):
        if self.thread is not None:
            return
        if not self._require_application():
            return
        artifact, _ = QFileDialog.getOpenFileName(
            self, 'Önceden imzalanmış Windows paketini seç', str(Path.home()),
            'Windows paketleri (*.exe)')
        if not artifact:
            return
        command = [sys.executable, str(ROOT / 'src' / 'publishing' / 'recovery_cli.py'), 'import-package',
                   '--jobs', str(ROOT / 'Jobs'), '--app', self.current_app(), '--artifact', artifact]
        if self.version.text().strip():
            command.extend(['--expected-version', self.version.text().strip()])
        self._ready_package_pending = {'app': self.current_app(), 'artifact': artifact,
                                      'version': self.version.text().strip(), 'command': tuple(command)}
        self._launch(command, 'Hazır paketin receipt, SHA-256, Ed25519 ve updater manifest doğrulaması',
                     workflow_stages=['Paket bulundu', 'Dosya sağlamlığı doğrulanıyor',
                                      'Güvenlik imzası kontrol ediliyor',
                                      'Önceki işlem kanıtları inceleniyor'])

    def _offer_automatic_release_preparation(self, context, artifact):
        if (self.thread is not None or context != self._expert_profile_context()
                or artifact != self._release_preparation_context.get('artifact')):
            return
        app = context[0] or getattr(self, '_automatic_local_release_app', None)
        from automatic_release_journal import completed_prefix
        # Only a successfully finished, artifact-bound build reaches here.
        # Preserve the observed build steps; pending steps are not promoted.
        self._automatic_release_journal_prefix = completed_prefix(
            getattr(self, '_current_journal_stages', ()))
        self._automatic_release_journal_preparing = True
        self._automatic_release_journal_waiting = ('Yayın hazırlığı · onay bekleniyor', 'Bekliyor')
        self._refresh_stage_journal(0)
        self._open_release_preparation(automatic=True, automatic_app=app)
        if self.thread is None and getattr(self, '_automatic_release_journal_waiting', None):
            self._automatic_release_journal_waiting = ('Yayın hazırlığı · onay bekleniyor', 'Durduruldu')
            self._refresh_stage_journal(0)

    def _automatic_history(self):
        self._set_usage_mode('automatic')
        self.result_panel.setVisible(False)
        self._open_history_page(automatic=True)

    def _show_automatic_source_menu(self):
        """Backward-compatible entry point; no longer shows a separate menu."""
        self._choose_unified_local_source()

    def _accept_automatic_local_source(self, selected, *, independent=False):
        """Validate before changing app-scoped state; never unpack untrusted drops here."""
        if self.thread is not None:
            return False
        try:
            from local_source_prepare import _path_has_link_component
            from archive_source import is_source_archive
            path = Path(selected).expanduser().absolute()
            if not path.exists() or _path_has_link_component(path):
                raise ValueError('Kaynak mevcut olmalı ve sembolik bağlantı içermemeli')
            if path.is_dir():
                source, entrypoint = path, path
            elif path.is_file():
                if is_source_archive(path):
                    source, entrypoint = path, path
                else:
                    source, entrypoint = project_root_for_entry(path), path
            else:
                raise ValueError('Yalnız proje dosyası, arşiv veya klasör seçilebilir')
        except (OSError, ValueError) as exc:
            QMessageBox.warning(self, 'Yerel kaynak', 'Seçilen kaynak kullanılamıyor: ' + str(exc))
            return False
        if (independent or getattr(self, 'usage_mode', '') == 'automatic') and self.selected_application_id():
            target_version = self.version.text().strip()
            self.app_choice.setCurrentIndex(0)
            # _changed_app resets the previous app's release context. Keep the
            # manually selected job version independent of catalog selection.
            if target_version and getattr(self, 'usage_mode', '') == 'automatic':
                self.version.setText(target_version)
        app = APPLICATIONS.get(self.app_choice.currentText())
        self._local_source_folders[app] = str(source)
        self._local_source_entries[app] = str(entrypoint)
        self._set_source_mode('computer')
        if not hasattr(self, 'expert_profile_inputs'):
            self._request_local_version_hint(str(entrypoint), app)
        if hasattr(self, '_expert_stage_sections'):
            from expert_stage_layout import refresh_source_identity
            refresh_source_identity(self)
        return True

    def _reflow_automatic_cards(self):
        if not hasattr(self, 'automatic_action_layout') or not hasattr(self, 'home_page'):
            return
        viewport = self.home_page.viewport()
        width = max(320, viewport.width() - 24)
        # Preserve the approved 520px field on roomy screens, but never let
        # 800x600 windows crop the category/application selectors horizontally.
        selector_width = max(180, min(520, (width - 12) // 2 if width >= 640 else width))
        self._reflow_automatic_selectors(width)
        for selector in (self.automatic_category_choice, self.automatic_app_selection):
            if selector.width() != selector_width:
                selector.setFixedWidth(selector_width)
        self._reflow_automatic_source_controls()
        # Only the 800x600 accessibility layout may collapse secondary text.
        # A 900x640 compact window must retain the approved full content even
        # when its scroll viewport happens to be as short as 445px.
        compact_height = (self.width() <= 810 and self.height() <= 610
                          and viewport.height() <= 445)
        if getattr(self, '_automatic_height_compact', None) != compact_height:
            self._automatic_height_compact = compact_height
            control_height = 36 if compact_height else 44
            for control in (
                    self.automatic_github_source_button, self.automatic_local_source_button,
                    self.automatic_source_browse, self.automatic_source_path,
                    self.automatic_category_choice, self.automatic_app_selection,
                    self.automatic_version_input, self.automatic_suggest_version_button,
                    self.automatic_delivery_mode,
                    self.automatic_action_cards['Yeni sürüm hazırla']):
                control.setFixedHeight(control_height)
            self.automatic_explanation.setVisible(not compact_height)
            self.automatic_source_heading.setVisible(not compact_height)
            self.automatic_source_label.setVisible(not compact_height)
            for detail in (self.automatic_app_icon, self.automatic_app_name,
                           self.automatic_home_status):
                detail.setVisible(not compact_height)
            self.automatic_home_layout.setContentsMargins(
                8 if compact_height else 12,
                2 if compact_height else 8,
                8 if compact_height else 12,
                4 if compact_height else 10,
            )
            self.automatic_home_layout.setSpacing(1 if compact_height else 9)
            self.automatic_identity_layout.setContentsMargins(
                10 if compact_height else 14,
                4 if compact_height else 10,
                10 if compact_height else 14,
                4 if compact_height else 10,
            )
            self.automatic_identity_layout.setSpacing(2 if compact_height else 8)
            self.automatic_selection_grid.setVerticalSpacing(4 if compact_height else 12)
            self.automatic_source_grid.setVerticalSpacing(3 if compact_height else 6)
            self.automatic_action_layout.setContentsMargins(0, 0, 0, 0)
            self.automatic_home_layout.invalidate()
        columns = automatic_card_columns(width)
        from PySide6.QtGui import QFontMetrics
        visible_buttons = [button for button in self.automatic_action_cards.values() if not button.isHidden()]
        effective_columns = 1 if len(visible_buttons) <= 1 else columns
        inline_action = width >= 720 and len(visible_buttons) == 1
        if getattr(self, '_automatic_action_inline', None) != inline_action:
            self._automatic_action_inline = inline_action
            self.automatic_job_layout.removeWidget(self.automatic_action_grid)
            self.automatic_job_layout.addWidget(
                self.automatic_action_grid, 0 if inline_action else 1,
                1 if inline_action else 0, 1, 1, Qt.AlignRight if inline_action else Qt.AlignLeft)
            self.automatic_job_layout.setColumnStretch(0, 1)
        available = max(120, (width - 56) // max(1, effective_columns) - 62)
        for button in self.automatic_action_cards.values():
            metrics = QFontMetrics(button.font())
            hint = metrics.elidedText(button.property('cardHint') or '', Qt.ElideRight, available)
            title = button.property('cardTitle') or ''
            button.setText(title if button is self.automatic_action_cards['Yeni sürüm hazırla'] else title + '\n' + hint)
        if getattr(self, '_automatic_action_columns', None) == effective_columns:
            if effective_columns == 1 and visible_buttons:
                visible_buttons[0].setMaximumWidth(min(max(360, width // 2), 520))
            return
        self._automatic_action_columns = effective_columns
        for button in self.automatic_action_cards.values():
            self.automatic_action_layout.removeWidget(button)
            button.setMaximumWidth(16777215)
        for index, button in enumerate(visible_buttons):
            if effective_columns == 1:
                button.setMaximumWidth(min(max(360, width // 2), 520))
            self.automatic_action_layout.addWidget(button, index // effective_columns, index % effective_columns)
        self.automatic_action_layout.activate()
        self.automatic_action_grid.updateGeometry()

    def _reflow_automatic_selectors(self, width):
        grid = self.automatic_selection_grid
        controls = (self.automatic_category_label, self.automatic_category_choice,
                    self.automatic_app_label, self.automatic_app_selection)
        # At 800x600 the 710px effective viewport can still fit paired
        # selectors. Stacking them consumed enough height to push the primary
        # action below the fold on standard display scaling.
        compact = width < 640
        if getattr(self, '_automatic_selectors_compact', None) == compact:
            return
        self._automatic_selectors_compact = compact
        for widget in controls:
            grid.removeWidget(widget)
        if compact:
            grid.addWidget(self.automatic_category_label, 0, 0)
            grid.addWidget(self.automatic_category_choice, 1, 0)
            grid.addWidget(self.automatic_app_label, 2, 0)
            grid.addWidget(self.automatic_app_selection, 3, 0)
            grid.setColumnStretch(0, 1)
            grid.setColumnStretch(1, 0)
        else:
            grid.addWidget(self.automatic_category_label, 0, 0)
            grid.addWidget(self.automatic_category_choice, 1, 0)
            grid.addWidget(self.automatic_app_label, 0, 1)
            grid.addWidget(self.automatic_app_selection, 1, 1)
            grid.setColumnStretch(0, 1)
            grid.setColumnStretch(1, 1)
        grid.activate()

    def _reflow_automatic_source_controls(self):
        """Keep the source-mode pair full-width and aligned at every viewport size."""
        if not hasattr(self, 'automatic_source_grid'):
            return
        grid = self.automatic_source_grid
        label = self.automatic_source_label
        widgets = (
            label,
            self.automatic_github_source_button,
            self.automatic_local_source_button,
            self.automatic_local_picker,
        )
        for widget in widgets:
            grid.removeWidget(widget)
        # The caption must not occupy a third grid column: it previously
        # shifted both source buttons to the right on desktop widths.
        grid.addWidget(label, 0, 0, 1, 2)
        grid.addWidget(self.automatic_github_source_button, 1, 0)
        grid.addWidget(self.automatic_local_source_button, 1, 1)
        if self.source_mode == 'computer':
            grid.addWidget(self.automatic_local_picker, 2, 0, 1, 2)
        grid.setColumnStretch(0, 1)
        grid.setColumnStretch(1, 1)
        grid.setColumnStretch(2, 0)
        grid.activate()
