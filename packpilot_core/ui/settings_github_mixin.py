"""Application settings, GitHub login/status, theme, tools, cache, and publisher controls for MainWindow."""
from catalog import APPLICATIONS
from packpilot_core.ui.background_workers import GitHubCheckWorker
from tool_install import PACKAGES
from pathlib import Path
from publisher_profiles import PublisherError
from PySide6.QtWidgets import QApplication
from PySide6.QtGui import QColor
from PySide6.QtWidgets import QComboBox
from PySide6.QtWidgets import QFileDialog
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import QInputDialog
from PySide6.QtWidgets import QMessageBox
from PySide6.QtGui import QPalette
from PySide6.QtWidgets import QTabWidget
from PySide6.QtCore import QThread
from github_sync import REPOSITORIES
ROOT = Path(__file__).resolve().parents[2]
from packpilot_core.ui.background_workers import ReleaseRepositoryListWorker
SIGNING_SETTINGS = Path.home() / ".paketleme-merkezi-signing.json"
from PySide6.QtCore import Slot
from publisher_profiles import approved as approved_publisher
from theme_stylesheet import build_main_stylesheet
from tool_check import check_tools
from signing_key_directory import key_directory as configured_signing_directory
from tool_install import install_command
import json
import os
from output_paths import output_location
from pr_tracking import recent_pr
from publisher_profiles import save_owner as save_owner_publisher
from publisher_profiles import save as save_publisher
import subprocess
from publisher_profiles import suggest as suggest_publisher
import sys
import webbrowser

def _main_mod():
    import main as _m
    return _m



