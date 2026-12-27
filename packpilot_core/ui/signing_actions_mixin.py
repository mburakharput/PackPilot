"""Ed25519 key management, signing settings, and Authenticode/external signing actions for MainWindow."""
from catalog import APPLICATIONS
from pathlib import Path
from PySide6.QtWidgets import QApplication
from PySide6.QtWidgets import QFileDialog
from PySide6.QtWidgets import QMessageBox
ROOT = Path(__file__).resolve().parents[2]
SIGNING_SETTINGS = Path.home() / ".paketleme-merkezi-signing.json"
from signing_manager import SigningError
from packpilot_core.ui.background_workers import _ExternalSignCancelled
from packpilot_core.ui.background_workers import _ExternalSignPreflightFailed
from signing_key_directory import centralize_keys
from signing_key_directory import key_directory as configured_signing_directory
from signing_manager import enroll_key
from signing_manager import generate_unique_key
from signing_manager import inspect_key
from signing_manager import key_status
from signing_onboarding import provision_missing_key
import sys


class SigningActionsMixin:
    def _choose_signing_directory(self):
        if self.thread is not None:
            QMessageBox.warning(self, 'İşlem sürüyor', 'İmza anahtarları işlem sürerken taşınamaz.')
            return
        chosen = QFileDialog.getExistingDirectory(
            self, 'Tüm uygulamaların Ed25519 anahtarları için ortak klasör',
            str(configured_signing_directory(SIGNING_SETTINGS).parent))
        if not chosen:
            return
        location = Path(chosen).expanduser()
        if location.resolve() == configured_signing_directory(SIGNING_SETTINGS).resolve():
            return
        notice = ('Kayıtlı tüm imza anahtarları parmak izleri kontrol edilerek yeni klasöre taşınacak.\n'
                  'Özel anahtarlar GitHub veya kaynak ZIP dosyasına aktarılmayacak.\n'
                  'OneDrive/bulut ile eşitlenen klasörleri seçmeyin.\n\n'
                  + str(location) + '\n\nDevam edilsin mi?')
        if QMessageBox.question(self, 'İmza anahtarlarını merkezileştir', notice,
                QMessageBox.Yes | QMessageBox.No, QMessageBox.No) != QMessageBox.Yes:
            return
        try:
            result = centralize_keys(SIGNING_SETTINGS, location)
            self.settings_key_directory.setText(result['directory'])
            self._refresh_signing_status()
            message = f"Ortak anahtar klasörü ayarlandı. {result['moved']} anahtar taşındı."
            if result['remnants']:
                message += '\nEski dosyalardan bazıları silinemedi; yerlerini elle kontrol edin:\n' + '\n'.join(result['remnants'])
            QMessageBox.information(self, 'Anahtar konumu güncellendi', message)
        except (SigningError, OSError, ValueError) as exc:
            QMessageBox.warning(self, 'Anahtar taşıma başarısız', str(exc))

    def _resolve_signing_app_id(self):
        app = self.selected_application_id()
        if app:
            return app
        detected = getattr(self, '_expert_source_detected_profile', None) or {}
        raw_name = str(detected.get('name') or '').strip()
        if raw_name:
            import re as _re
            matched = next((slug for label, slug in APPLICATIONS.items()
                            if label.casefold() == raw_name.casefold() or slug.casefold() == raw_name.casefold()), None)
            slug = matched or _re.sub(r'[^a-z0-9]+', '-', raw_name.casefold()).strip('-')
            if slug:
                return slug
        return None

    def _require_signing_app(self):
        app = self._resolve_signing_app_id()
        if not app:
            QMessageBox.warning(
                self, 'Uygulama seçimi gerekli',
                'Kaynak Yönetimi → Katalog kaydı alanından imza işlemi yapılacak uygulamayı seçin.')
            return None
        return app

    def _export_companion_public_pem(self, app):
        """Write a public-only .pub.pem beside the signing directory if absent.

        Never writes private key material and never overwrites an existing file.
        """
        try:
            from universal_existing_package_review import verified_signing_key
            from signing_manager import public_pem
            key = verified_signing_key(SIGNING_SETTINGS, app)
            pub_path = configured_signing_directory(SIGNING_SETTINGS) / (app + '.pub.pem')
            if not pub_path.exists() and not pub_path.is_symlink():
                with pub_path.open('xb') as stream:
                    stream.write(public_pem(key))
            return pub_path
        except (SigningError, OSError, ValueError):
            return None

    def _ensure_or_provision_signing_key(self, app):
        """Return enrolled key record or guide explicit first-time Ed25519 key creation."""
        try:
            record = key_status(SIGNING_SETTINGS, app)
        except SigningError as exc:
            QMessageBox.warning(self, 'İmza ayarı', str(exc))
            return None
        if record is not None:
            return record
        answer = QMessageBox.question(
            self, 'İlk imza anahtarı oluşturulsun mu?',
            'Bu uygulamanın Ed25519 paket imza anahtarı henüz yok.\n'
            'Güvenli yerel klasörde uygulamaya özel yeni anahtar otomatik oluşturulup kaydedilecek.\n'
            'Var olan başka uygulama anahtarlarına dokunulmayacak.\n\n'
            'Bu, Windows Authenticode kod imzası değildir. Yeni açık anahtar '
            'uygulamanın güncelleyicisine güvenli biçimde tanıtılmadan resmî yayın yapılmamalıdır.\n'
            'Özel anahtarı ayrıca güvenli biçimde yedeklemelisiniz.\n\nOluşturulsun mu?',
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No)
        if answer != QMessageBox.StandardButton.Yes:
            return None
        try:
            record, created = provision_missing_key(SIGNING_SETTINGS, app)
            pub_path = self._export_companion_public_pem(app)
            self._refresh_signing_status()
            if created:
                extra = (f'\nAçık anahtar dosyası: {pub_path}' if pub_path else '')
                QMessageBox.information(
                    self, 'Yeni anahtar hazır',
                    'Yeni Ed25519 anahtarı kaydedildi. Açık anahtar parmak izi:\n'
                    + record['fingerprint'] + extra
                    + '\n\nAnahtar yedeği ve güncelleyici güven geçişi gereklidir.')
            return record
        except (SigningError, OSError) as exc:
            QMessageBox.warning(self, 'Anahtar oluşturulamadı', str(exc))
            return None

    def _registered_key_info(self):
        app = self.selected_application_id()
        if not app:
            raise SigningError('Önce katalogdan bir uygulama seçin.')
        from universal_existing_package_review import verified_signing_key
        from signing_manager import fingerprint, public_pem
        key = verified_signing_key(SIGNING_SETTINGS, app)
        return {'fingerprint': fingerprint(key), 'public_pem': public_pem(key)}

    def _copy_signing_fingerprint(self):
        try:
            info = self._registered_key_info()
            QApplication.clipboard().setText(info['fingerprint'])
        except (SigningError, OSError) as exc:
            QMessageBox.warning(self, 'Anahtar doğrulanamadı', str(exc))

    def _verify_registered_key(self):
        try:
            info = self._registered_key_info()
            self._refresh_signing_status()
            QMessageBox.information(self, 'Anahtar doğrulandı',
                'Özel anahtar, kayıtlı açık anahtar parmak iziyle eşleşiyor.\n\n'
                + info['fingerprint'] + '\n\n'
                'Bu yerel doğrulama GitHub güncelleyici güven zincirini doğrulamaz.')
        except (SigningError, OSError) as exc:
            QMessageBox.warning(self, 'Anahtar doğrulanamadı', str(exc))

    def _export_public_key(self):
        app = self._require_signing_app()
        if not app:
            return
        try:
            info = self._registered_key_info()
        except (SigningError, OSError) as exc:
            QMessageBox.warning(self, 'Anahtar doğrulanamadı', str(exc))
            return
        destination, _ = QFileDialog.getSaveFileName(self, 'Yalnızca Ed25519 AÇIK anahtarını dışa aktar',
            str(configured_signing_directory(SIGNING_SETTINGS) / (app + '.pub.pem')), 'Açık anahtar (*.pem)')
        if not destination:
            return
        target = Path(destination).expanduser().resolve()
        if target.exists():
            QMessageBox.warning(self, 'Dosya mevcut', 'Var olan dosyanın üzerine yazılmadı.')
            return
        try:
            # Exclusive creation: private material is never exported.
            with target.open('xb') as stream:
                stream.write(info['public_pem'])
            QMessageBox.information(self, 'Açık anahtar dışa aktarıldı',
                'Yalnızca açık anahtar kaydedildi. Özel anahtar GitHub’a gönderilmedi.')
        except OSError as exc:
            QMessageBox.warning(self, 'Kaydetme hatası', str(exc))

    def _register_key(self):
        app = self._require_signing_app()
        if not app:
            return
        chosen, _ = QFileDialog.getOpenFileName(self, 'Ed25519 özel anahtarını seç', str(Path.home()), 'PEM anahtar (*.pem *.key);;Tüm dosyalar (*)')
        if not chosen:
            return
        try:
            info = inspect_key(chosen)
        except SigningError as exc:
            QMessageBox.warning(self, 'Anahtar okunamadı', str(exc))
            return
        existing = key_status(SIGNING_SETTINGS, app)
        if existing and existing['fingerprint'] != info['fingerprint']:
            if QMessageBox.warning(self, 'Anahtar değiştirme onayı',
                'Kayıtlı anahtarın parmak izi farklı. Yeni anahtara geçiş mevcut kurulu sürümlerin güncellemesini bozabilir.\n\n'
                'Eski özel anahtar dosyası silinmeyecek. Kayıt değiştirilsin mi?',
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No) != QMessageBox.StandardButton.Yes:
                return
        answer = QMessageBox.question(self, 'Açık anahtar parmak izini onayla',
            'Bu anahtarın açık anahtar parmak izi:\n' + info['fingerprint'] +
            '\n\nBağımsız olarak doğruladığın anahtarla eşleşiyorsa kaydet.\n'
            'Özel anahtarın içeriği asla ayarlara kopyalanmaz.',
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No)
        if answer != QMessageBox.StandardButton.Yes:
            return
        try:
            enroll_key(SIGNING_SETTINGS, app, chosen, info['fingerprint'])
            centralize_keys(SIGNING_SETTINGS, configured_signing_directory(SIGNING_SETTINGS))
            self._export_companion_public_pem(app)
            self._refresh_signing_status()
        except SigningError as exc:
            QMessageBox.warning(self, 'Kayıt başarısız', str(exc))

    def _generate_key(self):
        app = self.selected_application_id()
        if not app:
            QMessageBox.warning(self, 'Uygulama seçimi gerekli',
                                'Kaynak Yönetimi → Katalog kaydı alanından PackPilot veya imza anahtarı oluşturacağınız uygulamayı seçin.')
            return
        try:
            if key_status(SIGNING_SETTINGS, app) is not None:
                QMessageBox.information(self, 'İmza anahtarı kayıtlı',
                                        'Bu uygulamanın kayıtlı imza anahtarını kullanın.')
                return
        except (SigningError, OSError) as exc:
            QMessageBox.warning(self, 'İmza ayarı okunamadı', str(exc))
            return
        destination = str(configured_signing_directory(SIGNING_SETTINGS) / (app + '.key'))
        notice = ('Yeni ve benzersiz Ed25519 anahtarı yalnızca bu bilgisayarda oluşturulacak.\n'
                  'Anahtarı GitHub veya buluta yüklemeyin; güvenli yedek alın.\n\n'
                  'ÖNEMLİ: Eski kurulu sürümlere yeni açık anahtar güvenli bir geçiş\n'
                  'güncellemesiyle tanıtılmadan yeni anahtarla resmî yayın YAPMAYIN.\n\n'
                  'Anahtar oluşturulsun mu?')
        if QMessageBox.question(self, 'Yeni uygulama anahtarı', notice,
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No) != QMessageBox.StandardButton.Yes:
            return
        try:
            result = generate_unique_key(SIGNING_SETTINGS, app, destination)
            pub_path = self._export_companion_public_pem(app)
            self._refresh_signing_status()
            extra = (f'\nAçık anahtar dosyası: {pub_path}' if pub_path else '')
            QMessageBox.information(self, 'Anahtar oluşturuldu',
                'Açık anahtar parmak izi:\n' + result['fingerprint'] + extra +
                '\n\nAçık anahtar geçişi yapılana kadar resmî yayında kullanmayın.')
        except (SigningError, OSError) as exc:
            QMessageBox.warning(self, 'Anahtar oluşturulamadı', str(exc))

    def _begin_external_sign_preflight(self):
        """Start one visible journal before opening the first blocking dialog.

        A preflight stage is evidence of a GUI check only; the subprocess must
        independently recheck the selected file/key before it can sign.
        """
        from external_signing_journal import EXTERNAL_SIGN_STAGES
        self._journal_cleanup_generation += 1
        self._external_sign_preflight_history = []
        self._external_sign_journal_active = True
        self._journal_open = True
        self._journal_report_open = False
        self._journal_report_ready = False
        self.log_detail_visible = False
        self._source_inspection_journal_active = False
        self._workflow_stage_plan = EXTERNAL_SIGN_STAGES
        self.operation_kind = 'local_sign'
        self.operation_description = 'Dış paket: dosya seçimi ve yerel imzalama'
        self.operation_log_lines = []
        self._summary_log_lines.clear()
        self._pending_log_lines.clear()
        self._active_work_detail = None
        self._overall_progress = None
        self._final_stage_percent = (None, None)
        self.progress_phase_title.setText('Dış paket dosyası seçiliyor')
        self.progress_phase_title.show()
        self._external_sign_preflight_step(1, 'İmzalanacak EXE/ZIP dosyası bekleniyor')

    def _external_sign_preflight_step(self, number, description):
        """Advance the same chronological journal through a *verified* GUI step."""
        from external_signing_journal import stage_message
        event = stage_message(number)
        self.operation_log_lines.append(event)
        self._external_sign_preflight_history.append(event)
        self.progress_phase_title.setText(description)
        self.progress_phase_title.show()
        self._refresh_stage_journal()
        self._update_compact_journal()

    def _finish_external_sign_preflight(self, *, failed=False):
        """Leave the unfinished step visible; never turn cancellation green."""
        self._external_sign_preflight_history = []
        message = ('Dış paket imzalama ön kontrolü başarısız.' if failed
                   else 'Dış paket imzalama kullanıcı tarafından iptal edildi.')
        self.operation_log_lines.append(message)
        self.progress_phase_title.setText(message)
        self._refresh_stage_journal(1 if failed else 130)
        self._update_compact_journal()

    def _sign_external_package(self):
        """Sign a user-supplied file without manufacturing build/release evidence."""
        if self.thread is not None:
            QMessageBox.information(self, 'İşlem devam ediyor',
                                    'Devam eden işlem tamamlandıktan sonra paket seçebilirsiniz.')
            return
        self._begin_external_sign_preflight()
        launched = False
        failed = False
        try:
            self._external_sign_package_dialogs()
            launched = self.thread is not None
        except _ExternalSignCancelled:
            pass
        except _ExternalSignPreflightFailed:
            failed = True
        finally:
            if not launched:
                self._finish_external_sign_preflight(failed=failed)

    def _record_dialog_journal_event(self, message, *, title=None, exit_code=None):
        """Record dialog-driven missing-file, failure, or cancel outcomes in the journal."""
        if not hasattr(self, 'operation_log_lines') or not isinstance(self.operation_log_lines, list):
            return
        self.operation_log_lines.append(message)
        if hasattr(self, 'progress_phase_title') and title:
            self.progress_phase_title.setText(title)
            self.progress_phase_title.show()
        if hasattr(self, '_refresh_stage_journal') and exit_code is not None:
            self._refresh_stage_journal(exit_code)
        if hasattr(self, '_update_compact_journal'):
            self._update_compact_journal()

    def _sign_package(self, method='current'):
        # The three visible Expert Mode actions call one verified signing
        # pipeline with an explicit method; no modal method picker is needed.
        if self.thread is not None:
            return
        if method not in ('current', 'previous', 'external'):
            raise ValueError('Bilinmeyen paket imzalama yöntemi')
        if method == 'external':
            return self._sign_external_package()
        force_recovery = method == 'previous'
        # Verify the exact build BEFORE asking to create an Ed25519 key. An
        # unavailable build must result in a clear warning, never a silent click
        # or unnecessary key provisioning.
        recovered = False
        try:
            from expert_verified_signing import verified_current_build
            if force_recovery:
                raise ValueError('Önceki PackPilot paketini dosyadan seçeceksiniz.')
            artifact, receipt, context = verified_current_build(self)
        except (ValueError, OSError, KeyError) as exc:
            self._record_dialog_journal_event(
                f'İmzalama için etkin derleme kaydı bulunamadı: {exc}. Önceki paket seçimi bekleniyor.',
                title='Önceki derleme paketi seçiliyor',
            )
            # Previous runs and UI refreshes can discard in-memory build state.
            # Recover ONLY from the user-selected artifact and its own receipt.
            if QMessageBox.question(
                self, 'Önceki derlemeye devam et',
                'Bu oturumda etkin derleme kaydı bulunamadı:\n' + str(exc) +
                '\n\nÖnceden oluşturduğunuz EXE/ZIP dosyasını ve yanındaki'
                ' derleme makbuzunu yeniden doğrulayarak imzalamaya devam edebilirsiniz.'
                '\nMevcut paket değiştirilmeyecek veya yeniden derlenmeyecek.'
                '\n\nMevcut paketi seçmek ister misiniz?',
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.Yes) != QMessageBox.StandardButton.Yes:
                self._record_dialog_journal_event(
                    'İmzalama kullanıcı tarafından iptal edildi (önceki paket seçilmedi).',
                    title='İmzalama iptal edildi',
                    exit_code=130,
                )
                return
            from signing_dialog_default_folder import preferred_signing_folder
            chosen, _ = QFileDialog.getOpenFileName(
                self, 'Önceki doğrulanmış paketi seç', preferred_signing_folder(self),
                'Windows paketleri (*.exe *.zip)')
            if not chosen:
                self._record_dialog_journal_event(
                    'İmzalama kullanıcı tarafından iptal edildi (dosya seçilmedi).',
                    title='İmzalama iptal edildi',
                    exit_code=130,
                )
                return
            try:
                from expert_verified_signing import verified_recovery_build
                artifact, receipt, context, recovered_result = verified_recovery_build(
                    self, chosen, allow_unselected=True)
            except (ValueError, OSError, KeyError, TypeError) as recovery_error:
                self._record_dialog_journal_event(
                    f'Önceki paket kurtarılamadı: {recovery_error}',
                    title='Paket kurtarma başarısız',
                    exit_code=1,
                )
                QMessageBox.warning(self, 'Paket kurtarılamadı', str(recovery_error))
                return
            if QMessageBox.question(
                self, 'Mevcut paketten imzalamaya devam',
                f'Paket: {artifact.name}\nSürüm: {receipt["version"]}\n'
                f'SHA-256: {receipt["sha256"]}\n\n'
                'Paket ve derleme makbuzu doğrulandı. Bu işlem testleri yeniden'
                ' çalıştırmaz ve yayın izni vermez.\n'
                'Eski derlemeyi yeniden oluşturmadan yerel imzalamaya devam edilsin mi?',
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No) != QMessageBox.StandardButton.Yes:
                self._record_dialog_journal_event(
                    'Mevcut paketten imzalama kullanıcı tarafından iptal edildi.',
                    title='İmzalama iptal edildi',
                    exit_code=130,
                )
                return
            recovered = True
            app = recovered_result['recovery_app']
            # Display the verified selection only after the operator accepts it.
            # The receipt is proof of build integrity, not of release authority.
            known_name = next((name for name, key in APPLICATIONS.items() if key == app), None)
            if known_name is None and not recovered_result.get('recovery_local_unregistered'):
                self._record_dialog_journal_event(
                    'Derlemenin kayıtlı uygulama bilgisi artık mevcut değil; imzalama durduruldu.',
                    title='Kayıtlı uygulama gerekli',
                    exit_code=1,
                )
                QMessageBox.warning(self, 'Kayıtlı uygulama gerekli',
                                    'Derlemenin uygulama kaydı artık mevcut değil.')
                return
            if known_name is not None and self.app_choice.currentText() != known_name:
                self.category_choice.setCurrentText('Windows Uygulamaları')
                self.app_choice.setCurrentText(known_name)
            self.version.setText(receipt['version'])
            context = self._expert_profile_context()
        else:
            app = self.selected_application_id()
            if not app:
                # Resolve signing key identity for a verified local build even when no catalog
                # entry is selected in the dropdown (match catalog name first, else safe slug).
                import re as _re
                raw_name = str(receipt.get('name') or artifact.stem or '').strip()
                matched = next((slug for label, slug in APPLICATIONS.items()
                                if label.casefold() == raw_name.casefold() or slug.casefold() == raw_name.casefold()), None)
                app = matched or _re.sub(r'[^a-z0-9]+', '-', raw_name.casefold()).strip('-')
                if not app:
                    app = self._require_signing_app()
                    if not app:
                        self._record_dialog_journal_event(
                            'İmzalama durduruldu: uygulama kimliği seçilmedi.',
                            title='Uygulama seçimi gerekli',
                            exit_code=1,
                        )
                        return
        record = self._ensure_or_provision_signing_key(app)
        if record is None:
            self._record_dialog_journal_event(
                'İmzalama durduruldu: Ed25519 imza anahtarı hazırlanmadı veya iptal edildi.',
                title='İmza anahtarı gerekli',
                exit_code=130,
            )
            return
        chosen = str(artifact)
        if QMessageBox.question(self, 'Yerel paket imzalama',
            f'{Path(chosen).name} dosyası kayıtlı Ed25519 anahtarıyla imzalanacak.\n'
            'Bu işlem Windows Authenticode imzası veya GitHub yayını değildir. Devam edilsin mi?',
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No) != QMessageBox.StandardButton.Yes:
            self._record_dialog_journal_event(
                'Yerel paket imzalama kullanıcı tarafından iptal edildi.',
                title='İmzalama iptal edildi',
                exit_code=130,
            )
            return
        self._expert_local_sign_pending = {
            'context': context, 'artifact': chosen, 'sha256': receipt['sha256'],
            'app': app, 'config': str(SIGNING_SETTINGS), 'recovered': recovered,
            'detached': recovered, 'version': receipt['version']}
        self._launch([sys.executable, str(ROOT / 'src' / 'signing' / 'signing_cli.py'), '--config', str(SIGNING_SETTINGS), '--app', app,
                      '--artifact', chosen, '--expected-sha256', receipt['sha256']],
                     'Doğrulanmış derleme çıktısının yerel Ed25519 imzası',
                     workflow_stages=['Paket ve Ed25519 anahtarını doğrula',
                                      'Yerel imzayı oluştur ve bütünlüğü denetle'])

    def _sign_reviewed_candidate(self):
        app = self._require_signing_app()
        if not app:
            self._record_dialog_journal_event(
                'Aday paket imzalama durduruldu: uygulama seçimi gerekli.',
                title='Uygulama seçimi gerekli',
                exit_code=1,
            )
            return
        if self._ensure_or_provision_signing_key(app) is None:
            self._record_dialog_journal_event(
                'Aday paket imzalama durduruldu: Ed25519 imza anahtarı hazırlanmadı.',
                title='İmza anahtarı gerekli',
                exit_code=130,
            )
            return
        artifact, _ = QFileDialog.getOpenFileName(self, 'İmzalanacak aday paketi seç', str(Path.home()), 'Paket (*.zip *.exe)')
        if not artifact:
            self._record_dialog_journal_event(
                'Aday paket imzalama iptal edildi (paket dosyası seçilmedi).',
                title='İmzalama iptal edildi',
                exit_code=130,
            )
            return
        candidate, _ = QFileDialog.getOpenFileName(self, 'Aday kanıtı JSON dosyasını seç', str(Path(artifact).parent), 'JSON (*.json)')
        if not candidate:
            self._record_dialog_journal_event(
                'Aday paket imzalama iptal edildi (aday kanıtı JSON seçilmedi).',
                title='İmzalama iptal edildi',
                exit_code=130,
            )
            return
        public_key, _ = QFileDialog.getOpenFileName(self, 'Bağımsız olarak doğrulanmış açık anahtarı seç', str(Path.home()), 'PEM (*.pem)')
        if not public_key:
            self._record_dialog_journal_event(
                'Aday paket imzalama iptal edildi (açık anahtar PEM seçilmedi).',
                title='İmzalama iptal edildi',
                exit_code=130,
            )
            return
        if QMessageBox.question(self, 'Aday paket imzası',
                'Seçilen aday ve anahtar eşleşmeleri kontrol edilerek yerel Ed25519 imzası oluşturulacak. '
                'Bu işlem GitHub yayını yapmaz. İmzalamayı onaylıyor musunuz?',
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No) != QMessageBox.StandardButton.Yes:
            self._record_dialog_journal_event(
                'Aday paket imzalama kullanıcı tarafından iptal edildi.',
                title='İmzalama iptal edildi',
                exit_code=130,
            )
            return
        self._launch([sys.executable, str(ROOT / 'src' / 'signing' / 'candidate_signing_cli.py'),
            '--config', str(SIGNING_SETTINGS), '--app', app, '--artifact', artifact,
            '--candidate', candidate, '--trusted-public-key', public_key,
            '--operator-approved'], 'Doğrulanmış adayın yerel imzalanması',
            workflow_stages=['Aday kanıtı ve anahtarı doğrula',
                             'Yerel imzayı oluştur ve bütünlüğü denetle'])
