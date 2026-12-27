"""Release job and draft/publish actions for the PackPilot main window."""
import sys
from pathlib import Path

from PySide6.QtWidgets import QFileDialog, QMessageBox, QInputDialog
from signing_manager import SigningError, inspect_key, key_status

ROOT = Path(__file__).resolve().parents[2]
SIGNING_SETTINGS = Path.home() / ".paketleme-merkezi-signing.json"


class ReleaseWorkflowActionsMixin:
    def _select_release_job(self):
        """Keep an explicitly validated job for this application for this GUI session."""
        from common_job_workspace import validate
        app = self.selected_application_id()
        if not app:
            self._require_application()
            return None
        session = self._release_session
        # Reuse the job selected in the project manager, if it belongs to this app.
        # Invalid/stale entries do not bypass the managed ownership check.
        if hasattr(self, 'recovery_panel') and hasattr(self.recovery_panel, 'job'):
            candidate = self.recovery_panel.job.text().strip()
            if candidate:
                from release_session_bridge import adopt_job
                try:
                    validate(candidate, app=app, version=self.version.text().strip() or None)
                    self._release_session = adopt_job(session, candidate, app)
                    self.release_notice.setText('Yönetilen yayın işi otomatik seçildi: ' + Path(candidate).name)
                    return self._release_session['job']
                except (ValueError, OSError, KeyError) as exc:
                    session.update(job=None, trusted_key=None)
                    QMessageBox.warning(self, 'İş seçimi geçersiz', str(exc))
                    return None
        if session['app'] == app and session['job']:
            try:
                validate(session['job'], app=app, version=self.version.text().strip() or None)
                return session['job']
            except (ValueError, OSError, KeyError):
                session.update(job=None, trusted_key=None)
        job = QFileDialog.getExistingDirectory(self, 'Yönetilen yayın işi seç: Jobs/job-... (Setup klasörü değil)', str(Path.home()))
        if not job:
            return None
        try:
            validate(job, app=app, version=self.version.text().strip() or None)
        except (ValueError, OSError, KeyError) as exc:
            QMessageBox.warning(self, 'Geçersiz yayın işi', str(exc) + '\n\nSahiplik kaydı olan Jobs/job-... klasörünü seçin.')
            return None
        session.update(app=app, job=job, trusted_key=None)
        self.recovery_panel.job.setText(job)
        self.release_notice.setText('Yayın işi seçildi: ' + Path(job).name + ' · ' + app +
                                    '. Her adımda sahiplik ve dosya kanıtları yeniden doğrulanır.')
        return job

    def _release_public_key(self):
        """Reuse the selected public key but never skip cryptographic verification."""
        session = self._release_session
        key = session['trusted_key']
        if key and Path(key).is_file():
            return key
        from signing_key_directory import key_directory as configured_signing_directory
        start_dir = configured_signing_directory(SIGNING_SETTINGS)
        default_folder = str(start_dir if start_dir.is_dir() else Path.home())
        key, _ = QFileDialog.getOpenFileName(
            self, 'Güncelleyici tarafından güvenilen Ed25519 açık anahtarı',
            default_folder, 'PEM (*.pem)')
        if key:
            session['trusted_key'] = key
        return key or None

    def _change_release_job(self):
        """Make changing the job explicit; prevent accidentally using another app's job."""
        self._release_session.update(app=None, job=None, trusted_key=None)
        self._select_release_job()

    def _automatic_prepare_publish(self):
        from automatic_workflow_state import source_phase_matches
        pending = getattr(self, '_automatic_stages', None)
        if self.thread is not None:
            self.statusBar().showMessage('Devam eden işlemin tamamlanmasını bekleyin.', 8000)
            return
        if pending:
            context = self._expert_profile_context()
            if source_phase_matches(pending, context) and pending.get('release'):
                pending['version'] = self.automatic_version_input.text().strip()
                if getattr(self, '_expert_source_pending', False):
                    self.statusBar().showMessage('Seçilen kaynak inceleniyor.', 8000)
                elif getattr(self, '_expert_source_error', False) or self._expert_profile_key != context:
                    self._check_expert_source()
                else:
                    self._automatic_source_ready(context)
                return
            if pending.get('phase') == 'source' and pending.get('context') != context:
                self._automatic_stages = None
            else:
                QMessageBox.information(self, 'Otomatik işlem', 'Önceki işlem henüz tamamlanmadı. İşlem günlüğünü kontrol edin.')
                return
        self._start_automatic_stages(release=True)

    def _prepare_full_draft(self):
        return self._start_automatic_stages(release=True, setup=True)

    def _prepare_local_draft(self):
        if self.source_mode != 'computer':
            self._set_source_mode('computer')
        if not self._expert_profile_context()[2]:
            self._choose_unified_local_source(independent=True)
        if self._expert_profile_context()[2]:
            self._start_automatic_stages(release=True, setup=True)

    def _retry_local_draft(self):
        if not self._require_application():
            return
        job = self._select_release_job()
        if not job:
            return
        try:
            from common_job_workspace import validate, state
            from local_delivery import recheck_inputs
            from common_release_layout import layout
            path, owner = validate(job, self.current_app())
            recheck_inputs(path)
            if not all(state(path)['steps'].get(s) for s in ('source', 'test', 'build')):
                raise ValueError('Yerel test ve derleme kanıtları tamamlanmalı')
            destination = layout(owner['app'], owner['version'])
        except (OSError, ValueError, KeyError) as exc:
            QMessageBox.warning(self, 'Tekrar yükleme engellendi', str(exc))
            return
        if QMessageBox.question(self, 'Yalnız GitHub aday yüklemesini tekrar dene',
                f"{owner['app']} {owner['version']} · {path.name}\n"
                f'Hedef: {destination.release_repository}\n'
                'Kaynak ve paket yeniden doğrulanacak; derleme tekrarlanmayacak. '
                'Mevcut taslağın dosyaları farklıysa üzerine yazılmayacak. Resmî yayın yapılmaz. Devam edilsin mi?',
                QMessageBox.Yes | QMessageBox.No, QMessageBox.No) != QMessageBox.Yes:
            return
        self._launch([sys.executable, str(ROOT / 'src' / 'release' / 'local_delivery.py'), '--app', owner['app'],
                      '--version', owner['version'], '--job', str(path), '--approve-draft'],
                     'Yerel adayın GitHub yüklemesini yeniden dene ve uzak dosyaları doğrula',
                     workflow_stages=['Yerel iş ve paket kanıtlarını doğrula',
                                      'GitHub taslağını yükle ve uzak dosyaları doğrula'])

    def _cleanup_local_candidate(self):
        if not self._require_application():
            return
        job = self._select_release_job()
        if not job:
            return
        try:
            from common_job_workspace import validate
            path, owner = validate(job, self.current_app())
        except (ValueError, OSError) as exc:
            QMessageBox.warning(self, 'Temizlik engellendi', str(exc))
            return
        if QMessageBox.question(self, 'Geçici kaynak kopyasını temizle',
                f'{path.name}\nGitHub aday dosyaları yeniden indirilip doğrulanacak. '
                'Yalnız bu işin kaynak kopyası temizlenecek. Özgün proje, paket ve kanıtlar korunacak. '
                'Aynı işi yeniden derlemek için kaynakları yeniden seçmek gerekir. Devam edilsin mi?',
                QMessageBox.Yes | QMessageBox.No, QMessageBox.No) != QMessageBox.Yes:
            return
        self._launch([sys.executable, str(ROOT / 'src' / 'release' / 'local_delivery.py'), '--app', owner['app'],
                      '--version', owner['version'], '--job', str(path), '--cleanup-source', '--authorized'],
                     'Uzak aday dosyalarını doğrula ve yalnız geçici kaynak kopyasını temizle',
                     workflow_stages=['Uzak GitHub aday dosyalarını doğrula',
                                      'Geçici kaynak kopyasını temizle'])

    def _prepare_managed_candidate(self):
        _, mode, source = self._expert_profile_context()
        if not source:
            QMessageBox.warning(self, 'Kaynak gerekli', 'Önce paketlenecek kaynağı seçin.')
            return
        version = self.version.text().strip()
        label = source if mode == 'github' else Path(source).name
        question = (f'{label}\n\nSeçili kaynak yönetilen işe alınacak ve test edilecek. '
                    'Testler başarılı olursa paket hazırlanacak. Devam edilsin mi?')
        if QMessageBox.question(self, 'Yönetilen paket hazırlığı', question,
                                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                                QMessageBox.StandardButton.No) != QMessageBox.StandardButton.Yes:
            return
        return self._start_automatic_stages(release=False, target_version=version, setup=True)

    def _sign_managed_candidate(self):
        """Sign only the selected app's existing tested managed job with pinned trust."""
        job = self._select_release_job()
        if not job:
            return
        from common_job_workspace import validate, state
        try:
            path, owner = validate(job, app=self.current_app())
            steps = state(path)['steps']
            if not all(item in steps for item in ('source', 'test', 'build')):
                raise ValueError('İmzalama için kaynak, test ve derleme kanıtları gerekli')
        except (OSError, KeyError, ValueError) as exc:
            QMessageBox.warning(self, 'İmzalama engellendi', str(exc))
            return
        if self._ensure_or_provision_signing_key(owner['app']) is None:
            return
        trusted = self._release_public_key()
        if not trusted:
            return
        answer = QMessageBox.question(
            self, 'Yönetilen aday imza onayı',
            f"{owner['app']} {owner['version']} için yalnızca doğrulanmış Setup, kayıtlı Ed25519 anahtarıyla imzalanacak.\n"
            'Bu Authenticode imzası veya GitHub yayını değildir. Devam edilsin mi?',
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No)
        if answer != QMessageBox.StandardButton.Yes:
            return
        self._launch([sys.executable, str(ROOT / 'src' / 'signing' / 'managed_candidate_sign_cli.py'),
                      '--job', str(path), '--config', str(SIGNING_SETTINGS),
                      '--trusted-public-key', trusted, '--authorized'],
                     'Yönetilen Setup için Ed25519 imzalama ve bağımsız anahtar doğrulaması',
                     workflow_stages=['Yönetilen iş ve paket kanıtlarını doğrula',
                                      'Ed25519 imzasını oluştur ve anahtarı doğrula'])

    def _sign_mizansen_bridge(self):
        """Sign a bridge candidate without changing the registered Mizansen key."""
        if self.selected_application_id() != 'mizansen':
            QMessageBox.warning(self, 'Anahtar geçiş politikası gerekli',
                                'Bu proje için doğrulanmış eski açık anahtar politikası henüz kayıtlı değil. İmzalama engellendi.')
            return
        job = self._select_release_job()
        if not job:
            return
        from common_job_workspace import validate, state
        try:
            path, owner = validate(job, app='Mizansen')
            if not all(state(path)['steps'].get(x) for x in ('source', 'test', 'build')):
                raise ValueError('Önce GitHub kaynak, test ve derleme adımlarını tamamlayın')
            if not key_status(SIGNING_SETTINGS, 'Mizansen'):
                raise ValueError('Mizansen kalıcı yeni anahtarı kayıtlı değil')
        except (ValueError, OSError, KeyError, SigningError) as exc:
            QMessageBox.warning(self, 'Köprü imzası engellendi', str(exc))
            return
        old_key, _ = QFileDialog.getOpenFileName(
            self, 'Eski MediAsist/Mizansen Ed25519 özel anahtarını seç', str(Path.home()),
            'Ed25519 anahtar (*.key *.pem *.txt);;Tüm dosyalar (*)')
        if not old_key:
            return
        try:
            from bridge_sign_cli import LEGACY_PUBLIC_KEY_HEX
            from cryptography.hazmat.primitives import serialization
            info = inspect_key(old_key)
            raw = serialization.load_pem_public_key(info['public_pem']).public_bytes(
                serialization.Encoding.Raw, serialization.PublicFormat.Raw)
            if raw.hex() != LEGACY_PUBLIC_KEY_HEX:
                raise ValueError('Seçilen özel anahtar, mevcut kurulu Mizansen sürümlerinin güvendiği eski anahtar değil')
        except (ValueError, OSError, SigningError) as exc:
            QMessageBox.warning(self, 'Eski anahtar eşleşmedi', str(exc))
            return
        response = QMessageBox.question(
            self, 'Mizansen köprü imzası — ayrı onay',
            f"{owner['version']} sürümündeki TEST EDİLMİŞ Mizansen Setup ve manifesti eski güven anahtarıyla imzalanacak.\n\n"
            'Mizansen için kayıtlı YENİ özel anahtar değiştirilmez. GitHub taslağı veya resmî yayın oluşturulmaz.\n\n'
            'Bu işlemden sonra eski kurulu sürümde güncelleme doğrulaması gerekir. Devam edilsin mi?',
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No)
        if response != QMessageBox.StandardButton.Yes:
            return
        self._launch([sys.executable, str(ROOT / 'src' / 'signing' / 'bridge_sign_cli.py'), '--job', str(path),
                      '--config', str(SIGNING_SETTINGS), '--legacy-private-key', old_key,
                      '--authorized'], 'Mizansen: eski güven anahtarıyla köprü manifest imzası',
                     workflow_stages=['Eski anahtar ve iş kanıtlarını doğrula',
                                      'Köprü manifest imzasını oluştur ve doğrula'])

    def _sign_and_prepare_draft(self):
        """Sign tested managed candidate, upload draft and verify remote bytes."""
        job = self._select_release_job()
        if not job:
            return
        try:
            from common_job_workspace import validate, state
            path, owner = validate(job, app=self.current_app())
            from managed_job_evidence import require_candidate
            require_candidate(path, app=owner['app'])
            if not all(state(path)['steps'].get(name) for name in ('source', 'test', 'build')):
                raise ValueError('Kaynak, test ve derleme kanıtları eksik')
            from common_release_layout import layout
            destination = layout(owner['app'], owner['version'])
        except (ValueError, OSError, KeyError) as exc:
            QMessageBox.warning(self, 'Taslak hazırlığı engellendi', str(exc))
            return
        if self._ensure_or_provision_signing_key(owner['app']) is None:
            return
        key = self._release_public_key()
        if not key:
            return
        target = f'{destination.release_repository} / {destination.tag}'
        question = (f'{owner["app"]} {owner["version"]} için imzalama yapılacak ve\n'
                    f'{target} hedefinde gerçek GitHub taslağı oluşturularak dosyalar yüklenecek.\n\n'
                    'Bu işlem herkese açık dosyalar içerebilir. GitHub PR birleştirilmez, '
                    'resmî Release yayımlanmaz. Devam edilsin mi?')
        if QMessageBox.question(self, 'İmzala ve GitHub taslağı oluştur', question,
                                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                                QMessageBox.StandardButton.No) != QMessageBox.StandardButton.Yes:
            return
        self._launch([sys.executable, str(ROOT / 'src' / 'release' / 'automatic_draft_pipeline.py'),
                      '--job', str(path), '--app', owner['app'],
                      '--version', owner['version'],
                      '--config', str(SIGNING_SETTINGS), '--trusted-key', key,
                      '--approve-draft'],
                     'Ed25519 imzala → GitHub taslağı → uzak dosyaları doğrula',
                     workflow_stages=['Setup dosyasını Ed25519 ile imzala',
                                      'GitHub taslağını oluştur ve dosyaları yükle',
                                      'Uzak GitHub dosyalarını yeniden doğrula'])

    def _inspect_release_job(self):
        if not self._require_application():
            return
        job = self._select_release_job()
        if job:
            self._launch([sys.executable, str(ROOT / 'src' / 'release' / 'release_job_cli.py'), 'inspect', '--job', job,
                          '--app', self.current_app()], 'Yayın adayının yerel doğrulaması',
                         workflow_stages=['Yayın adayı ve kanıtlarını doğrula'])

    def _create_release_draft(self):
        job = self._select_release_job()
        if not job:
            return
        key = self._release_public_key()
        if not key:
            return
        try:
            from common_release_job import release_plan
            from common_release_signature_review import review
            plan = release_plan(job)
            review(plan, key)
            from release_notes import suggest_from_git
            suggested_notes = suggest_from_git(Path(job) / 'source', plan['source_commit'])
        except (ValueError, OSError, KeyError) as exc:
            QMessageBox.warning(self, 'Taslak engellendi', str(exc))
            return
        notes, accepted = QInputDialog.getMultiLineText(
            self, 'Sürüm notlarını düzenle',
            'GitHub commit başlıklarından hazırlanan taslağı inceleyip düzenleyin:',
            suggested_notes)
        if not accepted:
            return
        if not notes.strip():
            QMessageBox.warning(self, 'Sürüm notları gerekli', 'Yayın taslağı için sürüm notları boş bırakılamaz.')
            return
        target = f"{plan['repository']} / {plan['tag']}"
        question = (f'{target} hedefinde taslak GitHub Release oluşturulacak ve doğrulanmış dosyalar yüklenecek.\n'
                    'Kaynak depoda yayın oluşturulmaz. Bu işlem herkese açık dosyalar içerebilir.\n\n'
                    'Taslak oluşturmayı ve dosya yüklemeyi onaylıyor musunuz?')
        if QMessageBox.question(self, 'GitHub taslak yayın onayı', question,
                                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                                QMessageBox.StandardButton.No) != QMessageBox.StandardButton.Yes:
            return
        self._launch([sys.executable, str(ROOT / 'src' / 'release' / 'release_job_cli.py'), 'draft', '--job', job,
                      '--app', self.current_app(), '--trusted-key', key, '--approve-draft',
                      '--notes', notes],
                     'GitHub taslak Release ve uzak dosya doğrulaması',
                     workflow_stages=['Yayın planı ve imzayı doğrula',
                                      'GitHub taslak Release oluştur ve dosyaları yükle',
                                      'Uzak taslak dosyalarını doğrula'])

    def _verify_release_draft(self):
        job = self._select_release_job()
        if not job:
            return
        key = self._release_public_key()
        if key:
            self._launch([sys.executable, str(ROOT / 'src' / 'release' / 'release_job_cli.py'), 'verify-draft', '--job', job,
                          '--app', self.current_app(), '--trusted-key', key],
                         'GitHub taslak dosyalarının uzak bütünlük kontrolü',
                         workflow_stages=['Uzak GitHub taslak dosyalarını doğrula'])

    def _publish_release_job(self):
        job = self._select_release_job()
        if not job:
            return
        key = self._release_public_key()
        if not key:
            return
        try:
            from common_job_workspace import state
            from common_release_final import approval_text
            saved = state(job)['steps'].get('draft')
            if not saved:
                raise ValueError('İmzalı ve doğrulanmış taslak kaydı bulunamadı')
            exact_approval = approval_text(saved['plan'])
        except (ValueError, OSError, KeyError) as exc:
            QMessageBox.warning(self, 'Yayın engellendi', str(exc))
            return
        from release_preparation_dialog import ask_publication_approval, publication_windows_test_args
        typed, first_release = ask_publication_approval(self, exact_approval)
        if not typed:
            QMessageBox.information(self, 'Yayın iptal edildi', 'Tam yayın onayı girilmedi; yayın yapılmadı.')
            return
        context = getattr(self, '_release_preparation_context', None) or {}
        if context.get('artifact_sha256') != saved['plan']['receipt']['sha256']:
            context = {}
        test_args = publication_windows_test_args(self, context, typed)
        if test_args is None:
            return
        self._launch([sys.executable, str(ROOT / 'src' / 'release' / 'release_job_cli.py'), 'publish', '--job', job,
            '--app', self.current_app(), '--trusted-key', key, '--approval', typed,
            *(['--first-release'] if first_release else []), *test_args],
            'Onaylı GitHub yayını',
            workflow_stages=['Yayın onayı ve imzalı taslağı doğrula',
                             'GitHub sürümünü yayımla',
                             'Yayımlanan dosyaları uzaktan doğrula'])