class SettingsGithubMixin:
    def _open_settings(self):
        if self.stage_stack.currentWidget() is self.settings_page:
            self._mark_primary_navigation('settings')
            return
        self.settings_theme.setCurrentIndex(self.theme.currentIndex())
        self.settings_mode.setCurrentIndex(1 if self.config.get('default_execution_mode') == 'actions' else 0)
        self.settings_start_category.setCurrentIndex(1 if self.config.get('default_start_category') == 'extensions' else 0)
        self.settings_journal_visibility.setCurrentIndex(1 if self.config.get('journal_start_visible') is True else 0)
        self.settings_window_layout.setCurrentIndex(0 if self.config.get('window_layout', 'wide') == 'compact' else 1)
        self._refresh_publisher_profile()
        self._load_saved_release_repository()
        self._refresh_settings_release_repositories()
        self._refresh_settings_build_output()
        self.settings_key_directory.setText(str(configured_signing_directory(SIGNING_SETTINGS)))
        self.settings_publisher_name.setText(self.publisher_name.text())
        if hasattr(self, 'package_global_defaults_refresh'):
            self.package_global_defaults_refresh()
        self._settings_snapshot = self._settings_form_values()
        self._settings_return_stage = self.stage_stack.currentIndex()
        self._select_stage(self.stage_stack.indexOf(self.settings_page))
        self._mark_primary_navigation('settings')

    def _settings_form_values(self):
        return (
            self.settings_theme.currentIndex(),
            self.settings_mode.currentData(),
            self.settings_start_category.currentData(),
            self.settings_journal_visibility.currentData(),
            self.settings_window_layout.currentData(),
            self.settings_publisher_name.text(),
        )

    def _close_settings(self):
        if self.stage_stack.currentWidget() is not self.settings_page:
            return
        if self._settings_form_values() != getattr(self, '_settings_snapshot', None):
            answer = QMessageBox.question(
                self, 'Kaydedilmemiş ayarlar',
                'Kaydedilmemiş değişiklikler var. Kaydetmeden Ana Sayfaya dönülsün mü?',
                QMessageBox.Yes | QMessageBox.No, QMessageBox.No,
            )
            if answer != QMessageBox.Yes:
                return
        return_stage = getattr(self, '_settings_return_stage', 0)
        if return_stage < 0 or return_stage >= len(self.stage_panels) or self.stage_panels[return_stage][1] is self.settings_page:
            return_stage = 0
        self._open_dashboard()

    def _open_required_tools_settings(self):
        """Hazırlık ekranından Ayarlar > Gerekli Araçlar sekmesine git."""
        self._open_settings()
        if self.stage_stack.currentWidget() is self.settings_page:
            self.settings_tabs.setCurrentWidget(self.tools_tab)
            self._mark_primary_navigation('settings', route='settings-tools')

    def _save_settings_publisher(self, owner_wide=False):
        self.publisher_name.setText(self.settings_publisher_name.text())
        if owner_wide:
            self._save_owner_publisher_profile()
        else:
            self._save_publisher_profile()
        self.settings_publisher_name.setText(self.publisher_name.text())
        self._settings_snapshot = self._settings_form_values()

    def _refresh_settings_release_repositories(self):
        if getattr(self, '_settings_release_worker', None) is not None:
            return
        self.settings_release_refresh.setEnabled(False)
        self.settings_release_save.setEnabled(False)
        self.settings_release_message.setText('Bağlı GitHub hesabının depoları okunuyor…')
        worker = ReleaseRepositoryListWorker(self)
        self._settings_release_worker = worker
        worker.completed.connect(self._settings_release_repositories_loaded)
        worker.finished.connect(self._settings_release_repository_finished)
        worker.start()

    def _settings_release_repository_finished(self):
        self._settings_release_worker = None
        self.settings_release_refresh.setEnabled(True)
        self.settings_release_save.setEnabled(True)

    def _settings_release_repositories_loaded(self, records, error):
        if error:
            self.settings_release_message.setText('Depolar alınamadı: ' + error)
            return
        from release_center_profiles import configured_mapping
        try:
            saved = configured_mapping(Path.home() / '.package-pilotage' / 'release-center.json')
        except (ValueError, OSError):
            saved = {}
        old_id = saved.get('default_repository_id')
        old_name = saved.get('default_public_repository', '')
        self._settings_release_catalog = {}
        combo = self.settings_release_repository
        combo.blockSignals(True)
        combo.clear()
        combo.addItem('Yayın deposu seçin…', None)
        for record in records:
            repo_id = record.get('repository_id')
            if type(repo_id) is not int or repo_id <= 0:
                continue
            label = record['repository']
            privacy = ' · Özel (yayın için kullanılamaz)' if record.get('private') else ''
            combo.addItem(f'{label} · ID {repo_id}{privacy}', repo_id)
            self._settings_release_catalog[repo_id] = record
        index = combo.findData(old_id) if old_id else next(
            (i for i in range(1, combo.count()) if
             self._settings_release_catalog[combo.itemData(i)]['repository'].casefold() == old_name.casefold()), 0)
        combo.setCurrentIndex(index if index >= 0 else 0)
        combo.blockSignals(False)
        self._selected_release_repository_changed()
        self.settings_release_message.setText(
            f'{len(self._settings_release_catalog)} erişilebilir depo listelendi. '
            'Seçimi değiştirmek için Kaydet düğmesine basın.')

    def _save_settings_release_repository(self):
        if self.thread is not None:
            QMessageBox.warning(self, 'Yayın hedefi', 'Devam eden işlem bitmeden yayın deposu değiştirilemez.')
            return
        repo_id = self.settings_release_repository.currentData()
        record = getattr(self, '_settings_release_catalog', {}).get(repo_id)
        if not record or type(repo_id) is not int or record.get('private'):
            QMessageBox.warning(self, 'Yayın hedefi', 'GitHub listesinden herkese açık bir depo seçin.')
            return
        from release_center_profiles import save_mapping
        from release_repository_identity import resolve_id
        path = Path.home() / '.package-pilotage' / 'release-center.json'
        try:
            verified = resolve_id(repo_id)
            if verified['private'] or verified['repository'].casefold() != record['repository'].casefold():
                raise ValueError('Seçilen depo değişmiş veya özel hale gelmiş; listeyi yenileyin')
            save_mapping(path, default=verified['repository'], default_repository_id=repo_id)
        except (ValueError, OSError) as exc:
            QMessageBox.warning(self, 'Yayın deposu kaydedilemedi', str(exc))
            return
        self.settings_release_message.setText(
            f"Kaydedildi: {record['repository']} (GitHub ID: {repo_id}). "
            'Sonraki yayın hedefi iş başında yeniden doğrulanacak.')
        if hasattr(self, 'release_center_panel'):
            self.release_center_panel.refresh()

    def _save_settings(self):
        if self.thread is not None:
            QMessageBox.information(self, 'İşlem sürüyor', 'Ayarları değiştirmeden önce işlemin bitmesini bekleyin.')
            return
        self.config['theme'] = 'light' if self.settings_theme.currentIndex() else 'dark'
        self.config['default_execution_mode'] = self.settings_mode.currentData()
        self.config['default_start_category'] = self.settings_start_category.currentData()
        self.config['journal_start_visible'] = bool(self.settings_journal_visibility.currentData())
        self.config.pop('log_height', None)  # Retire the obsolete 88/200 px preference.
        self.config['window_layout'] = self.settings_window_layout.currentData()
        self._save_config()
        self._settings_snapshot = self._settings_form_values()
        self.theme.setCurrentIndex(self.settings_theme.currentIndex())
        self._journal_open = self.config['journal_start_visible']
        self._update_compact_journal()
        self.resize(*( (900, 640) if self.settings_window_layout.currentData() == 'compact' else (1280, 850) ))
        self.statusBar().showMessage('Ayarlar kaydedildi. Başlangıç iş akışı ve kategorisi sonraki açılışta uygulanır.')

    def _refresh_settings_build_output(self):
        from output_paths import DEFAULT_OUTPUT_FOLDER, configured_output_root, desktop_path
        try:
            selected = configured_output_root()
            self.settings_build_output.setText(str(selected or (desktop_path() / DEFAULT_OUTPUT_FOLDER)))
            self.settings_build_output_status.setText('Kaydedilmiş ortak hedef' if selected else 'Henüz özel hedef kaydedilmedi; masaüstü varsayılanı kullanılıyor.')
        except ValueError as exc:
            self.settings_build_output.setText('')
            self.settings_build_output_status.setText(str(exc))

    def _choose_settings_build_output(self):
        from output_paths import desktop_path
        initial = self.settings_build_output.text().strip()
        if not Path(initial).is_dir():
            initial = str(desktop_path())
        selected = QFileDialog.getExistingDirectory(self, 'Ortak derleme çıktı klasörünü seç', initial)
        if selected:
            self.settings_build_output.setText(selected)
            self.settings_build_output_status.setText('Seçildi; kullanmak için Çıktı hedefini kaydet.')

    def _create_settings_build_output(self):
        # Ask for the name first so this button cannot look like another
        # "select existing folder" action. Persisting is explicitly separate.
        from output_paths import DEFAULT_OUTPUT_FOLDER, desktop_path, create_output_directory
        name, accepted = QInputDialog.getText(
            self, 'Yeni derleme çıktı klasörü', 'Oluşturulacak yeni klasörün adı:',
            text=f'{DEFAULT_OUTPUT_FOLDER}-Yeni')
        if not accepted:
            self.settings_build_output_status.setText('Yeni klasör oluşturma iptal edildi.')
            return
        name = name.strip()
        if not name:
            QMessageBox.warning(self, 'Klasör adı gerekli', 'Yeni klasöre bir ad verin.')
            return
        initial = str(desktop_path())
        current = Path(self.settings_build_output.text().strip())
        if current.parent.is_dir():
            initial = str(current.parent)
        parent = QFileDialog.getExistingDirectory(
            self, 'Yeni klasörün oluşturulacağı üst klasörü seç', initial)
        if not parent:
            self.settings_build_output_status.setText('Yeni klasör oluşturma iptal edildi.')
            return
        try:
            target = create_output_directory(parent, name)
        except (OSError, ValueError) as exc:
            QMessageBox.warning(self, 'Klasör oluşturulamadı', str(exc))
            return
        self.settings_build_output.setText(str(target))
        self.settings_build_output_status.setText(
            'Yeni klasör oluşturuldu ve seçildi. Kullanmak için Hedefi kaydet düğmesine basın.')
        QMessageBox.information(
            self, 'Yeni klasör oluşturuldu',
            f'Klasör başarıyla oluşturuldu:\n{target}\n\n'
            'Yeni derlemelerde kullanmak için Hedefi kaydet düğmesine basın.')

    def _save_settings_build_output(self):
        if self.thread is not None:
            QMessageBox.warning(self, 'İşlem sürüyor', 'Çıktı hedefini devam eden işlem tamamlandıktan sonra değiştirin.')
            return
        from output_paths import save_output_root
        try:
            target = save_output_root(self.settings_build_output.text())
        except (OSError, ValueError) as exc:
            QMessageBox.warning(self, 'Çıktı hedefi kaydedilemedi', str(exc))
            return
        self.settings_build_output_status.setText('Tüm yeni derlemelerin hedefi: ' + str(target))
        self._refresh_output()
        if hasattr(self, 'expert_package_output_folder'):
            self.expert_package_output_folder.setText(str(target))
            self.expert_package_output_folder.setProperty('automaticOutputFolder', str(target))
            self.expert_package_output_folder.setReadOnly(True)
        if hasattr(self, 'package_customization_fields'):
            fields = self.package_customization_fields
            if 'output' in fields:
                fields['output'].setReadOnly(True)
        if hasattr(self, 'package_customization_refresh'):
            self.package_customization_refresh()

    def _output_destination(self, app):
        from output_paths import desktop_path
        custom = self.config.get('output_dirs', {}).get(app)
        try:
            return output_location(app, custom)
        except (OSError, ValueError):
            return output_location(app, desktop=desktop_path())

    def _refresh_output(self):
        if self.app_choice.currentText() in APPLICATIONS:
            self.output_path.setText(str(self._output_destination(APPLICATIONS[self.app_choice.currentText()])))

    def _choose_output(self):
        from output_paths import configured_output_root
        if configured_output_root() is not None:
            QMessageBox.information(self, 'Ortak çıktı hedefi',
                'Çıktı klasörünü Ayarlar → Geliştirici Profili bölümünden değiştirin. Tüm derleme menüleri aynı hedefi kullanır.')
            return
        app = APPLICATIONS[self.app_choice.currentText()]
        selected = QFileDialog.getExistingDirectory(self, 'Paket çıktı klasörünü seç', str(self._output_destination(app)))
        if selected:
            self.config.setdefault('output_dirs', {})[app] = selected
            self._save_config()
            self._refresh_output()

    def _open_output(self, folder=None):
        if folder is None or isinstance(folder, bool):
            folder = self._output_destination(self.current_app())
        folder = Path(folder)
        if not folder.is_dir():
            QMessageBox.information(self, 'Çıktı klasörü', 'Henüz paket oluşturulmadı. Beklenen konum:\n' + str(folder))
            return
        try:
            if sys.platform == 'win32':
                os.startfile(str(folder))
            else:
                subprocess.Popen(['xdg-open', str(folder)])
        except OSError as exc:
            QMessageBox.warning(self, 'Klasör açılamadı', str(exc))

    def _refresh_publisher_profile(self):
        repo = self.source.text().strip()
        try:
            status = getattr(self, '_last_github_connection', None) or {}
            suggestion = suggest_publisher(repo, status.get('account') if status.get('connected') else None)
            saved = approved_publisher(repo)
            self.publisher_name.setText(saved or suggestion or '')
            self.publisher_name.setToolTip('Kaydedilmiş yayıncı' if saved else 'Öneri; kaydedilmeden derlemede kullanılmaz')
        except (PublisherError, OSError, ValueError):
            self.publisher_name.clear()

    def _save_publisher_profile(self):
        repo = self.source.text().strip()
        name = self.publisher_name.text().strip()
        try:
            from publisher_profiles import validate_publisher
            validate_publisher(name)
        except PublisherError as exc:
            QMessageBox.warning(self, 'Yayıncı adı', str(exc))
            return
        if QMessageBox.question(self, 'Yayıncı profili onayı',
                f'Depo: {repo}\nWindows yayıncısı: {name}\nBu yayıncı sonraki derlemelerde de kullanılsın mı?',
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No) != QMessageBox.StandardButton.Yes:
            return
        try:
            save_publisher(repo, name)
        except (PublisherError, OSError, ValueError) as exc:
            QMessageBox.warning(self, 'Yayıncı kaydedilemedi', str(exc))
            return
        self.publisher_name.setToolTip('Depo için onaylandı ve kaydedildi')
        QMessageBox.information(self, 'Yayıncı kaydedildi', f'{repo} için yayıncı: {name}')

    def _save_owner_publisher_profile(self):
        repo = self.source.text().strip()
        name = self.publisher_name.text().strip()
        try:
            from publisher_profiles import validate_publisher, validate_repo
            owner = validate_repo(repo).split('/')[0]
            validate_publisher(name)
            status = _main_mod().connection_status()
            account = str(status.get('account') or '').strip()
            if not status.get('connected') or account.lower() != owner:
                QMessageBox.warning(self, 'Geliştirici profili',
                    'Tüm depolar için profil kaydetmek üzere depo sahibi GitHub hesabıyla bağlanmalısınız.')
                return
        except (PublisherError, OSError, ValueError) as exc:
            QMessageBox.warning(self, 'Geliştirici profili', str(exc))
            return
        if QMessageBox.question(self, 'Geliştirici profili onayı',
                f'GitHub hesabı: {account}\nVarsayılan Windows yayıncısı: {name}\n'
                'Yalnızca bu hesaba ait depolarda kullanılacak. Depo bazlı istisnalar korunacak. Devam edilsin mi?',
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No) != QMessageBox.StandardButton.Yes:
            return
        try:
            save_owner_publisher(owner, name)
        except (PublisherError, OSError, ValueError) as exc:
            QMessageBox.warning(self, 'Geliştirici profili kaydedilemedi', str(exc))
            return
        self._refresh_publisher_profile()
        QMessageBox.information(self, 'Geliştirici profili kaydedildi',
            f'{account} hesabına ait depolar için varsayılan yayıncı: {name}')

    def _local_to_github_pr(self, upload=False, *, source=None, source_mode='folder', sync=False):
        """Never mutate the original local folder or push directly to main."""
        if self.source_mode != 'computer' and source is None:
            QMessageBox.information(self, 'Yerel kaynak', 'Önce sol menüden Yerel kaynak seçeneğini kullanın.')
            return
        app = APPLICATIONS[self.app_choice.currentText()]
        source = source or self._local_source_folders.get(app, '')
        valid_source = Path(source).is_dir() if source_mode == 'folder' else Path(source).is_file()
        if not source or not valid_source:
            QMessageBox.warning(self, 'Yerel kaynak gerekli', 'Önce kaynak klasörünü veya ZIP dosyasını seçin.')
            return
        from github_sync import repositories
        repo = repositories().get(app)
        if not repo:
            QMessageBox.warning(self, 'Özel depo gerekli', 'Uygulamanın kayıtlı kaynak deposu bulunamadı.')
            return
        if sync and source_mode == 'zip-archive':
            QMessageBox.warning(self, 'Eşitleme biçimi',
                'Depoyu eşitlemek için ZIP içeriğini açarak gönderme biçimini seçin.')
            return
        preview_key = (app, source, source_mode, repo, bool(sync))
        previous = getattr(self, '_source_pr_preview', None)
        if upload:
            if not previous or previous[0] != preview_key:
                QMessageBox.warning(self, 'Ön inceleme gerekli',
                                    'Önce seçilen kaynağın ve gönderim biçiminin değişikliklerini inceleyin.')
                return
            comparison = getattr(self, '_source_pr_plan', None)
            if sync and (not comparison or comparison[0] != preview_key):
                QMessageBox.warning(self, 'Eşitleme önizlemesi',
                    'Silme listesini gösteren güncel önizleme gerekli.')
                return
            plan = comparison[1] if sync else {}
            removed = plan.get('deleted', [])
            workflow_changes = plan.get('workflow_changes', [])
            if sync and (not isinstance(removed, list) or not isinstance(workflow_changes, list)):
                QMessageBox.warning(self, 'Eşitleme', 'Silme listesi doğrulanamadı.')
                return
            mode_label = {'folder': 'Kaynak dosyaları', 'zip-files': 'ZIP açılarak kaynak dosyaları',
                          'zip-archive': 'archives klasöründe tek ZIP dosyası'}[source_mode]
            if sync:
                delete_preview = '\n'.join('  • ' + name for name in removed[:35])
                if len(removed) > 35:
                    delete_preview += f'\n  ... ve {len(removed) - 35} dosya daha (tam liste işlem günlüğünde).'
                question = (f'Kaynak: {source}\nHedef: {repo}\nGönderim: Depoyu eşitle\n\n'
                    f'Eklenecek: {len(plan.get("added", []))} · Değişecek: {len(plan.get("modified", []))}'
                    f' · Silinecek: {len(removed)} · Korunacak: {len(plan.get("protected", []))}\n\n'
                    f'Silinecek dosyalar:\n{delete_preview or "(Silinecek dosya yok)"}\n\n'
                    'Silme değişiklikleri yalnızca taslak PR dalına uygulanır. '
                    'main dalı otomatik değiştirilmez. Bu dosya listesini onaylıyor musun?')
            else:
                question = (f'Kaynak: {source}\nHedef: {repo}\nGönderim: {mode_label}\n\n'
                    'Yalnızca yeni/değişen ve güvenlik filtresinden geçen kaynaklar '
                    'GitHub üzerinde yeni bir inceleme dalına YÜKLENECEK ve taslak PR açılacak. '
                    'main dalı, kurulu program ve mevcut dosyalar değiştirilmeyecek. Devam edilsin mi?')
            question += ('\n\nTest Merkezi sonucu bu gönderimde doğrulanmadı. '
                         'Kaynak güvenliği ve depo denetimleri ayrıca uygulanacak; '
                         'nihai yayın testleri bu işlemle atlanmayacak.')
            if sync and workflow_changes:
                listed = '\n'.join('  • ' + name for name in workflow_changes[:35])
                if len(workflow_changes) > 35:
                    listed += f'\n  ... ve {len(workflow_changes) - 35} dosya daha.'
                workflow_question = (
                    f'GitHub Actions iş akışları da değişecek ({len(workflow_changes)} dosya):\n'
                    f'{listed}\n\n'
                    'Bu dosyalar CI işlerini, izinlerini ve çalışma komutlarını değiştirebilir. '
                    'İş akışı YAML dosyalarını inceleyip taslak PR dalında güncellenmesini ayrıca onaylıyor musun? '
                    'Hayır dersen kaynak gönderimi duracak.')
                workflow_answer = QMessageBox.question(
                    self, 'GitHub Actions dosyaları için ayrı onay', workflow_question,
                    QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                    QMessageBox.StandardButton.No)
                if workflow_answer != QMessageBox.StandardButton.Yes:
                    return
            answer = QMessageBox.question(self, 'GitHub taslak PR onayı', question,
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No)
            if answer != QMessageBox.StandardButton.Yes:
                return
        command = [sys.executable, str(ROOT / 'src' / 'github' / 'local_github_pr.py'), '--app', app, '--source', source,
                   '--require-private', '--source-mode', source_mode, '--expected-repository', repo]
        if sync:
            command.extend(['--sync', '--allow-workflows'])
        if upload:
            command.append('--upload')
            command.extend(['--expected-preview', previous[1]])
            if sync:
                command.extend(['--expected-deletions', str(len(removed)),
                                '--expected-workflow-changes', str(len(workflow_changes))])
        else:
            self._source_pr_preview = None
            self._source_pr_plan = None
            self._source_pr_preview_request = preview_key
        # A draft creation revalidates the previously approved snapshot for
        # security, but the live journal must focus on NEW draft operations.
        # The four internal rechecks share one visible preflight stage; they
        # never inherit the completed preview's four-row timeline.
        stages = (['Ön inceleme kanıtlarını yeniden doğrula',
                   'İzole PR dalını hazırla ve değişiklikleri gönder',
                   'Taslak PR bağlantısını doğrula'] if upload else
                  ['Hedef depoyu doğrula', 'Güvenli kaynak kopyasını hazırla',
                   'GitHub kaynağını karşılaştır', 'Dosya değişikliklerini doğrula'])
        self._launch(command, 'Yerel kaynak → GitHub taslak PR' if upload else 'Yerel kaynak GitHub fark ön incelemesi',
                     workflow_stages=stages)

    def _selected_github_project(self):
        app = self.selected_application_id()
        if app not in REPOSITORIES:
            QMessageBox.warning(self, 'GitHub kaynağı gerekli', 'GitHub deposu olan bir uygulama seçin.')
            return None
        return app

    def _review_github_pr(self):
        """Check CI and draft/mergeability before any future publishing action."""
        app = self._selected_github_project()
        if not app:
            return
        default_pr = recent_pr(app, REPOSITORIES[app]) or 1
        number, accepted = QInputDialog.getInt(
            self, 'GitHub PR kontrolü',
            'İncelenecek PR numarası (yalnızca okuma, birleştirme yapılmaz):',
            default_pr, 1, 999999)
        if not accepted:
            return
        self._launch([sys.executable, str(ROOT / 'src' / 'github' / 'github_pr_gate.py'),
                      '--app', app, '--pr', str(number)], 'GitHub PR ve CI ön kontrolü',
                     workflow_stages=['GitHub PR kaydını oku', 'Değişen dosyaları ve CI sonucunu göster'])

    def _merge_github_pr(self):
        """Only merge explicitly approved, fresh, CI-green non-draft PRs."""
        from github_pr_gate import read_pr
        app = self._selected_github_project()
        if not app:
            return
        default_pr = recent_pr(app, REPOSITORIES[app]) or 1
        number, accepted = QInputDialog.getInt(self, 'PR birleştirme ön kontrolü',
            'İncelenecek PR numarası:', default_pr, 1, 999999)
        if not accepted:
            return
        try:
            repo, pr, ready, reasons = read_pr(app, number)
        except (ValueError, RuntimeError, OSError, subprocess.TimeoutExpired, json.JSONDecodeError) as exc:
            QMessageBox.warning(self, 'PR kontrol edilemedi', str(exc))
            return
        if not ready or pr.get('baseRefName') != 'main':
            blockers = reasons + (['Hedef dal main değil'] if pr.get('baseRefName') != 'main' else [])
            QMessageBox.warning(self, 'Birleştirme engellendi', '\n'.join(blockers))
            return
        sha = pr.get('headRefOid') or ''
        if QMessageBox.warning(self, 'GitHub PR birleştirme onayı',
                f'Depo: {repo}\nPR #{number}: {pr.get("title", "")}\n'
                f'Commit: {sha}\n\nBu işlem PR değişikliklerini main dalına BİRLEŞTİRİR. '
                'Yayın başlatmaz. Onaylıyor musun?',
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No) != QMessageBox.StandardButton.Yes:
            return
        self._launch([sys.executable, str(ROOT / 'src' / 'github' / 'github_pr_merge.py'),
                      '--app', app, '--pr', str(number), '--expected-sha', sha, '--expected-repo', repo],
                     'Onaylı GitHub PR birleştirme',
                     workflow_stages=['PR ve depoyu doğrula', 'Commit ve güvenlik koşullarını denetle',
                                      'Onaylanan işlemi GitHub’a gönder', 'GitHub sonucunu işle'])

    def _check_tools(self):
        if self.thread is not None:
            self._open_required_tools_settings()
            return
        self._launch([sys.executable, str(ROOT / 'src' / 'packaging' / 'tool_check.py')],
                     'Gerekli araçların kontrolü',
                     workflow_stages=['Sistemdeki derleme ve paketleme araçlarını denetle'])

    def _install_tool(self):
        tool = self.install_choice.currentData()
        status = check_tools()
        if status[tool]['installed']:
            QMessageBox.information(self, 'Araç zaten mevcut',
                f"{status[tool]['name']} zaten bulunuyor. Kurulum yapılmadı.")
            return
        try:
            command = install_command(tool)
        except (RuntimeError, ValueError) as exc:
            QMessageBox.warning(self, 'Kurulum kullanılamıyor', str(exc))
            return
        label, package_id = PACKAGES[tool]
        answer = QMessageBox.question(self, 'Araç kurulum onayı',
            f'{label} bilgisayarınıza winget ile kurulacak.\n'
            f'Onaylı paket: {package_id}\n\n'
            'Bu işlem internet erişimi ve gerekirse Windows yönetici onayı '
            'isteyebilir. GitHub Actions veya yayın başlatılmaz.\n\nKurulsun mu?',
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No)
        if answer != QMessageBox.StandardButton.Yes:
            return
        self._launch([sys.executable, str(ROOT / 'src' / 'packaging' / 'tool_install.py'),
                      '--tool', tool, '--approved'], f'Kullanıcı onaylı araç kurulumu: {label}',
                     workflow_stages=[f'{label} aracını kur ve doğrula'])

    def _set_github_connection_ui(self, status, *, checked=True):
        """Synchronize header, source page and preparation card from one snapshot."""
        connected = bool(status.get('connected'))
        account = str(status.get('account') or 'GitHub')
        self._last_github_connection = dict(status) if checked else None
        if checked and connected:
            self.github_status.setText(f'Bağlı ({account})')
            self.github_login_button.setText(f'Bağlı: {account}')
            self.github_login_button.setToolTip(f'GitHub hesabı doğrulandı: {account}')
            self.github_login_button.setEnabled(False)
            self.github_check_button.setText('Yenile')
        elif checked:
            self.github_status.setText('Bağlı değil')
            self.github_login_button.setText('GitHub’a bağlan')
            self.github_login_button.setToolTip('GitHub hesabına bağlan')
            self.github_login_button.setEnabled(True)
            self.github_check_button.setText('Bağlantıyı kontrol et')
        else:
            self.github_status.setText('Kontrol edilmedi')
            self.github_login_button.setText('GitHub’a bağlan')
            self.github_login_button.setToolTip('GitHub hesabına bağlan')
            self.github_login_button.setEnabled(True)
            self.github_check_button.setText('Bağlantıyı kontrol et')
        self.github_status_button.setText('Yenile')
        self.github_status_button.setToolTip('GitHub bağlantısını ve Ana Sayfa bilgilerini yenile')
        self._refresh_prechecks()

    @Slot(str, str)
    def _github_code_ready(self, code, url):
        QApplication.clipboard().setText(code)
        webbrowser.open(url)
        self.github_status.setText('Onay bekleniyor')
        QMessageBox.information(self, 'GitHub’a bağlan',
            'Tarayıcıda GitHub doğrulama sayfası açıldı.\n\n'
            'Doğrulama kodu: ' + code + '\n\n'
            'Kod panoya kopyalandı. Tarayıcıda yapıştırıp erişimi onaylayın.\n'
            'Bu pencereyi kapatmak oturum isteğini iptal etmez.')

    def _github_check(self):
        """Check GitHub asynchronously, without transient Windows consoles."""
        if getattr(self, 'github_check_thread', None) is not None:
            return  # A single in-flight request; no competing CLI processes.
        self.github_status.setText('Kontrol ediliyor…')
        self.github_status_button.setEnabled(False)
        self.github_check_button.setEnabled(False)
        self.github_check_thread = QThread(self)
        self.github_check_worker = GitHubCheckWorker()
        self.github_check_worker.moveToThread(self.github_check_thread)
        self.github_check_thread.started.connect(self.github_check_worker.run)
        self.github_check_worker.finished.connect(self._github_check_finished)
        self.github_check_worker.finished.connect(self.github_check_thread.quit)
        self.github_check_thread.finished.connect(self.github_check_worker.deleteLater)
        self.github_check_thread.finished.connect(self.github_check_thread.deleteLater)
        self.github_check_thread.finished.connect(self._github_check_cleanup)
        self.github_check_thread.start()

    @Slot(dict)
    def _github_check_finished(self, status):
        self._set_github_connection_ui(status)
        if hasattr(self, 'system_status_github_action'):
            account = status.get('account') or ''
            self.system_status_github_action.setText(
                'GitHub: Bağlı' + (f' ({account})' if account else '')
                if status.get('connected') else 'GitHub: Bağlı değil')
        if status.get('connected') and hasattr(self, 'release_center_panel'):
            account = status.get('account')
            if getattr(self, '_repository_catalog_account', None) != account:
                self._repository_catalog_account = account
                self.release_center_panel._refresh_github_repositories(after_login=True)
        else:
            self._repository_catalog_account = None
        message = str(status.get('message') or 'GitHub bağlantısı kontrol edilemedi.')
        account = str(status.get('account') or '')
        self.log.appendPlainText(message +
                                 ((' Kullanıcı: ' + account) if status.get('connected') and account else ''))

    @Slot()
    def _github_check_cleanup(self):
        self.github_check_thread = None
        self.github_check_worker = None
        self.github_status_button.setEnabled(True)
        self.github_check_button.setEnabled(True)

    def _toggle_theme(self):
        """Switch appearance without changing the saved default preference."""
        self.theme.setCurrentIndex(1 - self.theme.currentIndex())

    def _apply_theme(self):
        dark = self.theme.currentIndex() == 0
        self.theme_toggle.setText('')
        from visual_identity import icon as identity_icon
        self.theme_toggle.setIcon(identity_icon('sun', '#FBBF24' if dark else '#2563EB'))
        self.theme_toggle.setToolTip('Açık temaya geç' if dark else 'Koyu temaya geç')
        github_mark = ROOT / 'assets' / ('github-light.png' if dark else 'github-dark.png')
        self.github_login_button.setIcon(QIcon(str(github_mark)))
        self.github_source_button.setIcon(QIcon(str(github_mark)))
        if hasattr(self, 'automatic_github_source_button'):
            self.automatic_github_source_button.setIcon(QIcon(str(github_mark)))
        self.github_logo.setPixmap(QIcon(str(github_mark)).pixmap(19, 19))
        # Pure presentation values live outside the Qt window; widget updates
        # and the existing QSS rules deliberately remain in MainWindow.
        from theme_tokens import colors_for_theme
        bg, surface, foreground, muted, accent, border, sidebar, hover, button_hover, button_press = colors_for_theme(dark)
        check_icon = (ROOT / 'assets' / 'checkbox_checked.png').as_posix()
        combo_arrow = (ROOT / 'assets' / ('combo-chevron-dark.png' if dark else 'combo-chevron-light.png')).as_posix()
        self.setStyleSheet(build_main_stylesheet(dark=dark, bg=bg, surface=surface,
            foreground=foreground, muted=muted, accent=accent, border=border,
            sidebar=sidebar, hover=hover, button_hover=button_hover,
            button_press=button_press, check_icon=check_icon, combo_arrow=combo_arrow))
        for row in getattr(self, 'journal_stage_rows', ()):
            row.setProperty('journalLightTheme', not dark)
            row.update()
        from expert_chooser_card import ExpertStageMark
        for mark in self.findChildren(ExpertStageMark):
            mark.set_theme(dark)
        self._refresh_button_presentation()
        from navigation_icons import navigation_icon
        from PySide6.QtCore import QSize
        if hasattr(self, 'dashboard_page'):
            self.dashboard_page.refresh_navigation_icons(dark)
        self.github_status_button.setIcon(navigation_icon('refresh', dark=dark))
        self.github_status_button.setIconSize(QSize(17, 17))
        self.system_status_button.setIcon(navigation_icon('activity', dark=dark))
        self.system_status_button.setIconSize(QSize(18, 18))
        if self.sidebar_update_button.property('updateState') not in ('current', 'available'):
            self.sidebar_update_button.setIcon(navigation_icon('refresh', dark=dark))
        self.sidebar_update_button.setIconSize(QSize(17, 17))

        for tabs in self.findChildren(QTabWidget):
            tabs.tabBar().setDrawBase(False)
        for combo in self.findChildren(QComboBox):
            view = combo.view()
            palette = view.palette()
            palette.setColor(QPalette.Window, QColor(surface))
            palette.setColor(QPalette.Base, QColor(surface))
            palette.setColor(QPalette.Text, QColor(foreground))
            for widget in (view, view.viewport(), view.parentWidget()):
                if widget is not None and widget is not self:
                    widget.setPalette(palette)
                    widget.setAutoFillBackground(True)
