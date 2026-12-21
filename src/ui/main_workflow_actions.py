"""Expert/automatic workflow adapters extracted from PackPilot's main window.

Methods retain the original call signatures and GUI authorization boundaries.
This module never starts operations implicitly or changes release approvals.
"""
import json
import sys
from pathlib import Path
from zipfile import BadZipFile
from PySide6.QtWidgets import QMessageBox, QCheckBox, QComboBox, QLineEdit, QDialog
from catalog import APPLICATIONS, SELF_APP
from visual_identity import APP_NAME
from source_path_display import format_source_selection
from signing_manager import key_status, SigningError
from signing_onboarding import provision_missing_key

ROOT = Path(__file__).resolve().parents[2]
SIGNING_SETTINGS = Path.home() / ".paketleme-merkezi-signing.json"

class MainWorkflowActionsMixin:
    def _schedule_test_progress_repaint(self):
        """Coalesce UI-only repaints; measured values and raw logs are never dropped."""
        if getattr(self, '_test_progress_repaint_pending', False):
            return
        from PySide6.QtCore import QTimer
        self._test_progress_repaint_pending = True
        QTimer.singleShot(150, self._flush_test_progress_repaint)

    def _flush_test_progress_repaint(self):
        self._test_progress_repaint_pending = False
        if getattr(self, '_overall_progress', None) is not None:
            self._render_overall_progress()

    def _record_automatic_progress(self, message):
        import re
        # The source-owned build command can run for minutes without emitting
        # PACKAGING_PROGRESS. Count only completed compiler milestones, never
        # elapsed time or raw number of log lines.
        model = getattr(self, '_overall_progress', None)
        if model is not None and model.stage == 3 and not message.startswith('PACKAGING_PROGRESS='):
            from build_log_progress import BuildLogMilestones
            tracker = getattr(self, '_build_log_milestones', None)
            if tracker is None:
                tracker = BuildLogMilestones()
                self._build_log_milestones = tracker
            observed = tracker.accept(message)
            if observed is not None:
                fraction, label = observed
                model.observe({'phase': 'compiler-milestones', 'completed': round(fraction * 1000),
                               'total': 1000, 'unit': 'steps',
                               'work_offset': 0, 'work_share': 1})
                self._build_milestone_label = label
                self._render_overall_progress()
        if message.startswith('[1]'):
            self._build_log_milestones = None
            self._build_milestone_label = ''
        if not hasattr(self, '_automatic_progress_active'):
            self._reset_automatic_progress()
        if message.startswith('PACKAGING_WORKLOAD=') and getattr(self, '_overall_progress', None) is not None:
            from overall_progress import OverallProgress
            self._overall_progress = OverallProgress(plan=json.loads(message.split('=', 1)[1]))
            self._render_overall_progress()
            return
        if message.startswith('SOURCE_RESOURCE_AUDIT=') and getattr(self, '_overall_progress', None) is not None:
            try:
                self._overall_progress.workload(json.loads(message.split('=', 1)[1]))
                self._render_overall_progress()
            except (ValueError, TypeError, AttributeError):
                pass
        if message.startswith('PACKAGING_PROGRESS='):
            from packaging_contract import validate_progress
            try:
                measured = validate_progress(json.loads(message.split('=', 1)[1]))
            except (ValueError, TypeError, KeyError):
                return
            if measured.get('phase') == 'cleanup' and getattr(self, '_overall_progress', None) is not None:
                return
            if (measured.get('phase') == 'project-tests'
                    and measured.get('unit') in ('tests', 'files')
                    and measured.get('percent') is not None):
                self._test_progress_snapshot = measured.copy()
            if measured.get('phase') == 'project-tests' and measured.get('failed', 0):
                self.operation_phase.setText(
                    f"Test başarısız: {measured['failed']} · "
                    f"{measured.get('last_test', '')}"[:260])
            self._measured_progress = measured
            from journal_responsive_metrics import measured_substep
            target = measured_substep(measured)
            if target is not None:
                route, key, value = target
                if getattr(self, '_expert_journal_route', None) == route:
                    if not isinstance(getattr(self, '_journal_measured_substeps', None), dict):
                        self._journal_measured_substeps = {}
                    prior = self._journal_measured_substeps.get((route, key), 0)
                    self._journal_measured_substeps[(route, key)] = max(prior, value)
                    for row in getattr(self, 'journal_stage_rows', ()):
                        if (row.property('stageRoute'), row.property('stageKey')) == (route, key):
                            self._set_journal_stage_percent(row, row.property('stageStatus'), row.property('stageNumber'))
            if getattr(self, '_overall_progress', None) is not None:
                self._overall_progress.observe(measured)
                if measured.get('phase') == 'project-tests' and not measured.get('failed') and not measured.get('error'):
                    self._schedule_test_progress_repaint()
                else:
                    self._render_overall_progress()
                return
            percent = measured['percent']
            if (getattr(self, '_expert_test_only', False) and measured['phase'] == 'project-tests'
                    and percent is not None):
                self._final_stage_percent = (2, min(99, percent))
                for row in self.journal_stage_rows:
                    if row.property('stageNumber') == 2:
                        self._set_journal_stage_percent(row, row.property('stageStatus'), 2)
                self.progress_phase_title.setText('Proje testleri')
                self.progress_phase_title.show()
                self.progress_status.show()
            self.operation_progress.setRange(0, 100 if percent is not None else 0)
            self.operation_progress.setVisible(percent is not None)
            if percent is not None:
                self.operation_progress.setValue(percent)
            phase_name = {
                'source-preparation': 'Kaynak dosyaları hazırlanıyor',
                'source-copy': 'Kaynak dosyaları kopyalanıyor',
                'project-tests': 'Proje testleri çalıştırılıyor',
                'technology-build': 'Uygulama derleniyor',
                'cleanup': 'Geçici dosyalar temizleniyor',
            }.get(measured.get('phase'))
            if phase_name and getattr(self, '_overall_progress', None) is None:
                self.progress_phase_title.setText(phase_name)
            self.progress_status.setText(f'%{percent}' if percent is not None else '')
            self.progress_status.setVisible(percent is not None)
            if percent is not None:
                if measured['phase'] == 'project-tests' and measured['unit'] == 'tests':
                    failed = measured.get('failed', 0) + measured.get('error', 0)
                    self.progress_estimate_hint.setText(
                        f"Testler: {measured['completed']}/{measured['total']} · %{percent}"
                        + (f" · Başarısız: {failed}" if failed else ''))
                else:
                    self.progress_estimate_hint.setText(
                        f"Doğrulanan iş: {measured['completed']}/{measured['total']} {measured['unit']}")
                self.progress_estimate_hint.show()
            return
        stage = re.fullmatch(r'\[(\d+)\]\s+(.+)', message.strip())
        if stage:
            if getattr(self, '_overall_progress', None) is not None:
                self._overall_progress.enter(int(stage.group(1)))
                self._render_overall_progress()
            if self._automatic_progress_active:
                self._set_automatic_progress(self._automatic_progress_active, 'Tamamlandı')
            title = stage.group(2).casefold()
            if 'kaynak' in title and 'sürüm' not in title:
                key = 'source'
            elif 'sürüm' in title or 'doğrula' in title:
                key = 'app'
            elif any(token in title for token in ('kurulum', 'paket', 'setup', 'build', 'derle')):
                key = 'setup'
            elif 'test' in title:
                key = 'tests'
            else:
                key = 'app'
            if key == 'setup' and self._automatic_progress_states['tests'] == 'Bekliyor':
                self._set_automatic_progress('tests', 'Atlandı')
            self._automatic_progress_active = key
            self._set_automatic_progress(key, 'Çalışıyor')
            if getattr(self, '_automatic_operation_active', False):
                self._measured_progress = None
                self.operation_progress.setRange(0, 0)
                self.operation_progress.setTextVisible(False)
                self.operation_progress.setVisible(getattr(self, '_overall_progress', None) is not None)
                self.progress_phase_title.setText(stage.group(2).strip().rstrip('.') + '…')
                self.progress_status.setText('')
                self.progress_status.hide()
                if getattr(self, '_overall_progress', None) is not None:
                    self._render_overall_progress()
                # Progress percentage is supplied by _refresh_stage_journal.
        elif message.startswith(('GitHub commit doğrulandı:', 'LOCAL_SOURCE_VERIFIED=')):
            self._set_automatic_progress('source', 'Doğrulandı')
        elif message.startswith(('SIGNING_STAGE=key-check', 'SIGNING_STAGE=signing')):
            if self._automatic_progress_active:
                self._set_automatic_progress(self._automatic_progress_active, 'Tamamlandı')
            self._automatic_progress_active = 'security'
            self._set_automatic_progress('security', 'Çalışıyor')
        elif message == 'SIGNING_STAGE=verified' or message.startswith('AUTO_SIGNING_EVIDENCE='):
            self._set_automatic_progress('security', 'Doğrulandı')
            self._automatic_progress_active = None
        elif message.startswith('AUTO_SIGNING_UNAVAILABLE='):
            if self._automatic_progress_active == 'setup':
                self._set_automatic_progress('setup', 'Tamamlandı')
            self._set_automatic_progress('security', 'Atlandı veya desteklenmiyor')
            self._automatic_progress_active = None
        elif message.startswith('FINAL_OUTPUT_VERIFIED=') or message.startswith('PACKAGE_REVIEW_STAGE=integrity-verified'):
            self._set_automatic_progress('files', 'Doğrulandı')
        elif message.startswith('AUTO_RELEASE_READINESS='):
            if self._automatic_progress_active:
                self._set_automatic_progress(self._automatic_progress_active, 'Tamamlandı')
            self._automatic_progress_active = None
            self._set_automatic_progress('result', 'Tamamlandı')
            if self._automatic_progress_states['cleanup'] == 'Bekliyor':
                self._set_automatic_progress('cleanup', 'Çalışıyor')
        elif message.startswith('WORKSPACE_CLEANUP_DETAIL='):
            try:
                detail = json.loads(message.split('=', 1)[1])
                self._cleanup_detail = detail
                self._set_automatic_progress('cleanup', 'Başarısız · ' + str(detail.get('code')))
                self.automatic_progress_rows['cleanup'][1].setToolTip(
                    str(detail.get('failed_path')) + '\n' + str(detail.get('reason')))
            except (ValueError, TypeError, KeyError):
                pass
        elif message.startswith('WORKSPACE_CLEANUP='):
            if message == 'WORKSPACE_CLEANUP=completed':
                self._cleanup_detail = None
            value = message.split('=', 1)[1].split(';', 1)[0]
            cleanup_status = {'completed': 'Tamamlandı', 'retained': 'Atlandı · yeniden deneme için korundu',
                              'failed': 'Başarısız'}.get(value, 'Doğrulanmadı')
            self._set_automatic_progress('cleanup', cleanup_status)
        elif message.startswith('Başarısız çalışma alanı yeniden deneme için korundu: '):
            self._set_automatic_progress('cleanup', 'Atlandı · yeniden deneme için korundu')
        elif message.startswith('TAMAMLANDI:'):
            if self._automatic_progress_active:
                self._set_automatic_progress(self._automatic_progress_active, 'Tamamlandı')
                self._automatic_progress_active = None
            self._set_automatic_progress('result', 'Tamamlandı')
            if self._automatic_progress_states['cleanup'] == 'Bekliyor':
                self._set_automatic_progress('cleanup', 'Çalışıyor')

    def _launch_signed_delta_contract(self, *, app_id, target_version, output_dir, mode='delta'):
        """Both desktop modes use one verified queue/producer for delta-only.

        A GUI choice is never updater evidence. The independently signed
        capability and two installation layouts are requested explicitly.
        """
        from contract_delivery_ui import SignedDeltaDialog, signed_delta_command
        if not app_id or not target_version:
            QMessageBox.warning(self, 'Delta kimliği eksik',
                                'Uygulama kimliğini ve hedef sürümü önce doğrulayın.')
            return False
        target = Path(output_dir).expanduser()
        if not target.is_dir():
            QMessageBox.warning(self, 'Delta çıktı klasörü', 'Mevcut bir çıktı klasörü seçin.')
            return False
        dialog = SignedDeltaDialog(app_id=app_id, target_version=target_version,
                                   output_dir=target, parent=self)
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return False
        # The executable CLI re-verifies every signed capability and installed
        # file; these local directories grant neither publish nor install rights.
        state = Path.home() / '.package-pilotage' / 'local-state'
        receipts = state / 'contract-receipts'
        receipts.mkdir(parents=True, exist_ok=True)
        command = signed_delta_command(
            mode=mode, app_id=app_id, target_version=target_version,
            output_dir=target, fields=dialog.paths(),
            queue_file=state / 'contract-jobs.json', receipt_dir=receipts,
            script_dir=ROOT)
        self._launch(command, 'İmzalı delta sözleşmesi',
                     workflow_stages=['Sözleşmeyi ve imzayı doğrula',
                                      'Delta dosyalarını üret',
                                      'Çıktıları bağımsız doğrula',
                                      'Yayın devri makbuzunu kaydet'],
                     release_app=app_id)
        return True

    def _start_expert_stage_package(self, checked=False, *, automatic=False):
        """Stage 5 packages the Stage 1 source with Stage 2/4 settings.

        Never open the retired generic information dialog, and never launch
        on a format-change event. The existing generic_exe backend remains the
        authority for inspection, tests, build, package hashes and validation.
        """
        if self.thread is not None:
            QMessageBox.information(self, 'PackPilot', 'Devam eden işlem tamamlanmalı.')
            return
        if not self._expert_execution_ready():
            return
        context = self._expert_profile_context()
        values = {key: field.text().strip() for key, field in self.expert_profile_inputs.items()}
        from source_preparation_plan import validate_plan_binding
        plan = getattr(self, '_source_preparation_current', None)
        if plan is not None and not validate_plan_binding(plan, self.current_source_information()):
            QMessageBox.warning(self, 'Kaynak bilgisi değişti',
                                'Hazırlık önerileri bu kaynak/bileşen için güncel değil. Kaynağı yeniden kontrol edin.')
            return
        from expert_project_profile import validation_problems
        from source_package_adapter import supported_customization_adapter
        detected = getattr(self, '_expert_source_detected_profile', {})
        adapter = supported_customization_adapter(detected)
        issues = validation_problems(
            context, values,
            local_exists=(Path(context[2]).expanduser().exists()
                          if context[2] and context[1] == 'computer' else True),
            payload_recipe=adapter == 'inno-payload',
            source_version_locked=detected.get('_version_editable') is False)
        if issues:
            QMessageBox.warning(self, 'Paketleme bilgileri eksik',
                                'Proje Yapılandırması aşamasında tamamlayın:\n\n' +
                                '\n'.join('• ' + item for item in issues))
            return
        from package_customization_panel import load
        from package_customization_rules import validate_settings
        from generic_windows_setup import valid_version
        # The project profile contains the read-only source version. Never
        # use it as the requested release version, even when the recipe declares
        # a syntactically valid release number.
        package_values = (self.package_customization_read()
                          if hasattr(self, 'package_customization_read') else {})
        target_version = str(package_values.get('version') or '').strip()
        verified = getattr(self, '_expert_package_customization_verified', None)
        if not valid_version(target_version) or not (isinstance(verified, tuple) and
                len(verified) == 2 and verified[0] == context and
                verified[1] == package_values):
            QMessageBox.warning(self, 'Hedef sürüm doğrulanmadı',
                'Paket Yapılandırması bölümünde hedef sürümü elle girip Kaydet ve doğrula seçin.')
            return
        # Package identity is authoritative for the deliverable; project/source
        # metadata remains read-only and unchanged.
        values['name'] = str(package_values.get('name') or values['name']).strip()
        values['publisher'] = str(package_values.get('publisher') or values['publisher']).strip()
        from delivery_mode_policy import saved_mode
        from package_customization_panel import _app_id as _delivery_app_id
        selected_delivery_mode = saved_mode(self.config, _delivery_app_id(self))
        is_portable_delivery = selected_delivery_mode == 'portable_exe'
        unsupported = [] if is_portable_delivery else validate_settings(load(self), adapter=adapter)
        if unsupported:
            QMessageBox.warning(self, 'Paket yapılandırması',
                'Seçilen seçenekler mevcut derleme tarifine uygulanamıyor. Paket Yapılandırması aşamasında varsayılanlara dönün veya desteklenen ayarları seçin:\n\n' + '\n'.join(unsupported))
            return
        windows_suite = getattr(self, '_expert_source_composite', False)
        source_path = context[2]
        section = self._expert_stage_sections[4]
        fmt = section['package_format_choice']
        folder = self.expert_package_output_folder
        from output_paths import configured_output_root
        global_output = configured_output_root()
        output_path = str(global_output) if global_output is not None else folder.text().strip()
        if global_output is not None:
            folder.setText(output_path)
        if not output_path:
            QMessageBox.warning(self, 'Çıktı klasörü', 'Paket klasörünü seçin.')
            return
        # A valid source-bound Test Merkezi receipt is required by the backend;
        # navigation stays unrestricted, and build-time artifact checks remain separate.
        preview = (f"Uygulama: {values['name']}\nHedef sürüm: {target_version}\n"
                   f"Kaynak: {source_path}\n"
                   + ('Üretim yöntemi: Yalnızca Çalıştırılabilir EXE (Portable)\n'
                      if is_portable_delivery else f"Çıktı biçimi: {fmt.currentText()}\n")
                   + f"Hedef: {output_path}\n\n"
                   'Kaynak testleri önceki Test Merkezi kanıtından doğrulanır; '
                   'derleme ve paket kontrolleri ayrıca çalışır. '
                   + ('Kurulum paketi (Inno Setup/MSI/NSIS), delta yama ve GitHub yayını uygulanmayacaktır.\n\n'
                      if is_portable_delivery else 'Bu işlem imza veya GitHub yayını yapmaz.\n\n')
                   + ('Çok bileşenli Windows derleme tarifi uygulanır. Bağımlılıklar geçici çalışma alanında hazırlanır.\n\n'
                      if windows_suite and not is_portable_delivery else '')
                   + 'Paketi hazırlamak için onaylıyor musunuz?')
        if not automatic and QMessageBox.question(self, 'Paketleme ön izlemesi', preview,
                                QMessageBox.Yes | QMessageBox.No,
                                QMessageBox.No) != QMessageBox.Yes:
            return
        def field(text):
            return QLineEdit(str(text or ''))
        source = field(source_path)
        source.setProperty('managedAutomatic', False)
        source.setProperty('expertSourceMode', context[1])
        source.setProperty('expectedCommit', self._expert_source_commit)
        source.setProperty('sourceComponent', self.selected_source_component())
        source.setProperty('windowsSuite', windows_suite)
        # generic_exe --entry is a Python entry override, not Electron main.js.
        technology = values['technology'].lower()
        entry = field(values['entry'] if 'python' in technology and not windows_suite else '')
        native_name = getattr(self, '_expert_native_name', '')
        name = field(native_name if not getattr(self, '_expert_approved_setup', None) and native_name and values['name'] == self._expert_display_name
                     else values['name'])
        version = field(target_version)
        publisher = field(values['publisher'])
        is_extension = values['technology'] == 'Tarayıcı eklentisi'
        icon = field('' if is_extension or windows_suite else values['icon'])
        windowed = QCheckBox() if is_extension or windows_suite else self.expert_build_windowed
        url = field(values['url'])
        registered = getattr(self, 'registered_projects', {}).get(context[0], {})
        app_id = field(values['app_id'] or (registered.get('app_id') or context[0]
                       if registered.get('source_type') == 'local' else ''))
        recipe = QComboBox()
        # Only source file recipes are passed to the CLI selector.
        recipe_path = values['recipe'] if values['recipe'].lower().endswith(
            ('.spec', '.csproj', '.fsproj', '.vbproj')) else ''
        recipe.addItem('Kaynak derleme tarifi' if recipe_path else 'Otomatik seçim', recipe_path)
        self._start_generic_package(
            source, entry, name, folder, windowed, fmt,
            version, publisher, icon, recipe, url, app_id,
            None if windows_suite else self.expert_package_license, self.expert_build_tools,
            require_test_evidence=True)

    def _start_generic_package(self, source, entry, name, output, windowed,
                               package_format, version, publisher, icon_path, recipe_choice=None,
                               project_url=None, persistent_id=None, license_path=None, allow_tools=None,
                               require_test_evidence=False):
        if self.thread is not None:
            return
        # The generic entry point and Automatic Mode also honour package intent.
        # Never silently discard an unsupported installer override.
        from delivery_mode_policy import saved_mode
        from package_customization_panel import _app_id
        mode_code = saved_mode(self.config, _app_id(self))
        is_portable_exe = mode_code == 'portable_exe'
        effective_format = 'portable' if is_portable_exe else package_format.currentData()
        from package_customization_panel import load
        from package_customization_rules import validate_settings
        from source_package_adapter import supported_customization_adapter
        adapter = supported_customization_adapter(getattr(self, '_expert_source_detected_profile', {}))
        rejected = [] if is_portable_exe else validate_settings(load(self), adapter=adapter if require_test_evidence else 'inno')
        if rejected:
            QMessageBox.warning(self, 'Paket yapılandırması',
                'Seçili uygulamanın paket tercihlerinden bazıları bu derleme motorunda henüz uygulanamıyor.\n'
                'Önce Paket Yapılandırması aşamasında bu değerleri varsayılana alın:\n\n'
                + '\n'.join(rejected))
            return
        from generic_exe import package_name, repository

        raw = source.text().strip()
        if not raw:
            QMessageBox.warning(self, 'Kaynak gerekli', 'Bir dosya, klasör veya GitHub deposu seç.')
            return
        mode = source.property('expertSourceMode')
        local = mode == 'computer' or (mode != 'github' and Path(raw).expanduser().exists())
        if local:
            source_args = ['--source', raw]
        else:
            try:
                source_args = ['--github', repository(raw)]
            except ValueError as exc:
                QMessageBox.warning(self, 'Kaynak bulunamadı', str(exc))
                return
        # Preview is advisory; backend repeats the validation in its isolated source copy.
        selected_recipe = recipe_choice.currentData() if recipe_choice is not None else None
        windows_suite = source.property('windowsSuite')
        custom_recipe = None
        if local and Path(raw).is_dir() and not windows_suite and effective_format in ('setup', 'auto'):
            try:
                from project_roots import resolve_project_root
                from source_windows_recipe import discover
                custom_recipe = discover(resolve_project_root(Path(raw).resolve()))
            except (OSError, ValueError) as exc:
                QMessageBox.warning(self, 'Windows derleme tarifi', str(exc))
                return
        if local and not (windows_suite or custom_recipe):
            try:
                from source_candidates import discover_candidates
                options = discover_candidates(raw)
                specs = options.get('python_specs', [])
                if len(specs) > 1 and not selected_recipe:
                    from PySide6.QtWidgets import QInputDialog
                    selected_recipe, accepted = QInputDialog.getItem(
                        self, 'PyInstaller tarifi seç', 'Derleme tarifi', specs, 0, False)
                    if not accepted:
                        return
                if (len(options['python_entries']) > 1 and not entry.text().strip()
                        and not (selected_recipe or '').lower().endswith('.spec')):
                    QMessageBox.warning(self, 'Giriş dosyası seçimi gerekli',
                                        'Birden fazla Python başlangıç dosyası bulundu: ' +
                                        ', '.join(options['python_entries']))
                    return
                if len(options.get('rust_recipes', [])) > 1 and not selected_recipe:
                    QMessageBox.warning(self, 'Derleme tarifi seçimi gerekli', 'Birden fazla Cargo bin hedefi var. Birini seçin.')
                    return
                if len(options['dotnet_projects']) > 1 and not selected_recipe:
                    QMessageBox.warning(self, 'Derleme tarifi seçimi gerekli',
                                        'Birden fazla .NET projesi var. Birini seçin.')
                    return
            except (OSError, ValueError, BadZipFile) as exc:
                QMessageBox.warning(self, 'Kaynak ön kontrolü başarısız', str(exc))
                return
        from output_paths import configured_output_root
        global_output = configured_output_root()
        destination = str(global_output) if global_output is not None else output.text().strip()
        if global_output is not None:
            output.setText(destination)
        if destination and (global_output is not None or destination == output.property('automaticOutputFolder')):
            try:
                from package_output_folder import ensure_output_folder
                ensure_output_folder(destination, raw)
            except (OSError, ValueError) as exc:
                QMessageBox.warning(self, 'Çıktı klasörü oluşturulamadı', str(exc))
                return
        if not destination or not Path(destination).expanduser().is_dir():
            QMessageBox.warning(self, 'Paket klasörü gerekli', 'Var olan bir çıktı klasörü seç.')
            return
        try:
            filename = package_name(name.text())
        except ValueError as exc:
            QMessageBox.warning(self, 'Paket adı', str(exc))
            return
        if local and Path(raw).is_dir() and not (windows_suite or custom_recipe or adapter == 'inno-payload'):
            try:
                from packaging_contract import identity
                identity(Path(raw), filename, version.text() or '0.0.0', publisher.text(),
                         project_url=project_url.text().strip() if project_url is not None else '',
                         app_id=persistent_id.text().strip() if persistent_id is not None else '',
                         license_file=license_path.text().strip() or None if license_path is not None else None)
            except (OSError, ValueError) as exc:
                QMessageBox.warning(self, 'Proje kimliği gerekli', str(exc))
                return
        if mode_code == 'delta':
            self._launch_signed_delta_contract(
                app_id=(persistent_id.text().strip() if persistent_id is not None else '') or _app_id(self),
                target_version=version.text().strip(), output_dir=destination,
                mode='delta')
            return
        from contract_job_runtime import generic_setup_gate
        try:
            generic_setup_gate(mode_code)
        except ValueError as exc:
            QMessageBox.warning(self, 'Üretim yöntemi desteklenmiyor', str(exc))
            return
        command = [sys.executable, str(ROOT / 'src' / 'packaging' / 'generic_exe.py'), *source_args,
                   '--name', filename, '--output', destination, '--authorized',
                   '--use-suite-source-identity',
                   '--package-format', effective_format, '--delivery-mode', mode_code,
                   '--version', version.text().strip(), '--publisher', publisher.text().strip()]
        # A precise, non-secret installer preference contract is validated in
        # the isolated source work copy before expensive project tests/builds.
        from package_customization_panel import load as load_package_profile
        from package_customization_rules import DEFAULTS
        if not is_portable_exe:
            request = load_package_profile(self)
            selected = {key: request[key] for key in DEFAULTS
                        if key in request and request[key] != DEFAULTS[key]}
            if selected:
                command.extend(['--customization-json', json.dumps(selected, ensure_ascii=False)])
            approved_setup = getattr(self, '_expert_approved_setup', None)
            if require_test_evidence and approved_setup:
                command.extend(['--approved-setup', str(approved_setup[1]),
                                '--approved-setup-sha256', approved_setup[2]])
        # An explicit first-use enrollment prompt is shared by every source project.
        # Do not rely on the catalog or on an application-specific build recipe.
        if local and not is_portable_exe and effective_format in ('setup', 'auto'):
            try:
                from source_signing_bridge import needs_public_key, signing_app_id, bound_public_hex
                if needs_public_key(raw):
                    signing_app = signing_app_id(filename)
                    current = key_status(SIGNING_SETTINGS, signing_app)
                    if current is None:
                        answer = QMessageBox.question(
                            self, 'Ed25519 imza anahtarı gerekli',
                            f'{filename} kaynağında güncelleme doğrulaması için açık anahtar eksik.\n\n'
                            'Bu uygulamaya özel yeni Ed25519 anahtar çifti güvenli yerel dizinde oluşturulsun mu?\n'
                            'Özel anahtar kaynak klasörüne veya GitHub’a kopyalanmaz.\n'
                            'Açık anahtar yalnız geçici paketleme kopyasına aktarılır.\n\n'
                            'Mevcut kurulu sürümlerin güven anahtarı otomatik değiştirilmez; '
                            'güvenli güncelleme geçişi doğrulanmadan yayın yapılmaz.',
                            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                            QMessageBox.StandardButton.No)
                        if answer != QMessageBox.StandardButton.Yes:
                            return
                        current, created = provision_missing_key(SIGNING_SETTINGS, signing_app)
                        if created:
                            self._refresh_signing_status()
                    # Fail early on unavailable or altered local private material.
                    bound_public_hex(SIGNING_SETTINGS, signing_app)
                    command.extend(['--signing-config', str(SIGNING_SETTINGS),
                                    '--signing-app', signing_app])
            except (OSError, ValueError, SigningError, BadZipFile) as exc:
                QMessageBox.warning(self, 'Ed25519 imza ön kontrolü', str(exc))
                return
        if require_test_evidence:
            command.append('--require-test-evidence')
        if source.property('expectedCommit'):
            command.extend(['--expected-commit', source.property('expectedCommit')])
        if source.property('sourceComponent') is not None:
            command.extend(['--component', source.property('sourceComponent')])
        if (not is_portable_exe and (effective_format == 'setup' or source.property('managedAutomatic')
                                     or windows_suite or custom_recipe)):
            command.extend(['--managed-jobs', str(Path.home() / '.package-pilotage' / 'Jobs')])
        else:
            command.extend(['--source-recipe-jobs', str(Path.home() / '.package-pilotage' / 'Jobs')])
        for option, field in (('--project-url', project_url), ('--app-id', persistent_id),
                              ('--license-file', license_path)):
            if field is not None and field.text().strip():
                command.extend([option, field.text().strip()])
        if entry.text().strip() and not windows_suite:
            command.extend(['--entry', entry.text().strip()])
        if selected_recipe and not windows_suite:
            command.extend(['--recipe', selected_recipe])
        if windowed.isChecked() and not windows_suite:
            command.append('--window')
        if allow_tools is not None:
            approved = allow_tools.isChecked()
            if approved:
                command.append('--allow-build-tool-downloads')
            self.config['allow_temporary_build_tools'] = approved
            self._save_config()
        explicit_build_icon = None
        if require_test_evidence and not windows_suite:
            from source_icon_preference import build_icon_path
            try:
                context = self._expert_profile_context()
                if context[2] == raw:
                    explicit_build_icon = build_icon_path(
                        self.config, context, self.selected_source_component(),
                        self.current_source_intelligence(),
                        getattr(self, '_source_logo_selection', None))
            except ValueError as exc:
                QMessageBox.warning(self, 'Uygulama simgesi', str(exc))
                return
        if not windows_suite and (explicit_build_icon or icon_path.text().strip()):
            command.extend(['--icon', explicit_build_icon or icon_path.text().strip()])
        self._launch(command, 'Proje türünü tanı ve paket hazırla',
                     workflow_stages=['Kaynağı hazırla', 'Proje türünü tanı',
                                      'Bağımlılıkları ve testleri çalıştır', 'Paketi oluştur', 'Paketi doğrula'])

    def _update_category_workflow(self):
        """Show steps in execution order for the selected package type."""
        extension = self.category_choice.currentText() == 'Chrome / Edge Eklentileri'
        app_id = APPLICATIONS.get(self.app_choice.currentText())
        self_project = app_id == SELF_APP
        labels = self._workflow_stage_labels(extension)
        self.github_source_button.setEnabled(self.thread is None)
        self.sync_button.setEnabled(self.thread is None)
        self.suggest_version_button.setEnabled(self.thread is None)
        self.github_source_button.setChecked(self.source_mode == 'github')
        self.local_source_button.setChecked(self.source_mode == 'computer')
        # A single stage-owned source chooser replaces the old source row.
        self.local_source_row.hide()
        if hasattr(self, 'expert_source_panel'):
            github = self.source_mode == 'github'
            for control in (self.expert_category_caption, self.expert_app_caption, self.expert_app_choice_frame):
                control.setVisible(github)
            self.category_choice.setVisible(github and getattr(self, '_active_nested_route', '') == 'expert-source')
            show_source_area = not github
            self.expert_source_area_label.setVisible(show_source_area)
            self.expert_source_area.setVisible(show_source_area)
            self.expert_github_source_button.setChecked(github)
            self.expert_local_source_button.setChecked(not github)
            self.expert_github_source_button.setEnabled(self.thread is None)
            self.expert_local_source_button.setEnabled(self.thread is None)
            if hasattr(self, 'theme'):
                self._refresh_button_presentation()
            self.expert_source_area_stack.setCurrentWidget(
                self.expert_source_repository if github else self.expert_source_local_group)
            self.expert_source_path.setEnabled(self.thread is None)
            self.expert_source_repository.setEnabled(self.thread is None)
            context = self._expert_profile_context()
            if github:
                self.expert_source_repository.setText(context[2])
            chosen_path = context[2] if not github else ''
            self.expert_source_path.setText(format_source_selection(chosen_path))
            self.expert_source_path.setToolTip(chosen_path or
                'Dosya, ZIP/RAR/7z veya klasörü bu alana bırakın.')
        self.local_pr_review_button.hide()
        self.local_pr_upload_button.hide()
        app_id = APPLICATIONS.get(self.app_choice.currentText())
        self.local_source_path.setText(self._local_source_folders.get(app_id, '') if app_id else
                                       self._local_source_entries.get(None, ''))
        self._refresh_automatic_home()
        self._refresh_expert_profile()
        self.local_mode_button.setText('Yerel dosyadan derle' if self.source_mode == 'computer' else 'Yerel derleme')
        self.actions_mode_button.setEnabled(self.source_mode == 'github')
        self.sync_button.setText('Proje kopyası hazırla' if self.source_mode == 'computer' else 'Dosyaları GitHub’dan al')
        self.pr_review_button.setEnabled(self.source_mode == 'github')
        self.pr_merge_button.setEnabled(self.source_mode == 'github')
        self.pr_merge_candidate_button.setEnabled(self.source_mode == 'github')
        self.local_mode_button.setChecked(self.execution_mode == 'local')
        self.actions_mode_button.setChecked(self.execution_mode == 'actions')
        if hasattr(self, 'recovery_panel'):
            self.recovery_panel.apply_execution_mode('local' if extension else self.execution_mode)
        automatic = getattr(self, 'usage_mode', 'manual') == 'automatic'
        self.mode_switch.setVisible(not extension and not automatic)
        self.mode_summary.hide()
        if extension:
            self.mode_summary.setText('Tarayıcı eklentileri yerelde hazırlanır; mağaza yükleme adımı ayrıca planlanır.')
        elif self.source_mode == 'computer':
            self.mode_summary.setText('Yerel dosyalar ayrı bir kopyada derlenir ve test edilir.')
        elif self.execution_mode == 'actions':
            self.mode_summary.setText('GitHub Actions / Runner akışı seçildi. Derleme GitHub tarafında ilerler, ardından artifact ve kanıtlar incelenir.')
        else:
            self.mode_summary.setText('Yerel iş akışı seçildi. Derleme ve test bu bilgisayarda ilerler, ardından paket ve kanıtlar incelenir.')
        if self.source_mode == 'computer' and not self_project:
            labels[1] = 'Yerel kaynak ve sürüm'
        ordered_indices = list(labels)
        for i, (button, _) in enumerate(self.stage_panels):
            if i >= 7:
                button.setVisible(button not in (self.operation_queue_button, self.windows_test_button))
                if i == 7:
                    button.hide()
                    button.setText('Projeler ve yerel işler')
                continue
            if i in labels:
                button.setVisible(True)
                button.setText(f'{ordered_indices.index(i) + 1}  ·  {labels[i]}')
                self.stage_titles[i] = labels[i]
                button.setToolTip(labels[i])
                button.setMinimumWidth(button.sizeHint().width())
            else:
                button.setVisible(False)
        for button in (self.artifact_select_button, self.artifact_auto_button,
                       self.artifact_import_button, self.artifact_local_zip_button, self.actions_setup_review_button, self.review_link_button, self.evidence_status_button, self.evidence_next_button, self.evidence_go_button, self.artifact_download_button, self.artifact_check_button,
                       self.evidence_review_button, self.candidate_review_button,
                       self.candidate_bridge_button):
            button.setVisible(not extension and self.execution_mode == 'actions')
        for button in (self.live_preflight_button, self.job_plan_button, self.monitor_button):
            button.setVisible(not extension and self.execution_mode == 'actions')
        self.local_package_review.setVisible(True)
        for button in (self.runner_button, self.runner_ready_button, self.runner_plan_button,
                       self.runner_bundle_button, self.runner_stage_button, self.runner_install_button,
                       self.runner_registration_button, self.workflow_ready_button, self.workflow_policy_button):
            button.setVisible(not extension and self.execution_mode == 'actions')
        self.build_advanced_toggle.setVisible(True)
        self.local_extension_verify.setVisible(extension)
        if extension:
            self.release_notice.setText(
                'ZIP ve manifest doğrulamasından sonra Chrome Web Store / Edge Add-ons mağaza yüklemesini hazırlayın. Mağazaya otomatik yükleme henüz etkin değil.')
        elif self.execution_mode == 'actions':
            self.release_notice.setText(
                'Seçilen yöntem: GitHub Actions / Runner. Yerel derleme aşamaları gizlenir; GitHub artifact ve kanıtları doğrulandıktan sonra imzalama ve Release hazırlığına geçilir. Son yayın ayrıca açık onay ve bağımsız Windows test kanıtı gerektirir.')
        else:
            self.release_notice.setText(
                'Seçilen yöntem: yerel derleme. Bu bilgisayarda derle, doğrula ve imzala; ardından Release hazırlığını incele. Son yayın ayrıca açık onay ve bağımsız Windows test kanıtı gerektirir.')
        self._reflow_workflow_steps()
        visible_indexes = set(labels)
        visible_indexes.update(range(7, len(self.stage_panels)))
        current_index = self.stage_stack.currentIndex()
        fallback = ordered_indices[0] if ordered_indices else 0
        if self.stage_stack.currentWidget() in (
                getattr(self, 'release_center_panel', None), getattr(self, 'recovery_panel', None),
                getattr(self, 'dashboard_page', None)):
            # Changing the shared application selection must never navigate away
            # from the Release Center, the application list or the dashboard.
            pass
        elif getattr(self, 'usage_mode', 'manual') == 'automatic' and hasattr(self, 'home_page_index'):
            self.stage_stack.setCurrentIndex(self.home_page_index)
            self.current_stage_title.setText(APP_NAME)
            self.current_stage_hint.setText('')
        else:
            self._select_stage(current_index if current_index in visible_indexes else fallback)
        self._refresh_prechecks()
        if extension:
            self.current_stage_hint.setText('Tarayıcı eklentileri için yerel ZIP hazırlama ve mağaza öncesi doğrulama akışı gösteriliyor.')
        elif self.execution_mode == 'actions':
            self.current_stage_hint.setText('GitHub Actions akışı seçildi. Runner hazırlığı ve uzak artifact doğrulama adımları gösteriliyor.')
        else:
            self.current_stage_hint.setText('Yerel iş akışı seçildi. GitHub Runner aşamaları gizlenir; yerel derleme ve test adımları gösterilir.')
