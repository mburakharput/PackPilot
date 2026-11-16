"""Release Center first milestone: navigation and safe configuration UI.

This page cannot silently publish. Existing signed/verified release job handlers
provide the only draft/publish pathways.
"""
from action_layout import ActionGridLayout
from editor_form_standard import normalize_editor_form
from release_navigation_card import ReleaseNavigationCard
from expert_chooser_card import ExpertStageMark
from adaptive_content import scrollable_content
from pathlib import Path
from hashlib import sha256
import subprocess
from PySide6.QtCore import QThread, Signal, Qt, QTimer, QEvent
from PySide6.QtWidgets import (QWidget, QVBoxLayout, QHBoxLayout, QLabel,
    QPushButton, QComboBox, QLineEdit, QTabWidget, QFormLayout,
    QFrame, QMessageBox, QFileDialog, QPlainTextEdit, QTableWidget, QTableWidgetItem,
    QSizePolicy, QGridLayout, QListView, QLayout,
    QAbstractItemView, QHeaderView)
from github_sync import repositories
from release_center_profiles import (configured_mapping, save_mapping,
                                     target_for, validate_repository)


class RepositoryListWorker(QThread):
    completed = Signal(object, str)

    def run(self):
        from github_project_catalog import available_repositories
        try:
            self.completed.emit(available_repositories(), '')
        except (ValueError, OSError) as exc:
            self.completed.emit([], str(exc))


class RepositoryPreviewWorker(QThread):
    completed = Signal(object, str)

    def __init__(self, repository, parent=None):
        super().__init__(parent)
        self.repository = repository

    def run(self):
        from github_repository_preview import preview_repository
        try:
            self.completed.emit(preview_repository(self.repository), '')
        except (ValueError, OSError) as exc:
            self.completed.emit({}, str(exc))


class VersionListWorker(QThread):
    completed = Signal(str, object, str)

    def __init__(self, app, parent=None):
        super().__init__(parent)
        self.app = app

    def run(self):
        from release_center_versions import list_versions
        try:
            self.completed.emit(self.app, list_versions(self.app), '')
        except (ValueError, OSError, subprocess.SubprocessError) as exc:
            self.completed.emit(self.app, [], str(exc))


class PrivateRepositoryVerificationWorker(QThread):
    """Read-only authentication and private-repository check off the GUI thread."""
    completed = Signal(str, str, object, str)

    def __init__(self, app, repository, parent=None):
        super().__init__(parent)
        self.app = app
        self.repository = repository

    def run(self):
        from local_github_pr import verify_private_source_repository
        try:
            result = verify_private_source_repository(
                self.app, expected_repository=self.repository)
            self.completed.emit(self.app, self.repository, result, '')
        except (ValueError, OSError, RuntimeError, subprocess.SubprocessError) as exc:
            # Do not print CLI exception output, which can include private URLs.
            self.completed.emit(self.app, self.repository, {},
                                'GitHub bağlantısı veya özel depo doğrulanamadı. '
                                'GitHub oturumunu, depo erişimini ve gizlilik durumunu kontrol edin.')


class ArtifactInspectionWorker(QThread):
    """Read-only large-file hashing, never block Qt's UI thread."""
    completed = Signal(str, object, str)
    progress = Signal(str, int)

    def __init__(self, filename, parent=None):
        super().__init__(parent)
        self.filename = str(filename)

    def run(self):
        path = Path(self.filename)
        try:
            if path.suffix.lower() not in ('.exe', '.msi') or not path.is_file() or path.is_symlink():
                raise ValueError('Var olan, normal bir EXE veya MSI dosyası seçin.')
            before = path.stat()
            digest = sha256()
            count = 0
            with path.open('rb') as stream:
                for chunk in iter(lambda: stream.read(4 * 1024 * 1024), b''):
                    if self.isInterruptionRequested():
                        return
                    digest.update(chunk)
                    count += len(chunk)
                    self.progress.emit(self.filename, min(100, int(count * 100 / max(before.st_size, 1))))
            after = path.stat()
            if (before.st_size, before.st_mtime_ns, before.st_ino) != (after.st_size, after.st_mtime_ns, after.st_ino):
                raise ValueError('Dosya inceleme sırasında değişti. Yeniden inceleyin.')
            self.completed.emit(self.filename, {'name': path.name, 'size': before.st_size,
                                                'sha256': digest.hexdigest()}, '')
        except (OSError, ValueError) as exc:
            self.completed.emit(self.filename, {}, str(exc))


class SourceProfileWorker(QThread):
    """Inspect an untrusted local ZIP/folder without blocking the interface."""
    completed = Signal(str, object, str)

    def __init__(self, source, parent=None):
        super().__init__(parent)
        self.source = str(source)

    def run(self):
        from expert_project_profile import inspect_profile
        try:
            self.completed.emit(self.source, inspect_profile(self.source, mode='computer'), '')
        except (OSError, ValueError, RuntimeError, TypeError) as exc:
            self.completed.emit(self.source, {}, str(exc)[:300])


class ReleaseCenterPanel(QWidget):
    def __init__(self, host, config_path):
        super().__init__(host)
        self.host = host
        self.config_path = Path(config_path)
        self._repository_worker = None
        self._available_repositories = []
        self._preview_worker = None
        self._preview_pending = None
        self._preview_repository = ''
        self._confirmed_preview = None
        self._selected_context = object()
        self._artifact_worker = None
        self._artifact_active_path = None
        self._artifact_result = None
        self._source_profile_worker = None
        self._source_profile_pending = None
        self._source_profile_result = {}
        self._private_repo_check_worker = None
        self._private_repo_check_result = None
        self._hub_card_grids = []
        self._release_return_stack = []
        main = QVBoxLayout(self)
        main.setContentsMargins(8, 8, 8, 8)
        title = QLabel('Yayın Merkezi')
        title.setObjectName('pageTitle')
        main.addWidget(title)
        title.hide()  # The host's shared page header provides the title.
        hint = QLabel('İmzalı paketlerden GitHub taslağına; herkese açık yayın yalnızca açık onayla.')
        self.release_hint = hint
        hint.setObjectName('subtitle')
        hint.setWordWrap(True)
        main.addWidget(hint)
        hint.hide()  # The task cards already communicate the available actions.
        self.application_context = QLabel('Önce Yayın Merkezi başlangıç ekranından uygulama seçin.')
        self.application_context.setWordWrap(True)
        main.addWidget(self.application_context)
        self.application_context.hide()
        self.tabs = QTabWidget()
        main.addWidget(self.tabs, 1)
        self.tabs.addTab(scrollable_content(self._make_new_tab()), 'Yeni Yayın')
        self.tabs.addTab(scrollable_content(self._make_jobs_tab()), 'Doğrulanmış İşler')
        self.tabs.addTab(scrollable_content(self._make_mapping_tab()), 'Depo Bağlantıları')
        self._version_worker = None
        self._version_records = []
        self._version_app = None
        self.tabs.addTab(scrollable_content(self._make_versions_tab()), 'Sürümler')
        self.tabs.addTab(scrollable_content(self._make_filtered_versions_tab(1)), 'Taslaklar')
        self.tabs.addTab(scrollable_content(self._make_filtered_versions_tab(2)), 'Yayımlanmış')
        self.tabs.addTab(scrollable_content(self._make_source_tab()), 'Kaynak Gönderimi')
        self.source_publish_index = self.tabs.addTab(scrollable_content(self._make_source_publish_tab()), 'Kaynaktan Yayımla')
        self.home_tab_index = self.tabs.addTab(scrollable_content(self._make_home_tab()), 'Başlangıç')
        self.repository_import_index = self.tabs.addTab(scrollable_content(self._make_repository_import_tab()), 'GitHub Proje Tanıtımı')
        self.publications_index = self.tabs.addTab(scrollable_content(self._make_publications_hub()), 'Yayınlar ve Taslaklar')
        self.management_index = self.tabs.addTab(scrollable_content(self._make_management_hub()), 'Uygulama ve Depo Yönetimi')
        self.tabs.currentChanged.connect(self._release_page_changed)
        self._install_return_navigation()
        self._install_release_responsive_viewports()
        self._normalize_release_forms()
        self._reflow_artifact_actions()
        self._reflow_source_actions()
        self.tabs.setCurrentIndex(self.home_tab_index)
        self.refresh()
        self._refresh_github_repositories()

    def _release_section(self, title, description=''):
        """Shared compact heading for Release Center's functional subpages."""
        wrapper = QFrame(self)
        wrapper.setObjectName('releaseSectionPanel')
        body = QVBoxLayout(wrapper)
        body.setContentsMargins(14, 12, 14, 12)
        body.setSpacing(5)
        heading = QLabel(title)
        heading.setObjectName('releaseArtifactSectionHeading')
        body.addWidget(heading)
        if description:
            hint = QLabel(description)
            hint.setObjectName('releaseChooserSubtitle')
            hint.setWordWrap(True)
            body.addWidget(hint)
        return wrapper

    def _source_instruction(self, title, description=''):
        """Non-interactive source-step caption, not a fake clickable card."""
        wrapper = QWidget(self)
        wrapper.setObjectName('releaseSourceInstruction')
        body = QVBoxLayout(wrapper)
        body.setContentsMargins(2, 5, 2, 3)
        body.setSpacing(3)
        heading = QLabel(title)
        heading.setObjectName('releaseArtifactSectionHeading')
        body.addWidget(heading)
        if description:
            hint = QLabel(description)
            hint.setWordWrap(True)
            hint.setObjectName('releaseChooserSubtitle')
            body.addWidget(hint)
        return wrapper

    def _style_release_versions_table(self, table):
        """Consistent accessible list behavior, never editable in the UI."""
        table.setObjectName('releaseVersionsTable')
        table.setAlternatingRowColors(True)
        table.setSelectionBehavior(QAbstractItemView.SelectRows)
        table.setSelectionMode(QAbstractItemView.SingleSelection)
        table.setWordWrap(False)
        table.verticalHeader().hide()
        table.verticalHeader().setDefaultSectionSize(38)
        table.setMinimumHeight(190)
        table.setMinimumWidth(0)
        table.horizontalHeader().setMinimumSectionSize(75)
        table.horizontalHeader().setSectionResizeMode(QHeaderView.Interactive)
        table.horizontalHeader().setStretchLastSection(True)
        table.setHorizontalScrollMode(QAbstractItemView.ScrollPerPixel)

    def _install_release_responsive_viewports(self):
        """Release pages scroll vertically, not sideways across the entire page."""
        for index in range(self.tabs.count()):
            scroll = self.tabs.widget(index)
            if not hasattr(scroll, 'setHorizontalScrollBarPolicy'):
                continue
            scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
            scroll.setWidgetResizable(True)
            content = scroll.widget()
            if content is not None:
                content.setMinimumWidth(0)
                content.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
                if content.layout() is not None:
                    content.layout().setSizeConstraint(QLayout.SetDefaultConstraint)
            scroll.viewport().installEventFilter(self)
        QTimer.singleShot(0, self._reflow_release_subpages)

    def eventFilter(self, watched, event):
        if hasattr(self, 'tabs') and event.type() in (QEvent.Resize, QEvent.Show):
            for index in range(self.tabs.count()):
                scroll = self.tabs.widget(index)
                if hasattr(scroll, 'viewport') and watched is scroll.viewport():
                    QTimer.singleShot(0, self._reflow_release_subpages)
                    break
        return super().eventFilter(watched, event)

    def _reflow_release_subpages(self):
        if not hasattr(self, 'tabs'):
            return
        scroll = self.tabs.currentWidget()
        if not hasattr(scroll, 'viewport'):
            return
        width = scroll.viewport().width()
        self._reflow_artifact_actions()
        if hasattr(self, 'verified_job_lookup_grid'):
            columns = 2 if width >= 620 else 1
            if getattr(self, '_verified_job_lookup_columns', None) != columns:
                self._verified_job_lookup_columns = columns
                grid = self.verified_job_lookup_grid
                for button in self.verified_job_lookup_buttons:
                    grid.removeWidget(button)
                for index, button in enumerate(self.verified_job_lookup_buttons):
                    grid.addWidget(button, index // columns, index % columns)
                for column in range(2):
                    grid.setColumnStretch(column, int(column < columns))
        if hasattr(self, 'verified_job_action_grid'):
            columns = 2 if width >= 620 else 1
            if getattr(self, '_verified_job_columns', None) != columns:
                self._verified_job_columns = columns
                grid = self.verified_job_action_grid
                for button in self.verified_job_action_buttons:
                    grid.removeWidget(button)
                for index, button in enumerate(self.verified_job_action_buttons):
                    grid.addWidget(button, index // columns, index % columns)
                for column in range(2):
                    grid.setColumnStretch(column, int(column < columns))

    def _normalize_release_forms(self):
        """All nested release subpages share one form rhythm, not custom per-tab heights."""
        for form in self.findChildren(QFormLayout):
            normalize_editor_form(form)

    def _make_source_publish_tab(self):
        """Release-specific source preparation, without entering Automatic Mode."""
        panel = QWidget()
        layout = QVBoxLayout(panel)
        layout.setContentsMargins(16, 14, 16, 16)
        layout.setSpacing(12)
        layout.addWidget(self._release_section(
            'Kaynak ve paket hazırlığı',
            'Yerel klasör/ZIP veya GitHub deposu seçin. Önce kaynak doğrulanır; yayın için ayrıca onay gerekir.'))
        form = QFormLayout()
        form.setLabelAlignment(Qt.AlignLeft | Qt.AlignVCenter)
        form.setHorizontalSpacing(12)
        form.setVerticalSpacing(12)
        form.setFieldGrowthPolicy(QFormLayout.AllNonFixedFieldsGrow)
        form.setRowWrapPolicy(QFormLayout.WrapLongRows)
        self.source_release_app = QLabel('Uygulama seçin')
        self.source_release_app.setObjectName('releaseSourceApplication')
        form.addRow('Uygulama', self.source_release_app)
        # Source-first: registration is not required to browse or inspect a ZIP/folder.
        self.source_release_app.hide()
        form.labelForField(self.source_release_app).hide()
        self.source_release_version = QLineEdit()
        self.source_release_version.setMaximumWidth(520)
        self.source_release_version.setFixedHeight(44)
        self.source_release_version.setPlaceholderText('Örn. 1.0.18')
        self.source_release_version.setToolTip('Yalnız bu yayın hazırlığı için ortak sürüm alanına aktarılır.')
        form.addRow('Yeni sürüm', self.source_release_version)
        self.source_release_version.hide()  # Revealed after source inspection, not before.
        self.source_release_version_label = form.labelForField(self.source_release_version)
        self.source_release_version_label.hide()
        source_choice = QHBoxLayout()
        self.source_release_github = QPushButton('GitHub')
        self.source_release_local = QPushButton('Klasör / ZIP')
        source_choice.setSpacing(10)
        for button in (self.source_release_github, self.source_release_local):
            button.setObjectName('workflowModeButton')
            button.setCheckable(True)
            button.setMinimumWidth(0)
            button.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
            button.setFixedHeight(44)
            source_choice.addWidget(button, 1)
        self.source_release_github.clicked.connect(lambda: self._set_source_publish_mode('github'))
        self.source_release_local.clicked.connect(lambda: self._set_source_publish_mode('computer'))
        form.addRow('Kaynak türü', source_choice)
        path_row = QHBoxLayout()
        self.source_release_path = QLineEdit()
        self.source_release_path.setReadOnly(True)
        self.source_release_path.setFixedHeight(44)
        self.source_release_path.setPlaceholderText('Klasör veya ZIP seçin — uygulama kaydı gerekmez')
        path_row.addWidget(self.source_release_path, 1)
        self.source_release_browse = QPushButton('Seç…')
        self.source_release_browse.setFixedHeight(44)
        self.source_release_browse.setMinimumWidth(104)
        self.source_release_browse.clicked.connect(self._choose_source_publish_path)
        path_row.addWidget(self.source_release_browse)
        form.addRow('Kaynak', path_row)
        layout.addLayout(form)
        layout.addWidget(self._release_section(
            'Kaynak ön kontrolü', 'Seçimin ardından algılanan uygulama, sürüm ve teknoloji burada gösterilir.'))
        self.source_release_detected = QLabel('')
        self.source_release_detected.setObjectName('releaseSourceDetected')
        self.source_release_detected.setWordWrap(True)
        self.source_release_detected.hide()  # No empty placeholder before source inspection.
        layout.addWidget(self.source_release_detected)
        self.source_release_status = QLabel('Kaynak seçin.')
        self.source_release_status.setObjectName('subtitle')
        self.source_release_status.setWordWrap(True)
        layout.addWidget(self.source_release_status)
        self.source_release_start = QPushButton('Kaynağı test et ve paketle')
        self.source_release_start.setObjectName('primaryButton')
        self.source_release_start.setMinimumHeight(44)
        self.source_release_start.setMinimumWidth(0)
        self.source_release_start.setMaximumWidth(520)
        self.source_release_start.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self.source_release_start.clicked.connect(self._start_source_publish)
        layout.addWidget(self.source_release_start)
        self.source_release_register = QPushButton('Kaynağı uygulama olarak kaydet')
        self.source_release_register.clicked.connect(self._register_local_release_source)
        self.source_release_register.setMinimumHeight(44)
        self.source_release_register.hide()
        layout.addWidget(self.source_release_register)
        warning = QLabel('ⓘ  Bu ekranda kaynak seçimi otomatik GitHub yayını oluşturmaz. Test, imza ve yayın kanıtları ayrı denetlenir.')
        warning.setObjectName('releaseChooserSubtitle')
        warning.setWordWrap(True)
        layout.addWidget(warning)
        layout.addStretch(1)
        return panel

    def _refresh_source_publish(self):
        app = self.host.selected_application_id()
        meta = getattr(self.host, 'project_meta', {}).get(app, {})
        self.source_release_app.setText(meta.get('name') or 'Yeni uygulama / kayıt henüz seçilmedi')
        if not self.source_release_version.text().strip():
            self.source_release_version.setText(self.host.version.text().strip())
        self._set_source_publish_mode(self.host.source_mode, update_host=False)

    def _set_source_publish_mode(self, mode, *, update_host=True):
        if update_host:
            self.host._set_source_mode(mode)
        self.source_release_github.setChecked(mode == 'github')
        self.source_release_local.setChecked(mode == 'computer')
        local = mode == 'computer'
        self.source_release_path.setVisible(local)
        self.source_release_browse.setVisible(local)
        app = self.host.selected_application_id()
        raw = (self.host._local_source_entries.get(app) or
               self.host._local_source_folders.get(app, ''))
        self.source_release_path.setText(str(raw or ''))
        self.source_release_version.setVisible(bool(raw) if local else bool(app))
        self.source_release_version_label.setVisible(self.source_release_version.isVisible())
        self.source_release_status.setText(
            ('Yerel kaynak seçildi.' if raw else 'Bir ZIP dosyası veya klasör seçin.') if local
            else ('Kayıtlı GitHub deposu kullanılacak.' if app else
                  'GitHub kaynağından yayın için bir uygulama kaydı seçin.'))
        if local and raw and (not self._source_profile_pending or self._source_profile_pending != str(raw)):
            self._inspect_local_release_source(str(raw))
        elif not local:
            self.source_release_detected.clear()
            self.source_release_detected.hide()
            self.source_release_register.hide()
        elif not raw:
            self.source_release_detected.clear()
            self.source_release_detected.hide()

    def _choose_source_publish_path(self):
        """Source browsing must work without a pre-registered application."""
        app = self.host.selected_application_id()
        self.host._choose_unified_local_source(independent=not bool(app))
        self._set_source_publish_mode(self.host.source_mode, update_host=False)

    def _inspect_local_release_source(self, source):
        if source == self._source_profile_pending:
            return
        self._source_profile_pending = source
        self._source_profile_result = {}
        self.source_release_register.hide()
        self.source_release_detected.setText('Proje bilgileri okunuyor…')
        self.source_release_detected.show()
        if self._source_profile_worker is not None:
            return  # Queued source gets inspected after the current worker exits.
        self._start_local_profile_worker()

    def _start_local_profile_worker(self):
        if not self._source_profile_pending or self._source_profile_worker is not None:
            return
        worker = SourceProfileWorker(self._source_profile_pending, self)
        self._source_profile_worker = worker
        worker.completed.connect(self._local_profile_completed)
        worker.finished.connect(self._local_profile_finished)
        worker.start()

    def _local_profile_completed(self, source, profile, error):
        if source != self._source_profile_pending:
            return
        if error:
            self.source_release_detected.setText('Kaynak bilgileri okunamadı: ' + error)
            return
        self._source_profile_result = dict(profile)
        self.source_release_register.setVisible(bool(profile.get('name') and profile.get('app_id')
                                                    and profile.get('technology') != 'Tarayıcı eklentisi'))
        name = profile.get('name') or 'Belirlenemedi'
        technology = profile.get('technology') or 'Belirlenemedi'
        version = profile.get('version') or 'Belirlenemedi'
        self.source_release_detected.setText(
            f'{name} · {version} · {technology}')
        self.source_release_version.setVisible(True)
        self.source_release_version_label.setVisible(True)
        if profile.get('version') and not self.source_release_version.text().strip():
            self.source_release_version.setText(profile['version'])

    def _local_profile_finished(self):
        finished = self._source_profile_worker
        self._source_profile_worker = None
        if finished is not None and finished.source != self._source_profile_pending:
            self._start_local_profile_worker()

    def _register_local_release_source(self):
        import hashlib
        from project_registry import load, save_project
        from local_source_prepare import _path_has_link_component
        from path_safety import resolve_existing

        source = self.source_release_path.text().strip()
        profile = self._source_profile_result
        if source != self._source_profile_pending or not profile.get('app_id') or not profile.get('name'):
            return
        if getattr(self.host, 'thread', None) is not None:
            return
        registry = Path(__file__).parent / 'local-state' / 'projects.json'
        try:
            path = resolve_existing(source)
            if _path_has_link_component(path):
                raise ValueError('Kaynak bağlantı içeriyor.')
            existing = load(registry)
            if any(p.get('app_id') == profile['app_id'] or p['repository'].casefold() == str(path).casefold()
                   for p in existing):
                raise ValueError('Bu uygulama kimliği veya kaynak zaten kayıtlı.')
            from generic_exe import repository
            from github_sync import repositories
            url = profile.get('url', '')
            if url.startswith('https://github.com/'):
                if repository(url).casefold() in {repo.casefold() for repo in repositories().values()}:
                    raise ValueError('Kaynak deposu mevcut bir uygulamaya ait. Yeni kayıt yerine o kaydı kullanın.')
            if QMessageBox.question(self, 'Uygulama kaydı',
                    f"{profile['name']}\nUygulama kimliği: {profile['app_id']}\n{path}\n\n"
                    'Bu yerel kaynak ayrı bir uygulama olarak kaydedilsin mi?',
                    QMessageBox.Yes | QMessageBox.No, QMessageBox.No) != QMessageBox.Yes:
                return
            slug = 'local-' + hashlib.sha256(profile['app_id'].encode()).hexdigest()[:16]
            save_project(registry, {'id': slug, 'name': profile['name'], 'source_type': 'local',
                                    'source_path': str(path), 'app_id': profile['app_id'],
                                    'kind': 'windows', 'enabled': True})
            self.host._load_project_choices()
            self.host._changed_category(self.host.category_choice.currentText())
            self.refresh()
            self.source_release_register.hide()
            self.source_release_status.setText('Uygulama kaydı oluşturuldu. İmza ve yayın güven profili ayrıca doğrulanır.')
        except (OSError, ValueError, KeyError) as exc:
            QMessageBox.warning(self, 'Uygulama kaydedilemedi', str(exc))

    def _start_source_publish(self):
        if getattr(self.host, 'thread', None) is not None:
            QMessageBox.warning(self, 'İşlem sürüyor', 'Önce mevcut işlemi tamamlayın.')
            return
        app = self.host.selected_application_id()
        if self.host.source_mode == 'computer':
            raw = (self.host._local_source_entries.get(app) or self.host._local_source_folders.get(app)
                   or self.source_release_path.text().strip())
            if not raw:
                QMessageBox.warning(self, 'Kaynak gerekli', 'Yerel ZIP veya klasör seçin.')
                return
        else:
            from github_sync import repositories
            raw = repositories().get(app)
            if not raw or Path(raw).is_absolute():
                QMessageBox.warning(self, 'GitHub kaynağı gerekli', 'Kaynak deposu kayıtlı uygulamayı seçin.')
                return
        if self.host.source_mode == 'computer' and not self.host._expert_profile_context()[2]:
            self.host._local_source_entries[app] = raw
        self.host._start_automatic_stages(release=True, target_version=self.source_release_version.text().strip(),
                                          setup=True)

    def _make_home_tab(self):
        """Compact, accessible task chooser sized for the actual workspace."""
        panel = QWidget()
        panel.setObjectName('releaseChooserBody')
        outer = QVBoxLayout(panel)
        outer.setContentsMargins(16, 12, 16, 12)
        outer.setSpacing(12)
        heading = QLabel('Yayın işlemini seçin')
        heading.setObjectName('releaseChooserHeading')
        outer.addWidget(heading)
        subtitle = QLabel('Önce uygulamayı seçin, ardından hazırlamak istediğiniz işlemi açın.')
        subtitle.setObjectName('releaseChooserSubtitle')
        subtitle.setWordWrap(True)
        outer.addWidget(subtitle)

        self.home_application = QComboBox(panel)
        self.home_application.setObjectName('releaseHomeApplication')
        self.home_application.setAccessibleName('Yayın için uygulama seçin')
        self.home_application.setFixedHeight(44)
        self.home_application.setMaximumWidth(520)
        self.home_application.setMinimumWidth(0)
        self.home_application.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self.home_application.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
        self.home_application.setMinimumContentsLength(22)
        self.home_application.setMaxVisibleItems(7)
        view = QListView(self.home_application)
        view.setUniformItemSizes(True)
        view.setTextElideMode(Qt.ElideRight)
        view.setMaximumHeight(7 * 38)
        self.home_application.setView(view)
        self.home_application.addItem('Uygulama seçin…', '')
        self.home_application.currentIndexChanged.connect(self._home_application_changed)
        # Match Automatic Mode: the same category and active application catalog.
        # A category here is a filter, not an additional persistent project list.
        selection = QGridLayout()
        selection.setHorizontalSpacing(12)
        selection.setVerticalSpacing(6)
        self.home_category_label = QLabel('Kategori')
        self.home_category_label.setObjectName('releaseFieldCaption')
        self.home_application_label = QLabel('Uygulama')
        self.home_application_label.setObjectName('releaseFieldCaption')
        self.home_category = QComboBox(panel)
        self.home_category.setObjectName('releaseHomeCategory')
        self.home_category.setFixedHeight(44)
        self.home_category.setMinimumWidth(0)
        self.home_category.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        for index in range(self.host.category_choice.count()):
            self.home_category.addItem(self.host.category_choice.itemText(index))
        self.home_category.currentIndexChanged.connect(self._home_category_changed)
        selection.addWidget(self.home_category_label, 0, 0)
        selection.addWidget(self.home_application_label, 0, 1)
        selection.addWidget(self.home_category, 1, 0)
        selection.addWidget(self.home_application, 1, 1)
        selection.setColumnStretch(0, 1)
        selection.setColumnStretch(1, 1)
        self.home_selection_grid = selection
        outer.addLayout(selection)
        # Follow category changes made from Expert or Automatic Mode as well.
        self.host.category_choice.currentIndexChanged.connect(self._sync_home_application)
        self.home_selection_summary = QLabel('Uygulama seçilmedi · İşlem türünü seçerek devam edebilirsiniz.')
        self.home_selection_summary.setObjectName('releaseSelectionSummary')
        self.home_selection_summary.setWordWrap(True)
        outer.addWidget(self.home_selection_summary)
        # Compact navigation is an additional view of the existing four routes;
        # legacy cards and their security-checked callbacks remain unchanged.
        self.release_quick_navigation = QGridLayout()
        self._quick_tab_grid = self.release_quick_navigation
        self.release_quick_navigation.setHorizontalSpacing(6)
        self.release_quick_navigation.setVerticalSpacing(6)
        self.release_quick_buttons = []
        quick_tabs = (
            ('Paket Yayını', 0), ('Kaynak Gönderimi', 7),
            ('Sürümler / Taslaklar', 10), ('Uygulamalarım', 11),
        )
        for label, destination in quick_tabs:
            button = QPushButton(label)
            button.setObjectName('releaseQuickTab')
            button.setAccessibleName('Yayın Merkezi: ' + label)
            button.setMinimumHeight(44)
            button.setMinimumWidth(0)
            button.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
            button.clicked.connect(lambda checked=False, target=destination: self._open_release_task(target))
            self.release_quick_navigation.addWidget(button, 0, len(self.release_quick_buttons))
            self.release_quick_buttons.append(button)
        # Four action cards below already navigate to these destinations.
        # Keep existing quick-button handlers for compatibility, not a second visible menu.
        quick_holder = QWidget(panel)
        quick_holder.setLayout(self.release_quick_navigation)
        quick_holder.hide()  # The four task cards replace duplicate shortcut buttons.
        self._quick_tab_columns = 4
        grid = QGridLayout()
        grid.setHorizontalSpacing(12)
        grid.setVerticalSpacing(12)
        cards = (
            ('Hazır EXE Yayımla', 'Hazır kurulum dosyasını yayımla.', 0),
            ('Kaynaktan Yayımla', 'Klasör, ZIP veya GitHub kaynağı.', 7),
            ('Yayınlar ve Taslaklar', 'Sürümleri ve taslakları yönet.', 10),
            ('Uygulama ve Depo Yönetimi', 'Uygulamalar ve depo bağlantıları.', 11),
        )
        routes = ('expert-package', 'expert-source', 'expert-release', 'expert-config')
        self.home_buttons = []
        for i, (title, detail, dest) in enumerate(cards):
            card = self._navigation_card(title, detail, routes[i], featured=False)
            card.clicked.connect(lambda checked=False, target=dest: self._open_release_task(target))
            grid.addWidget(card, 0 if i == 0 else 1 + (i - 1) // 2,
                           0 if i == 0 else (i - 1) % 2, 1, 2 if i == 0 else 1)
            self.home_buttons.append(card)
        grid.setColumnStretch(0, 1)
        grid.setColumnStretch(1, 1)
        self.home_grid = grid
        outer.addLayout(grid)
        self._reflow_home_cards(2 if self.width() >= 760 else 1)
        self._reflow_release_quick_tabs()
        self._reflow_home_selection()
        outer.addStretch(1)
        return panel

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if not hasattr(self, 'home_grid'):
            return
        # The effective content width is smaller than the panel width because the
        # release page is wrapped by a shared scroll area and outer margins. Keep
        # one-column cards until the panel is comfortably wide to avoid 800x600
        # and ~1024 px horizontal overflow.
        width = max(0, self.width())
        columns = 1 if width < 760 else 2
        self._reflow_release_quick_tabs()
        self._reflow_home_cards(columns)
        self._reflow_hub_card_grids()
        self._reflow_artifact_actions()
        self._reflow_home_selection()
        self._reflow_source_actions()

    def _reflow_source_actions(self):
        """Two action columns normally; one below 640px without clipped labels."""
        if not hasattr(self, 'source_action_grid'):
            return
        columns = 1 if self.width() < 640 else 2
        if getattr(self, '_source_action_columns', None) == columns:
            return
        self._source_action_columns = columns
        for button in self.source_action_buttons:
            self.source_action_grid.removeWidget(button)
        for index, button in enumerate(self.source_action_buttons):
            self.source_action_grid.addWidget(button, index // columns, index % columns)
        for index in range(2):
            self.source_action_grid.setColumnStretch(index, int(index < columns))

    def _reflow_home_selection(self):
        if not hasattr(self, 'home_selection_grid'):
            return
        compact = self.width() < 630
        if getattr(self, '_release_selection_compact', None) == compact:
            return
        self._release_selection_compact = compact
        grid = self.home_selection_grid
        controls = (self.home_category_label, self.home_application_label,
                    self.home_category, self.home_application)
        for control in controls:
            grid.removeWidget(control)
        if compact:
            grid.addWidget(self.home_category_label, 0, 0)
            grid.addWidget(self.home_category, 1, 0)
            grid.addWidget(self.home_application_label, 2, 0)
            grid.addWidget(self.home_application, 3, 0)
            grid.setColumnStretch(0, 1)
            grid.setColumnStretch(1, 0)
        else:
            grid.addWidget(self.home_category_label, 0, 0)
            grid.addWidget(self.home_application_label, 0, 1)
            grid.addWidget(self.home_category, 1, 0)
            grid.addWidget(self.home_application, 1, 1)
            grid.setColumnStretch(0, 1)
            grid.setColumnStretch(1, 1)
        grid.activate()

    def _reflow_home_cards(self, columns):
        if getattr(self, '_home_columns', None) == columns:
            return
        self._home_columns = columns
        for card in self.home_buttons:
            self.home_grid.removeWidget(card)
        for index, card in enumerate(self.home_buttons):
            self.home_grid.addWidget(card, index // columns, index % columns)
        for index in range(2):
            self.home_grid.setColumnStretch(index, int(index < columns))

    def _reflow_release_quick_tabs(self):
        if not hasattr(self, 'release_quick_buttons'):
            return
        width = max(0, self.width())
        columns = 2 if self.width() < 750 else 4
        if width < 1100:
            columns = 2
        if getattr(self, '_quick_tab_columns', None) == columns:
            return
        self._quick_tab_columns = columns
        # A grid keeps a compact and readable navigation at 800x600 as well.
        grid = getattr(self, '_quick_tab_grid', None)
        if grid is None:
            return
        for button in self.release_quick_buttons:
            grid.removeWidget(button)
        for index, button in enumerate(self.release_quick_buttons):
            grid.addWidget(button, index // columns, index % columns)
        for column in range(4):
            grid.setColumnStretch(column, int(column < columns))

    def _reflow_hub_card_grids(self):
        width = max(0, self.width())
        columns = 1 if width < 760 else 2
        for grid, cards in getattr(self, '_hub_card_grids', []):
            if grid.property('packpilotColumns') == columns:
                continue
            grid.setProperty('packpilotColumns', columns)
            for card in cards:
                grid.removeWidget(card)
            for index, card in enumerate(cards):
                grid.addWidget(card, index // columns, index % columns)
            for column in range(2):
                grid.setColumnStretch(column, int(column < columns))

    def _navigation_card(self, title, description, route, *, featured=False):
        dark = getattr(getattr(self.host, 'theme', None), 'currentIndex', lambda: 0)() == 0
        return ReleaseNavigationCard(title, description, route, featured=featured, dark=dark)

    def _hub_card_grid(self, layout, records):
        """Expert chooser cards with responsive one/two-column reflow."""
        grid = QGridLayout()
        grid.setHorizontalSpacing(12)
        grid.setVerticalSpacing(12)
        cards = []
        for index, (title, description, route, callback) in enumerate(records):
            card = self._navigation_card(title, description, route, featured=False)
            card.clicked.connect(callback)
            cards.append(card)
        self._hub_card_grids.append((grid, cards))
        layout.addLayout(grid)
        self._reflow_hub_card_grids()

    def _make_publications_hub(self):
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(16, 12, 16, 12)
        layout.setSpacing(12)
        heading = QLabel('Yayınlar ve taslaklar')
        heading.setObjectName('releaseChooserHeading')
        layout.addWidget(heading)
        subtitle = QLabel('Taslakları, yayımlanmış sürümleri ve doğrulanmış paketleri tek yerden yönetin.')
        subtitle.setObjectName('releaseChooserSubtitle')
        subtitle.setWordWrap(True)
        layout.addWidget(subtitle)
        records = (
            ('GitHub Taslakları', 'Taslak sürümleri ve dosyalarını listele', 'expert-release', 4),
            ('Yayımlanmış Sürümler', 'Yayına alınmış sürümleri listele', 'expert-package', 5),
            ('Tüm Sürümler', 'Taslak ve yayınları bir arada görüntüle', 'expert-config', 3),
            ('İmzalı Paketten Devam', 'Doğrulanmış paket işinden devam et', 'expert-sign', 1),
        )
        self._hub_card_grid(layout, [(title, detail, route,
            lambda checked=False, target=index: self._open_release_task(target))
            for title, detail, route, index in records])
        layout.addStretch(1)
        return page

    def _make_management_hub(self):
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(16, 12, 16, 12)
        layout.setSpacing(12)
        heading = QLabel('Uygulama ve depo yönetimi')
        heading.setObjectName('releaseChooserHeading')
        layout.addWidget(heading)
        subtitle = QLabel('Uygulama kayıtları, GitHub bağlantıları ve kaynak gönderimini yönetin.')
        subtitle.setObjectName('releaseChooserSubtitle')
        subtitle.setWordWrap(True)
        layout.addWidget(subtitle)
        self._hub_card_grid(layout, [
            ('Uygulamalarım', 'Uygulama profilleri ve kayıtları', 'expert-config',
                lambda checked=False: self.host._open_recovery()),
            ('GitHub Projesi Tanıt', 'Kaynak deposunu incele ve uygulama olarak kaydet', 'expert-source',
                lambda checked=False: self._open_release_task(self.repository_import_index)),
            ('Depo ve Yayın Ayarları', 'Yayın deposu eşleştirmelerini düzenle', 'expert-release',
                lambda checked=False: self._open_release_task(2)),
            ('Kaynak Gönderimi', 'Özel depoya kaynak aktarımı', 'expert-build',
                lambda checked=False: self._open_release_task(6)),
        ])
        layout.addStretch(1)
        return page

    def _home_category_changed(self, index):
        """Filter publication choices through the canonical category selector."""
        if index < 0 or getattr(self.host, 'thread', None) is not None:
            self._sync_home_application()
            return
        category = self.home_category.itemText(index)
        canonical_index = self.host.category_choice.findText(category)
        if canonical_index >= 0 and canonical_index != self.host.category_choice.currentIndex():
            self.host.category_choice.setCurrentIndex(canonical_index)
        self._sync_home_application()

    def _home_application_changed(self):
        """Apply only a registered app from the host's *active* profile list."""
        app = self.home_application.currentData()
        if not app or app == self.host.selected_application_id():
            return
        if getattr(self.host, 'thread', None) is not None:
            QMessageBox.warning(self, 'Devam eden işlem', 'Aktif işlem bitmeden uygulama değiştirilemez.')
            self._sync_home_application()
            return
        if app.startswith('github:'):
            repository = app.removeprefix('github:')
            index = self.source_repo.findData(repository)
            if index >= 0:
                self._open_release_task(self.repository_import_index)
                self.source_repo.setCurrentIndex(index)
            self._sync_home_application()
            return
        meta = getattr(self.host, 'project_meta', {}).get(app)
        if not meta:
            # A built-in project may be known but not yet added to Projelerim.
            # Selecting it here is an explicit user choice to activate its profile.
            from catalog import APPLICATIONS as BUILTIN_APPLICATIONS
            if app not in BUILTIN_APPLICATIONS.values():
                QMessageBox.warning(self, 'Uygulama seçimi', 'Bu uygulama artık kayıtlı değil. Listeyi yenileyin.')
                self._sync_home_application()
                return
            self.host.set_saved_profile(app, True)
            self.host._load_project_choices()
            meta = getattr(self.host, 'project_meta', {}).get(app)
            if not meta:
                QMessageBox.warning(self, 'Uygulama seçimi', 'Uygulama profili etkinleştirilemedi.')
                self._sync_home_application()
                return
        category = 'Chrome / Edge Eklentileri' if meta.get('kind') == 'extension' else 'Windows Uygulamaları'
        index = self.host.category_choice.findText(category)
        if index < 0:
            QMessageBox.warning(self, 'Uygulama seçimi', 'Uygulama kategorisi bulunamadı.')
            self._sync_home_application()
            return
        if self.host.category_choice.currentIndex() == index:
            self.host._changed_category(category)
        else:
            self.host.category_choice.setCurrentIndex(index)
        # _changed_category rebuilds the canonical selector; never select by a
        # stale label or by a static catalog unrelated to the active profile.
        target = self.host.app_choice.findText(meta['name'])
        if target >= 0:
            self.host.app_choice.setCurrentIndex(target)
        if self.host.selected_application_id() != app:
            QMessageBox.warning(self, 'Uygulama seçimi', 'Uygulama profili eşleştirilemedi.')
        self._sync_home_application()

    def _sync_home_application(self):
        """Mirror saved/enabled built-in and custom apps, not static catalog."""
        if not hasattr(self, 'home_application'):
            return
        from app_badges import make_app_icon
        previous = self.host.selected_application_id()
        combo = self.home_application
        combo.blockSignals(True)
        combo.clear()
        combo.addItem('Uygulama seçin…', '')
        # The host owns one active application catalog. Do not inject
        # unregistered built-ins or unrelated GitHub repositories here: those
        # belong to explicit add/import operations, not the active selector.
        profiles = dict(getattr(self.host, 'project_meta', {}))
        category_box = getattr(self, 'home_category', None)
        selected_category = self.host.category_choice.currentText()
        if category_box is not None:
            category_box.blockSignals(True)
            match = category_box.findText(selected_category)
            if match >= 0:
                category_box.setCurrentIndex(match)
            category_box.blockSignals(False)
        is_extension = selected_category == 'Chrome / Edge Eklentileri'
        for identity, meta in sorted(profiles.items(), key=lambda item: item[1]['name'].casefold()):
            if (meta.get('kind') == 'extension') != is_extension:
                continue
            name = meta['name']
            app_icon = make_app_icon(name, identity, kind=meta.get('kind', 'windows'), logo_path=meta.get('logo'))
            combo.addItem(app_icon, name, identity)
        index = combo.findData(previous)
        combo.setCurrentIndex(index if index >= 0 else 0)
        combo.blockSignals(False)
        summary = getattr(self, 'home_selection_summary', None)
        if summary is not None:
            selected = combo.currentText() if combo.currentData() else ''
            summary.setText(
                f'Seçili uygulama: {selected} · Yayın işlemleri son onay gerektirir.'
                if selected else 'Uygulama seçilmedi · Kaynaktan yayımlama için doğrudan kaynak da seçebilirsiniz.')

    def _install_return_navigation(self):
        """Give *every* task page an Expert-Mode-like heading and fixed back action."""
        titles = {
            0: ('Hazır EXE Yayımla', 'Mevcut kurulum dosyasını incele ve yayın kanıtlarını doğrula.', 'expert-package'),
            1: ('Doğrulanmış İşler', 'Daha önce hazırlanmış imzalı paket işinden devam et.', 'expert-sign'),
            2: ('Depo Bağlantıları', 'Uygulama ve yayın deposu eşleştirmelerini yönet.', 'expert-config'),
            3: ('Sürümler', 'GitHub sürüm kayıtlarını görüntüle.', 'expert-release'),
            4: ('Taslaklar', 'Yayınlanmamış GitHub taslaklarını kontrol et.', 'expert-release'),
            5: ('Yayımlanmış', 'Herkese açık sürümleri görüntüle.', 'expert-package'),
            6: ('Kaynak Gönderimi', 'Kaynak dosyalarını güvenli biçimde gönder.', 'expert-source'),
        }
        # The first seven legacy destinations retain stable indices.
        titles[self.source_publish_index] = ('Kaynaktan Yayımla', 'Kaynağını seç, gerekli kontrolleri yap ve yayın taslağı hazırla.', 'expert-source')
        titles[self.repository_import_index] = ('GitHub Projesi Tanıt', 'Yeni GitHub kaynağını incele ve kayıt oluştur.', 'expert-source')
        titles[self.publications_index] = ('Yayınlar ve Taslaklar', 'Yönetmek istediğin yayın işlemini seç.', 'expert-release')
        titles[self.management_index] = ('Uygulama ve Depo Yönetimi', 'Yönetmek istediğin işlemi seç.', 'expert-config')
        self.task_headers = []
        dark = getattr(getattr(self.host, 'theme', None), 'currentIndex', lambda: 0)() == 0
        for index in range(self.tabs.count()):
            if index == self.home_tab_index:
                continue
            scroll = self.tabs.widget(index)
            content = scroll.widget() if hasattr(scroll, 'widget') else scroll
            layout = content.layout()
            if layout is None:
                continue
            title, detail, route = titles.get(index, ('Yayın İşlemi', 'İşlem ayrıntılarını kontrol et.', 'expert-release'))
            header = QFrame()
            header.setObjectName('releaseTaskCompactHeader')
            horizontal = QHBoxLayout(header)
            horizontal.setContentsMargins(4, 4, 4, 8)
            horizontal.setSpacing(12)
            icon = ExpertStageMark(route, 32, dark=dark)
            horizontal.addWidget(icon)
            words = QVBoxLayout()
            words.setSpacing(3)
            heading = QLabel(title)
            heading.setObjectName('releaseTaskHeading')
            description = QLabel(detail)
            description.setObjectName('releaseTaskSubheading')
            description.setWordWrap(True)
            words.addWidget(heading)
            words.addWidget(description)
            horizontal.addLayout(words, 1)
            back = QPushButton('Üst menüye dön')
            back.setObjectName('releaseReturnButton')
            from visual_identity import icon as navigation_icon
            back.setIcon(navigation_icon('back', '#cbd5e1' if dark else '#334155'))
            back.setFixedHeight(40)
            back.setMinimumWidth(0)
            back.setSizePolicy(QSizePolicy.Maximum, QSizePolicy.Fixed)
            back.clicked.connect(lambda checked=False, page=index: self._return_to_parent(page))
            horizontal.addWidget(back)
            layout.insertWidget(0, header)
            self.task_headers.append((header, icon))

    def _release_page_changed(self, index):
        is_home = index == self.home_tab_index
        inset = 0 if is_home else 8
        self.layout().setContentsMargins(inset, inset, inset, inset)
        if self.host.stage_stack.currentWidget() is self:
            self.host.section_navigation.setVisible(is_home)
        self.application_context.hide()
        self.release_hint.hide()
        if index in (3, 4, 5) and self._version_worker is None:
            app = self.versions_app.currentData()
            if app and (self._version_app != app or not self._version_records):
                self._load_versions()

    def _default_release_parent(self, page):
        if page in (1, 3, 4, 5):
            return self.publications_index
        if page in (2, 6, self.repository_import_index):
            return self.management_index
        return self.home_tab_index

    def _return_to_parent(self, page=None):
        current = self.tabs.currentIndex()
        if page is not None and page != current:
            return
        parent = (self._release_return_stack.pop() if self._release_return_stack
                  else self._default_release_parent(current))
        if parent == current or parent < 0 or parent >= self.tabs.count():
            parent = self.home_tab_index
        self.tabs.setCurrentIndex(parent)

    def show_home(self):
        self._release_return_stack.clear()
        self.tabs.setCurrentIndex(self.home_tab_index)

    def _open_release_task(self, target):
        # Back follows the actual navigation path: home -> hub -> details.
        current = self.tabs.currentIndex()
        if current != target:
            self._release_return_stack.append(current)
        self.tabs.setCurrentIndex(target)
        if target == self.source_publish_index:
            self._refresh_source_publish()

    def _make_versions_tab(self):
        panel = QWidget()
        layout = QVBoxLayout(panel)
        layout.setContentsMargins(16, 12, 16, 16)
        layout.setSpacing(12)
        layout.addWidget(self._release_section('GitHub sürüm kayıtları',
            'Tüm sürümleri listeleyin; taslaklar ve yayımlanmış sürümler ayrı bölümlerden de görülebilir.'))
        self.versions_app = QComboBox()
        for app in sorted(repositories()):
            self.versions_app.addItem(app, app)
        self.versions_app.currentIndexChanged.connect(self._version_selection_changed)
        layout.addWidget(self.versions_app)
        self.versions_app.hide()  # Shared application header owns the selection.
        self.versions_filter = QComboBox()
        self.versions_filter.addItems(['Tüm sürümler', 'Taslaklar', 'Yayımlanmış sürümler'])
        self.versions_filter.currentIndexChanged.connect(self._render_versions)
        layout.addWidget(self.versions_filter)
        self.versions_filter.hide()
        self.versions_refresh = QPushButton('GitHub sürümlerini yenile')
        self.versions_refresh.setMinimumHeight(44)
        self.versions_refresh.setMaximumWidth(320)
        self.versions_refresh.clicked.connect(self._load_versions)
        layout.addWidget(self.versions_refresh)
        self.versions_status = QLabel('Sürüm listesi isteğinizle GitHub’dan okunur. '
            'Listelenen bir yayın, paket imzasının veya test kanıtlarının doğrulandığı anlamına gelmez.')
        self.versions_status.setWordWrap(True)
        layout.addWidget(self.versions_status)
        self.versions_table = QTableWidget(0, 4)
        self.versions_table.setHorizontalHeaderLabels(['Sürüm', 'Durum', 'Dosyalar', 'Depo'])
        self.versions_table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.versions_table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeToContents)
        self.versions_table.horizontalHeader().setStretchLastSection(True)
        self._style_release_versions_table(self.versions_table)
        layout.addWidget(self.versions_table, 1)
        self._version_views = {0: {'table': self.versions_table, 'status': self.versions_status, 'refresh': self.versions_refresh}}
        return panel

    def _version_selection_changed(self):
        self._version_records = []
        self._version_app = None
        self._render_versions()
        self.versions_status.setText('Uygulama değişti. Güncel sürümleri GitHub’dan listeleyin.')

    def _load_versions(self):
        if self._version_worker is not None:
            return
        app = self.versions_app.currentData()
        if not app:
            return
        self._version_records = []
        self._version_app = None
        self._render_versions()
        for view in self._version_views.values():
            view['status'].setText('GitHub sürümleri okunuyor…')
        for view in self._version_views.values():
            view['refresh'].setEnabled(False)
        worker = VersionListWorker(app, self)
        self._version_worker = worker
        worker.completed.connect(self._versions_loaded)
        worker.finished.connect(self._versions_finished)
        worker.start()

    def _versions_finished(self):
        self._version_worker = None
        for view in self._version_views.values():
            view['refresh'].setEnabled(True)

    def _versions_loaded(self, app, records, error):
        if self.versions_app.currentData() != app:
            return
        self._version_app = app
        self._version_records = list(records) if not error else []
        self._render_versions()
        for view in self._version_views.values():
            view['status'].setText('Sürümler alınamadı: ' + error if error else
                f'{len(records)} sürüm bulundu. Bu liste paket bütünlüğü veya yayın uygunluğu kanıtı değildir.')

    def _make_filtered_versions_tab(self, mode):
        panel = QWidget()
        layout = QVBoxLayout(panel)
        title = 'Taslak yayınlar' if mode == 1 else 'Yayımlanmış sürümler'
        layout.setContentsMargins(16, 12, 16, 16)
        layout.setSpacing(12)
        layout.addWidget(self._release_section(title,
            'Henüz yayımlanmamış GitHub taslakları.' if mode == 1 else
            'GitHub’da yayımlanmış sürümler; taslaklar bu listede gösterilmez.'))
        refresh = QPushButton('Taslakları listele' if mode == 1 else 'Yayımlanmış sürümleri listele')
        refresh.clicked.connect(self._load_versions)
        refresh.setMinimumHeight(44)
        refresh.setMaximumWidth(320)
        layout.addWidget(refresh)
        status = QLabel('Önce uygulama seçip listeleyin.')
        status.setWordWrap(True)
        layout.addWidget(status)
        table = QTableWidget(0, 4)
        table.setHorizontalHeaderLabels(['Sürüm', 'Durum', 'Dosyalar', 'Depo'])
        table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeToContents)
        table.horizontalHeader().setStretchLastSection(True)
        self._style_release_versions_table(table)
        layout.addWidget(table, 1)
        self._version_views[mode] = {'table': table, 'status': status, 'refresh': refresh}
        return panel

    def _render_versions(self):
        if not hasattr(self, '_version_views'):
            return
        labels = {0: 'Tüm sürümler', 1: 'Taslaklar', 2: 'Yayımlanmış sürümler'}
        for mode, view in self._version_views.items():
            records = [r for r in self._version_records
                       if mode == 0 or mode == 1 and r['draft'] or mode == 2 and not r['draft']]
            table = view['table']
            table.setRowCount(len(records))
            for row, item in enumerate(records):
                status = 'Taslak' if item['draft'] else 'Ön sürüm' if item['prerelease'] else 'Yayımlandı'
                for col, value in enumerate((item['version'], status, item['assets'], item['repository'])):
                    table.setItem(row, col, QTableWidgetItem(str(value)))
            view['status'].setText(f'{labels[mode]}: {len(records)} kayıt.' if self._version_app else
                                   labels[mode] + ': uygulama seçip listeleyin.')
        selected = self._version_views.get(self.versions_filter.currentIndex(), self._version_views[0])
        self.versions_table = selected['table']
        self.versions_status = selected['status']
        self.versions_refresh = selected['refresh']

    def _make_source_tab(self):
        panel = QWidget()
        layout = QVBoxLayout(panel)
        layout.setContentsMargins(16, 12, 16, 16)
        layout.setSpacing(12)
        # The page heading and four-step timeline already identify this
        # workflow. Do not repeat them inside an oversized decorative box.
        source_intro = QLabel('Kaynağı ve özel hedef depoyu doğrulayın; ardından değişiklikleri inceleyip taslak PR hazırlayın.')
        source_intro.setObjectName('releaseChooserSubtitle')
        source_intro.setWordWrap(True)
        layout.addWidget(source_intro)
        # The source-sending page must not rely on an invisible selection on
        # the publishing chooser: users can pick the canonical app right here.
        source_selection = QHBoxLayout()
        source_selection.setSpacing(10)
        source_app_label = QLabel('Uygulama')
        self.source_app_choice = QComboBox()
        self.source_app_choice.setObjectName('releaseSourceApplicationChoice')
        self.source_app_choice.setAccessibleName('Doğrulanacak uygulama ve depo')
        self.source_app_choice.setFixedHeight(44)
        self.source_app_choice.setMinimumWidth(0)
        self.source_app_choice.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self.source_app_choice.addItem('Uygulama seçin…', '')
        self.source_app_choice.currentIndexChanged.connect(self._source_application_changed)
        source_selection.addWidget(source_app_label)
        source_selection.addWidget(self.source_app_choice, 1)
        layout.addLayout(source_selection)
        self.source_target = QLabel('Özel hedef GitHub deposu: Uygulama seçin.')
        self.source_target.setWordWrap(True)
        self.source_target.setObjectName('releaseSelectionSummary')
        layout.addWidget(self.source_target)
        repo_verification = QHBoxLayout()
        repo_verification.setSpacing(10)
        self.source_repo_verification_status = QLabel('Henüz doğrulanmadı')
        self.source_repo_verification_status.setObjectName('releaseChooserSubtitle')
        self.source_repo_verification_status.setWordWrap(True)
        self.source_repo_verification_status.setAccessibleName('Hedef GitHub deposu doğrulama durumu')
        repo_verification.addWidget(self.source_repo_verification_status, 1)
        self.source_repo_verify_button = QPushButton('Depoyu doğrula')
        self.source_repo_verify_button.setObjectName('releaseArtifactActionButton')
        self.source_repo_verify_button.setMinimumHeight(44)
        self.source_repo_verify_button.clicked.connect(self._verify_private_source_repository)
        repo_verification.addWidget(self.source_repo_verify_button)
        layout.addLayout(repo_verification)
        # Same numbered-circle language as the approved EXE publishing page.
        # These markers indicate the current UI step, not successful PR publication.
        source_steps = QFrame(panel)
        source_steps.setObjectName('releaseArtifactStepsPanel')
        source_steps_row = QHBoxLayout(source_steps)
        source_steps_row.setContentsMargins(12, 10, 12, 10)
        source_steps_row.setSpacing(7)
        self.source_flow_dots = []
        for number, caption in enumerate(('Kaynak seç', 'Hedefi doğrula',
                                          'Değişiklikleri incele', 'Taslak PR'), 1):
            dot = QLabel(str(number))
            dot.setObjectName('releaseArtifactStepDot')
            dot.setProperty('activeStep', number == 1)
            dot.setAlignment(Qt.AlignCenter)
            dot.setFixedSize(32, 32)
            source_steps_row.addWidget(dot)
            description = QLabel(caption)
            description.setObjectName('releaseArtifactStepCaption')
            source_steps_row.addWidget(description)
            self.source_flow_dots.append(dot)
            if number != 4:
                line = QFrame()
                line.setObjectName('releaseArtifactStepConnector')
                line.setFixedHeight(1)
                source_steps_row.addWidget(line, 1)
        layout.addWidget(source_steps)
        layout.addWidget(self._source_instruction('Yerel kaynak',
            'Kaynak klasörünü veya ZIP dosyasını seçin.'))
        self.source_folder = QLineEdit()
        self.source_folder.setReadOnly(True)
        self.source_folder.setFixedHeight(44)
        self.source_folder.setPlaceholderText('Kaynak klasörü veya ZIP dosyası')
        source_folder_row = QHBoxLayout()
        source_folder_row.setSpacing(10)
        self.source_folder.setMinimumWidth(0)
        self.source_folder.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        source_folder_row.addWidget(self.source_folder, 1)
        self.source_folder_choose_button = QPushButton('Kaynak klasörü seç')
        self.source_folder_choose_button.setObjectName('releaseArtifactActionButton')
        self.source_folder_choose_button.setMinimumHeight(44)
        self.source_folder_choose_button.setMinimumWidth(0)
        self.source_folder_choose_button.clicked.connect(self._choose_source_folder)
        source_folder_row.addWidget(self.source_folder_choose_button)
        self.source_zip_choose_button = QPushButton('ZIP seç…')
        self.source_zip_choose_button.setObjectName('releaseArtifactActionButton')
        self.source_zip_choose_button.setMinimumHeight(44)
        self.source_zip_choose_button.clicked.connect(self._choose_source_zip)
        source_folder_row.addWidget(self.source_zip_choose_button)
        layout.addLayout(source_folder_row)
        self.source_zip_mode = QComboBox()
        self.source_zip_mode.setAccessibleName('ZIP gönderim biçimi')
        self.source_zip_mode.addItem('ZIP’i aç ve kaynak dosyalarını gönder', 'zip-files')
        self.source_zip_mode.addItem('ZIP’i tek arşiv dosyası olarak gönder', 'zip-archive')
        self.source_zip_mode.hide()
        layout.addWidget(self.source_zip_mode)
        self.source_folder.textChanged.connect(
            lambda path: self.source_zip_mode.setVisible(bool(path) and Path(path).is_file()))
        self.source_zip_mode.currentIndexChanged.connect(lambda: self._set_source_active_step(2))
        layout.addWidget(self._source_instruction('Değişiklikleri incele ve onayla',
            'Ön inceleme yereldir. PR oluşturma ayrıca kullanıcı onayı ve mevcut güvenlik kontrollerini gerektirir.'))
        controls = QGridLayout()
        controls.setHorizontalSpacing(10)
        controls.setVerticalSpacing(8)
        download = QPushButton('Güncel kaynağı indir')
        download.clicked.connect(self._download_source)
        inspect = QPushButton('Değişiklikleri incele')
        inspect.clicked.connect(lambda: self._source_action(False))
        upload = QPushButton('Özel depoda taslak PR aç')
        upload.clicked.connect(lambda: self._source_action(True))
        self.source_action_buttons = (download, inspect, upload)
        for index, button in enumerate(self.source_action_buttons):
            button.setObjectName('releaseArtifactPrimaryButton' if button is inspect else 'releaseArtifactActionButton')
            button.setMinimumHeight(44)
            button.setMinimumWidth(0)
            button.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
            controls.addWidget(button, index // 2, index % 2)
        controls.setColumnStretch(0, 1)
        controls.setColumnStretch(1, 1)
        self.source_action_grid = controls
        layout.addLayout(controls)
        note = QLabel('ⓘ  Kaynak gönderimi imzalı paket yayınlamaz. Taslak PR oluşturmadan önce hedefi ve değişiklikleri gözden geçirin.')
        note.setObjectName('releaseChooserSubtitle')
        note.setWordWrap(True)
        layout.addWidget(note)
        layout.addStretch(1)
        return panel

    def _sync_source_application_selector(self):
        """Mirror the canonical registered app catalog on the PR screen."""
        if not hasattr(self, 'source_app_choice'):
            return
        from app_badges import make_app_icon
        combo = self.source_app_choice
        selected = self.host.selected_application_id()
        combo.blockSignals(True)
        combo.clear()
        combo.addItem('Uygulama seçin…', '')
        for identity, meta in sorted(getattr(self.host, 'project_meta', {}).items(),
                                     key=lambda pair: pair[1].get('name', '').casefold()):
            name = meta.get('name') or identity
            combo.addItem(make_app_icon(name, identity, kind=meta.get('kind', 'windows'),
                                        logo_path=meta.get('logo')), name, identity)
        idx = combo.findData(selected)
        combo.setCurrentIndex(idx if idx >= 0 else 0)
        combo.blockSignals(False)

    def _source_application_changed(self):
        """Use the already vetted shared-catalog application selection path."""
        app = self.source_app_choice.currentData()
        if not app or app == self.host.selected_application_id():
            return
        idx = self.home_application.findData(app)
        if idx < 0:
            # The source may be of a different category; switch the canonical
            # category first and let the existing selector refresh itself.
            meta = getattr(self.host, 'project_meta', {}).get(app, {})
            kind = 'Chrome / Edge Eklentileri' if meta.get('kind') == 'extension' else 'Windows Uygulamaları'
            cat = self.home_category.findText(kind)
            if cat >= 0:
                self.home_category.setCurrentIndex(cat)
            idx = self.home_application.findData(app)
        if idx >= 0:
            self.home_application.setCurrentIndex(idx)
        else:
            self.source_repo_verification_status.setText(
                'Uygulama seçilemedi. Kayıtlı uygulamaları yenileyin.')
            self._sync_source_application_selector()

    def _verify_private_source_repository(self):
        """Check only selected repository metadata; never push or create a PR."""
        if self._private_repo_check_worker is not None:
            return
        app = self.host.selected_application_id()
        repo = repositories().get(app) if app else None
        self._private_repo_check_result = None
        if self.host.thread is not None:
            self.source_repo_verification_status.setText(
                'Devam eden işlem bitmeden depo doğrulaması yapılamaz.')
            return
        if not app:
            self.source_repo_verification_status.setText(
                'Önce yukarıdaki Uygulama alanından kayıtlı bir uygulama seçin.')
            self.source_app_choice.setFocus()
            return
        if not repo:
            self.source_repo_verification_status.setText(
                'Bu uygulamaya kayıtlı hedef GitHub deposu bulunamadı. Uygulamalarım bölümünden depo bağlantısı ekleyin.')
            return
        self.source_repo_verification_status.setText('GitHub özel depo erişimi kontrol ediliyor…')
        self.source_repo_verify_button.setEnabled(False)
        worker = PrivateRepositoryVerificationWorker(app, repo, self)
        self._private_repo_check_worker = worker
        worker.completed.connect(self._private_source_repository_checked)
        worker.finished.connect(self._private_source_repository_check_finished)
        worker.start()

    def _private_source_repository_checked(self, app, repo, result, error):
        # Ignore responses belonging to a previous app/depot selection.
        current_app = self.host.selected_application_id()
        if current_app != app or repositories().get(current_app) != repo:
            return
        if error or not result.get('verified') or not result.get('private'):
            self._private_repo_check_result = None
            self.source_repo_verification_status.setText(
                error or 'Hedef depo doğrulanamadı.')
            return
        self._private_repo_check_result = (app, repo)
        self.source_repo_verification_status.setText(
            '✓ Özel depo doğrulandı: ' + repo +
            ' · GitHub erişimi ve depo kimliği kontrol edildi. PR henüz açılmadı.')
        self._set_source_active_step(2)

    def _private_source_repository_check_finished(self):
        self._private_repo_check_worker = None
        self.source_repo_verify_button.setEnabled(True)

    def _set_source_active_step(self, number):
        # Workflow labels must not imply that inspection or GitHub submission succeeded.
        for index, dot in enumerate(getattr(self, 'source_flow_dots', ()), 1):
            dot.setProperty('activeStep', index == number)
            dot.style().unpolish(dot)
            dot.style().polish(dot)
            dot.update()

    def _choose_source_folder(self):
        path = QFileDialog.getExistingDirectory(self, 'Güncellenmiş kaynak klasörü')
        if path:
            self.source_folder.setText(path)
            self._set_source_active_step(2)

    def _choose_source_zip(self):
        path, _ = QFileDialog.getOpenFileName(self, 'Gönderilecek kaynak ZIP dosyasını seç', '',
                                               'ZIP arşivleri (*.zip)')
        if path:
            self.source_zip_mode.setCurrentIndex(0)
            self.source_folder.setText(path)
            self._set_source_active_step(2)

    def _download_source(self):
        if self.host.thread is not None or not self.host._require_application():
            return
        self.host._set_source_mode('github')
        self.host._sync()

    def _source_action(self, upload):
        if self.host.thread is not None or not self.host._require_application():
            return
        source = self.source_folder.text().strip()
        folder = bool(source) and Path(source).is_dir()
        archive = bool(source) and Path(source).is_file() and Path(source).suffix.lower() == '.zip'
        if not (folder or archive):
            QMessageBox.warning(self, 'Kaynak gerekli', 'Önce güncel kaynak klasörünü veya ZIP dosyasını seçin.')
            return
        # Show the requested operation phase, never a false completion state.
        self._set_source_active_step(4 if upload else 3)
        self.host._local_to_github_pr(upload, source=source,
                                      source_mode='folder' if folder else self.source_zip_mode.currentData())

    def _make_repository_import_tab(self):
        panel = QWidget()
        layout = QVBoxLayout(panel)
        title = QLabel('GitHub projesini tanıt')
        title.setObjectName('pageTitle')
        layout.addWidget(title)
        info = QLabel('Bir depoyu yalnızca önizle ve açıkça onaylarsan uygulama olarak kaydet. '
                      'Kaynak taraması yayın veya derleme başlatmaz.')
        info.setWordWrap(True)
        layout.addWidget(info)
        # Read-only source identity hints from the linked GitHub account.
        layout.addWidget(QLabel('GitHub kaynak deposu (isteğe bağlı)'))
        self.source_repo = QComboBox()
        self.source_repo.setEditable(False)
        self.source_repo.addItem('GitHub deposu seçin…', '')
        self.source_repo.currentIndexChanged.connect(self._source_selected)
        layout.addWidget(self.source_repo)
        self.source_identity = QPlainTextEdit()
        self.source_identity.setReadOnly(True)
        self.source_identity.setMaximumHeight(138)
        self.source_identity.setPlaceholderText('Depo seçildiğinde uygulama bilgileri otomatik okunur.')
        layout.addWidget(self.source_identity)
        source_note = QLabel('Bu bilgiler yalnızca öneridir. Kaynaklar indirilmez, çalıştırılmaz, '
                             'uygulama profili veya yayın yetkisi otomatik değiştirilmez.')
        source_note.setObjectName('subtitle')
        source_note.setWordWrap(True)
        layout.addWidget(source_note)
        register_row = ActionGridLayout()
        self.register_source_button = QPushButton('Uygulama Olarak Kaydet')
        self.register_source_button.setEnabled(False)
        self.register_source_button.clicked.connect(self._register_preview)
        register_row.addWidget(self.register_source_button)
        self.package_registered_button = QPushButton('Kaynakla Paketlemeye Geç')
        self.package_registered_button.setEnabled(False)
        self.package_registered_button.clicked.connect(self._package_registered_source)
        register_row.addWidget(self.package_registered_button)
        layout.addLayout(register_row)
        layout.addStretch(1)
        return panel

    def _make_new_tab(self):
        """Approved four-step EXE review UI; reuse the original safety handlers."""
        panel = QWidget()
        panel.setObjectName('releaseArtifactPage')
        layout = QVBoxLayout(panel)
        layout.setContentsMargins(12, 10, 12, 16)
        layout.setSpacing(12)

        steps_panel = QFrame(panel)
        steps_panel.setObjectName('releaseArtifactStepsPanel')
        steps_row = QHBoxLayout(steps_panel)
        steps_row.setContentsMargins(12, 10, 12, 10)
        steps_row.setSpacing(7)
        self.artifact_flow_dots = []
        for number, caption in enumerate(('EXE seç', 'Ön inceleme', 'Kanıtları doğrula',
                                          'Taslak yayına hazırla'), 1):
            dot = QLabel(str(number))
            dot.setObjectName('releaseArtifactStepDot')
            dot.setProperty('activeStep', number == 1)
            dot.setAlignment(Qt.AlignCenter)
            dot.setFixedSize(32, 32)
            steps_row.addWidget(dot)
            step_caption = QLabel(caption)
            step_caption.setObjectName('releaseArtifactStepCaption')
            steps_row.addWidget(step_caption)
            self.artifact_flow_dots.append(dot)
            if number != 4:
                connector = QFrame()
                connector.setObjectName('releaseArtifactStepConnector')
                connector.setFixedHeight(1)
                steps_row.addWidget(connector, 1)
        layout.addWidget(steps_panel)

        # Existing status text is retained for real-time inspection/evidence messages.
        self.artifact_step_label = QLabel('1 / 4 · EXE seç ve incele  →  2 / 4 · Kanıtları doğrula  →  '
                                          '3 / 4 · GitHub taslağı  →  4 / 4 · Son yayın onayı')
        self.artifact_step_label.setObjectName('sectionEyebrow')
        self.artifact_step_label.setWordWrap(True)
        layout.addWidget(self.artifact_step_label)
        self.artifact_step_label.hide()  # Shown only for real operation updates.

        instructions = QLabel('Hazır EXE veya MSI dosyasını seçin. Ön incelemede dosya özeti ve SHA-256 hesaplanır; '
                              'imza, test ve kurulum kanıtları sonraki adımda ayrıca doğrulanır.')
        instructions.setObjectName('releaseArtifactIntro')
        instructions.setWordWrap(True)
        layout.addWidget(instructions)
        self.app_combo = QComboBox()
        self.app_combo.currentIndexChanged.connect(self._show_target)
        layout.addWidget(self.app_combo)
        self.app_combo.hide()
        self.target_label = QLabel('')
        self.target_label.setObjectName('releaseArtifactTarget')
        self.target_label.setWordWrap(True)
        layout.addWidget(self.target_label)

        file_label = QLabel('Hazır dosya seçimi')
        file_label.setObjectName('releaseArtifactSectionHeading')
        layout.addWidget(file_label)
        src = QHBoxLayout()
        src.setSpacing(10)
        self.artifact_path = QLineEdit()
        self.artifact_path.setReadOnly(True)
        self.artifact_path.setFixedHeight(44)
        self.artifact_path.setPlaceholderText('Yayın için Setup EXE seçin. MSI yalnızca ön inceleme içindir.')
        browse = QPushButton('Dosya seç…')
        browse.setObjectName('releaseArtifactBrowse')
        browse.setFixedHeight(44)
        browse.setMinimumWidth(136)
        browse.clicked.connect(self._choose_artifact)
        src.addWidget(self.artifact_path, 1)
        src.addWidget(browse)
        layout.addLayout(src)

        inspection_frame = QFrame(panel)
        inspection_frame.setObjectName('releaseArtifactInspectionCard')
        inspection_layout = QVBoxLayout(inspection_frame)
        inspection_layout.setContentsMargins(14, 12, 14, 12)
        inspection_layout.setSpacing(7)
        inspection_heading = QLabel('Dosya özeti ve güvenli ön inceleme')
        inspection_heading.setObjectName('releaseArtifactSectionHeading')
        inspection_layout.addWidget(inspection_heading)
        self.inspection = QPlainTextEdit()
        self.inspection.setReadOnly(True)
        self.inspection.setMinimumHeight(100)
        self.inspection.setMaximumHeight(135)
        self.inspection.setPlaceholderText('Seçilen dosyanın güvenli ön incelemesi burada gösterilir.')
        inspection_layout.addWidget(self.inspection)
        layout.addWidget(inspection_frame)

        actions = QGridLayout()
        actions.setHorizontalSpacing(10)
        actions.setVerticalSpacing(8)
        review_button = QPushButton('Hazır Dosyayı İncele')
        review_button.setObjectName('releaseArtifactPrimaryButton')
        review_button.clicked.connect(self._inspect_artifact)
        self.review_artifact_button = review_button
        self.verify_artifact_button = QPushButton('Paket kanıtlarını doğrula ve yayına hazırlan')
        self.verify_artifact_button.setEnabled(False)
        self.verify_artifact_button.clicked.connect(self._verify_artifact_evidence)
        for column, button in enumerate((review_button, self.verify_artifact_button)):
            button.setObjectName('releaseArtifactPrimaryButton' if column == 0 else 'releaseArtifactActionButton')
            button.setMinimumHeight(44)
            button.setMinimumWidth(0)
            button.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
            actions.addWidget(button, 0, column)
            actions.setColumnStretch(column, 1)
        self.artifact_actions_grid = actions
        self.artifact_action_buttons = (review_button, self.verify_artifact_button)
        layout.addLayout(actions)
        warning = QLabel('ⓘ  Dosya seçimi otomatik imzalama veya yayın yetkisi vermez. Yayın için ayrıca kanıt doğrulaması ve açık son onay gerekir.')
        warning.setWordWrap(True)
        warning.setObjectName('releaseArtifactNotice')
        layout.addWidget(warning)
        layout.addStretch(1)
        return panel

    def _set_artifact_active_step(self, number):
        """Highlight the current action; never mark evidence or publication verified."""
        for index, dot in enumerate(self.artifact_flow_dots, 1):
            dot.setProperty('activeStep', index == number)
            dot.style().unpolish(dot)
            dot.style().polish(dot)
            dot.update()

    def _reflow_artifact_actions(self):
        """Keep the two artifact actions reachable at narrow widths."""
        if not hasattr(self, 'artifact_actions_grid'):
            return
        columns = 1 if self.width() < 665 else 2
        if getattr(self, '_artifact_action_columns', None) == columns:
            return
        self._artifact_action_columns = columns
        for button in self.artifact_action_buttons:
            self.artifact_actions_grid.removeWidget(button)
        for index, button in enumerate(self.artifact_action_buttons):
            self.artifact_actions_grid.addWidget(button, index // columns, index % columns)
        for column in range(2):
            self.artifact_actions_grid.setColumnStretch(column, int(column < columns))

    def _make_jobs_tab(self):
        panel = QWidget()
        layout = QVBoxLayout(panel)
        description = QLabel('Mevcut yayın işindeki test, imza ve SHA-256 kanıtları doğrulanarak '
                             'taslak hazırlanır. Taslak oluşturmakla herkese açık yayımlamak ayrı onaylardır.')
        description.setWordWrap(True)
        layout.addWidget(description)
        layout.addWidget(QLabel('Önceki yönetilen paketleme işi'))
        self.previous_job_combo = QComboBox()
        self.previous_job_combo.addItem('Önce uygulama seçip işleri listeleyin…', '')
        layout.addWidget(self.previous_job_combo)
        job_controls = QGridLayout()
        job_controls.setHorizontalSpacing(8)
        job_controls.setVerticalSpacing(8)
        refresh_jobs = QPushButton('İşleri Listele')
        refresh_jobs.clicked.connect(self._load_previous_jobs)
        refresh_jobs.setObjectName('releaseResponsiveAction')
        refresh_jobs.setMinimumWidth(0)
        refresh_jobs.setMinimumHeight(44)
        refresh_jobs.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        job_controls.addWidget(refresh_jobs, 0, 0)
        choose_job = QPushButton('Seçilen İşten Devam Et')
        choose_job.clicked.connect(self._adopt_previous_job)
        choose_job.setObjectName('releaseResponsiveAction')
        choose_job.setMinimumWidth(0)
        choose_job.setMinimumHeight(44)
        choose_job.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        job_controls.addWidget(choose_job, 0, 1)
        self.verified_job_lookup_grid = job_controls
        self.verified_job_lookup_buttons = (refresh_jobs, choose_job)
        job_controls.setColumnStretch(0, 1)
        job_controls.setColumnStretch(1, 1)
        layout.addLayout(job_controls)
        self.previous_job_status = QLabel('Seçilen uygulamanın sahipliği doğrulanmış işleri burada görünür.')
        self.previous_job_status.setWordWrap(True)
        layout.addWidget(self.previous_job_status)
        draft = QPushButton('Doğrulanmış İşten GitHub Taslağı Oluştur…')
        draft.clicked.connect(lambda: self._run_existing_release_action('draft'))
        resume = QPushButton('Ortak Akışla İmzala / Taslağa Devam Et…')
        resume.clicked.connect(lambda: self._run_existing_release_action('resume'))
        verify = QPushButton('GitHub Taslağını Yeniden Doğrula…')
        verify.clicked.connect(lambda: self._run_existing_release_action('verify'))
        publish = QPushButton('Yayını Ayrı Onayla…')
        publish.clicked.connect(lambda: self._run_existing_release_action('publish'))
        group_title = QLabel('Yayın hazırlığı ve doğrulama')
        group_title.setObjectName('releaseArtifactSectionHeading')
        layout.addWidget(group_title)
        self.verified_job_action_grid = QGridLayout()
        self.verified_job_action_grid.setHorizontalSpacing(8)
        self.verified_job_action_grid.setVerticalSpacing(8)
        self.verified_job_action_buttons = (resume, draft, verify, publish)
        for index, button in enumerate(self.verified_job_action_buttons):
            button.setObjectName('releaseResponsiveAction')
            button.setMinimumWidth(0)
            button.setMaximumWidth(16777215)
            button.setMinimumHeight(44)
            button.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
            button.setToolTip(button.text())
            self.verified_job_action_grid.addWidget(button, index // 2, index % 2)
        self.verified_job_action_grid.setColumnStretch(0, 1)
        self.verified_job_action_grid.setColumnStretch(1, 1)
        self._verified_job_columns = 2
        layout.addLayout(self.verified_job_action_grid)
        note = QLabel('ⓘ  Taslak hazırlığı ile herkese açık yayın ayrı işlemlerdir. Yayın yalnızca açık son onayla yapılır.')
        note.setWordWrap(True)
        note.setObjectName('releaseChooserSubtitle')
        layout.addWidget(note)
        layout.addStretch(1)
        return panel

    def _load_previous_jobs(self):
        # No automatic selection: the user must explicitly adopt a job.
        from release_center_jobs import list_managed_jobs
        app = self.app_combo.currentData()
        self.previous_job_combo.clear()
        self.previous_job_combo.addItem('İş seçin…', '')
        if not app:
            self.previous_job_status.setText('Önce bir uygulama seçin.')
            return
        jobs = list_managed_jobs(Path(__file__).parent / 'Jobs', app)
        for item in jobs:
            self.previous_job_combo.addItem(
                f"{item['version']} · {item['stage']} · {Path(item['path']).name}",
                item['path'])
        self.previous_job_status.setText(
            f'{len(jobs)} yönetilen iş bulundu. Devam etmek için bir işi açıkça seçin. '
            'Gerekli test, imza ve bütünlük kanıtları yayın öncesinde yeniden doğrulanacak.')

    def _adopt_previous_job(self):
        from release_session_bridge import adopt_job
        candidate = self.previous_job_combo.currentData()
        app = self.app_combo.currentData()
        if not candidate or not app:
            QMessageBox.warning(self, 'İş seçimi', 'Önce bir yönetilen işi seçin.')
            return
        if getattr(self.host, 'thread', None) is not None:
            QMessageBox.warning(self, 'Devam eden işlem', 'Aktif işlem bitmeden başka bir işe geçilemez.')
            return
        if self.host.current_app() != app:
            QMessageBox.warning(self, 'Uygulama seçimi uyuşmuyor',
                                'Önce ana paketleme ekranından aynı uygulamayı seçin.')
            return
        try:
            from common_job_workspace import validate
            validate(candidate, app=app, version=self.host.version.text().strip() or None)
            from managed_job_evidence import require_candidate
            require_candidate(candidate, app=app)
            session = adopt_job(self.host._release_session, candidate, app)
        except (ValueError, OSError, KeyError) as exc:
            QMessageBox.warning(self, 'İş doğrulaması başarısız', str(exc))
            return
        self.host._release_session = session
        if hasattr(self.host, 'recovery_panel'):
            self.host.recovery_panel.job.setText(session['job'])
        self.previous_job_status.setText('Yayın işi seçildi: ' + Path(session['job']).name +
            '. Yayın kontrolleri kanıtları yeniden doğrular; taslak veya yayın başlatılmadı.')

    def _run_existing_release_action(self, action):
        selected = self.app_combo.currentData()
        active = self.host.selected_application_id()
        if not selected or active != selected:
            QMessageBox.warning(self, 'Uygulama seçimi uyuşmuyor',
                                'Yayın işini hazırlayan aktif uygulama ile Yayın Merkezi seçimi aynı olmalı. '
                                'Önce paketleme ekranından doğru uygulamayı seçip yayın işini doğrulayın.')
            return
        callbacks = {
            'resume': self.host._sign_and_prepare_draft,
            'draft': self.host._create_release_draft,
            'verify': self.host._verify_release_draft,
            'publish': self.host._publish_release_job,
        }
        callbacks[action]()

    def _make_mapping_tab(self):
        panel = QWidget()
        layout = QVBoxLayout(panel)
        form = QFormLayout()
        self.default_repo = QComboBox()
        self.default_repo.setEditable(True)
        self.default_repo.setInsertPolicy(QComboBox.NoInsert)
        self.default_repo.lineEdit().setPlaceholderText('GitHub depolarından seç veya owner/repo yaz')
        form.addRow('Ortak Public Release deposu', self.default_repo)
        self.mapping_app = QComboBox()
        self.mapping_app.currentIndexChanged.connect(self._show_mapping)
        form.addRow('Uygulama', self.mapping_app)
        self.mapping_app.hide()
        form.labelForField(self.mapping_app).hide()
        self.mapping_repo = QComboBox()
        self.mapping_repo.setEditable(True)
        self.mapping_repo.setInsertPolicy(QComboBox.NoInsert)
        self.mapping_repo.lineEdit().setPlaceholderText('Boş: ortak depoyu kullan')
        form.addRow('Özel yayın deposu (isteğe bağlı)', self.mapping_repo)
        layout.addLayout(form)
        self.repository_status = QLabel('Bağlı GitHub hesabının depoları yükleniyor…')
        self.repository_status.setObjectName('subtitle')
        self.repository_status.setWordWrap(True)
        layout.addWidget(self.repository_status)
        refresh_repos = QPushButton('GitHub Depolarını Yenile')
        refresh_repos.clicked.connect(self._refresh_github_repositories)
        layout.addWidget(refresh_repos)
        self.refresh_repos_button = refresh_repos
        save = QPushButton('Depo Eşleştirmelerini Kaydet')
        save.clicked.connect(self._save_mapping)
        layout.addWidget(save)
        note = QLabel('Yalnızca yerel depo eşleştirmesini kaydeder. GitHub deposu oluşturmaz, '
                      'kaynak kodu göndermez, mevcut sürümleri değiştirmez. '
                      'Yayının gerçek hedefi ayrıca doğrulanır.')
        note.setObjectName('subtitle')
        note.setWordWrap(True)
        layout.addWidget(note)
        layout.addStretch(1)
        return panel

    def refresh(self):
        repo_map = repositories()
        entries = sorted(repo_map)
        for combo in (self.app_combo, self.mapping_app, self.versions_app):
            previous = combo.currentData()
            combo.blockSignals(True)
            combo.clear()
            for key in entries:
                combo.addItem(key, key)
            if previous in entries:
                combo.setCurrentIndex(entries.index(previous))
            combo.blockSignals(False)
        data = configured_mapping(self.config_path)
        self.default_repo.setEditText(data['default_public_repository'])
        self._show_target()
        self._show_mapping()
        self.sync_application(self.host.selected_application_id())
        self._sync_home_application()

    def sync_application(self, app):
        """All release views use the shared header; invalidate stale local context."""
        changed = app != self._selected_context
        self._selected_context = app
        for combo in (self.app_combo, self.mapping_app, self.versions_app):
            combo.blockSignals(True)
            combo.setCurrentIndex(combo.findData(app) if app else -1)
            combo.blockSignals(False)
        self.application_context.setText('Seçili uygulama: ' + self.host.app_choice.currentText() if app else
            'Başlangıç ekranından bir uygulama seçin.')
        repo = repositories().get(app, '') if app else ''
        self.source_target.setText('Hedef özel GitHub deposu: ' + (repo or 'Seçilmedi'))
        if getattr(self, '_private_repo_check_result', None) != (app, repo):
            self._private_repo_check_result = None
            self.source_repo_verification_status.setText('Henüz doğrulanmadı' if repo else
                                                        'Önce kayıtlı uygulama ve depo seçin.')
        self._sync_source_application_selector()
        self.source_repo_verify_button.setEnabled(
            self._private_repo_check_worker is None and self.host.thread is None)
        if changed:
            self.source_folder.clear()
            self._version_selection_changed()
            self.previous_job_combo.clear()
            self.previous_job_combo.addItem('İş seçin…', '')
            self.previous_job_status.setText('Seçili uygulamanın işlerini yeniden listeleyin.')
        self._show_target()
        self._show_mapping()
        self._sync_home_application()

    def _refresh_github_repositories(self, *, after_login=False):
        """Read-only GitHub repository discovery outside the GUI thread."""
        if self._repository_worker is not None:
            if after_login:
                self._repository_refresh_pending = True
            return
        self.repository_status.setText('GitHub depoları alınıyor…')
        self.refresh_repos_button.setEnabled(False)
        worker = RepositoryListWorker(self)
        self._repository_worker = worker
        worker.completed.connect(self._repositories_loaded)
        worker.finished.connect(self._repository_worker_finished)
        worker.start()

    def _repository_worker_finished(self):
        self._repository_worker = None
        self.refresh_repos_button.setEnabled(True)
        if getattr(self, '_repository_refresh_pending', False):
            self._repository_refresh_pending = False
            self._refresh_github_repositories()

    def _source_selected(self):
        self._confirmed_preview = None
        self._registered_source = None
        self.register_source_button.setEnabled(False)
        self.package_registered_button.setEnabled(False)
        repository = self.source_repo.currentData()
        if not repository:
            self.source_identity.clear()
            return
        self._preview_pending = repository
        self._start_next_preview()

    def _start_next_preview(self):
        if self._preview_worker is not None or not self._preview_pending:
            return
        repository = self._preview_pending
        self._preview_pending = None
        self._preview_repository = repository
        self.source_identity.setPlainText('GitHub proje bilgileri okunuyor…')
        worker = RepositoryPreviewWorker(repository, self)
        self._preview_worker = worker
        worker.completed.connect(self._preview_loaded)
        worker.finished.connect(self._preview_finished)
        worker.start()

    def _preview_loaded(self, data, error):
        # A stale result must never overwrite the newly selected repository.
        if self.source_repo.currentData() != self._preview_repository:
            return
        if error:
            self._confirmed_preview = None
            self.source_identity.setPlainText('Proje bilgileri alınamadı: ' + error)
            return
        self._confirmed_preview = dict(data)
        self.register_source_button.setEnabled(True)
        labels = (('Uygulama adı', 'name'), ('Sürüm', 'version'),
                  ('Teknoloji', 'technology'), ('Yayıncı', 'publisher'),
                  ('Simge', 'icon'), ('Güncelleme kimliği', 'app_id'),
                  ('Kaynak commit', 'commit_sha'))
        self.source_identity.setPlainText('\n'.join(
            f'{label}: {data.get(key) or "Belirlenemedi"}' for label, key in labels))

    def _preview_finished(self):
        self._preview_worker = None
        self._start_next_preview()

    def _repositories_loaded(self, repositories, error):
        if error:
            self.repository_status.setText('Depolar alınamadı: ' + error)
            return
        self._available_repositories = list(repositories)
        old_source = self.source_repo.currentData()
        self.source_repo.blockSignals(True)
        self.source_repo.clear()
        self.source_repo.addItem('GitHub deposu seçin…', '')
        for item in repositories:
            from app_badges import make_app_icon
            repository = item['repository']
            label = repository + (' · Özel' if item.get('private') else ' · Herkese açık')
            self.source_repo.addItem(make_app_icon(item['name'], repository), label, repository)
        chosen = self.source_repo.findData(old_source)
        self.source_repo.setCurrentIndex(chosen if chosen >= 0 else 0)
        self.source_repo.blockSignals(False)
        if old_source and chosen < 0:
            self._confirmed_preview = None
            self.register_source_button.setEnabled(False)
            self.package_registered_button.setEnabled(False)
            self.source_identity.clear()
        self._sync_home_application()
        public = [r for r in repositories if not r.get('private')]
        # Never silently substitute a different repository for a saved mapping.
        for combo, available in ((self.default_repo, public), (self.mapping_repo, public)):
            previous = combo.currentText()
            combo.blockSignals(True)
            combo.clear()
            if combo is self.mapping_repo:
                combo.addItem('')
            for repo in available:
                combo.addItem(repo['repository'], repo['repository'])
            combo.setEditText(previous)
            combo.blockSignals(False)
        self.repository_status.setText(
            f'{len(repositories)} erişilebilir depo bulundu; {len(public)} herkese açık yayın deposu listelendi. '
            'Özel depolar kaynak seçiminde kullanılabilir, herkese açık yayın hedefi olarak önerilmez.')

    def _show_target(self):
        app = self.app_combo.currentData()
        if not app:
            self.target_label.setText('Yayın hedefini görmek için üstteki listeden bir uygulama seçin.')
            return
        try:
            target = target_for(self.config_path, app, repositories().get(app))
            self.target_label.setText(f'Planlanan yayın deposu: {target}\nUygulama etiketi uygulamaya özel olacaktır.')
        except ValueError as exc:
            self.target_label.setText('Yayın hedefi hatalı: ' + str(exc))

    def _show_mapping(self):
        app = self.mapping_app.currentData()
        if app:
            data = configured_mapping(self.config_path)
            self.mapping_repo.setEditText(data['applications'].get(app, ''))

    def _save_mapping(self):
        app = self.mapping_app.currentData()
        try:
            default = validate_repository(self.default_repo.currentText().strip())
            repository = self.mapping_repo.currentText().strip() or None
            save_mapping(self.config_path, default=default, app=app, repository=repository,
                         source_repository=repositories().get(app))
        except (ValueError, OSError) as exc:
            QMessageBox.warning(self, 'Depo ayarı kaydedilemedi', str(exc))
            return
        self._show_target()
        QMessageBox.information(self, 'Depo ayarı', 'Yerel yayın deposu eşleştirmesi kaydedildi. Yayın yetkisi verilmedi.')

    def _register_preview(self):
        """Registration requires explicit confirmation and never starts publishing."""
        repo = self.source_repo.currentData()
        preview = self._confirmed_preview
        if not repo or not preview or preview.get('repository', '').casefold() != repo.casefold():
            QMessageBox.warning(self, 'Kaynak doğrulaması', 'Geçerli bir GitHub kaynak önizlemesi seçin.')
            return
        from release_center_registration import registration_candidate, register_preview
        try:
            candidate = registration_candidate(preview, repo)
            answer = QMessageBox.question(
                self, 'Uygulama kaydı',
                f"{candidate['name']}\nKaynak: {repo}\nCommit: {preview['commit_sha'][:12]}\n\n"
                'Uygulama yerel Projelerim listesine kaydedilsin mi? '
                'Bu işlem kod çalıştırmaz veya GitHub yayını oluşturmaz.',
                QMessageBox.Yes | QMessageBox.No, QMessageBox.No)
            if answer != QMessageBox.Yes:
                return
            path = Path(__file__).parent / 'local-state' / 'projects.json'
            result = register_preview(path, preview, repo)
            self._registered_source = result
            self.package_registered_button.setEnabled(True)
            if result['created'] and hasattr(self.host, 'recovery_panel'):
                self.host.recovery_panel.refresh()
            self.refresh()
            QMessageBox.information(self, 'Uygulama profili',
                                    'Proje kaydedildi.' if result['created']
                                    else 'Bu GitHub deposu zaten kayıtlı. Mevcut profil kullanılacak.')
        except (ValueError, OSError) as exc:
            QMessageBox.warning(self, 'Uygulama kaydı', str(exc))

    def _package_registered_source(self):
        """Navigate to the existing packaging preview, not an automatic execution."""
        result = getattr(self, '_registered_source', None)
        repo = self.source_repo.currentData()
        if not result or not repo or repo.casefold() != result['repository'].casefold():
            QMessageBox.warning(self, 'Kaynak seçimi', 'Önce seçili kaynağı uygulama olarak kaydedin.')
            return
        if getattr(self.host, 'thread', None) is not None:
            QMessageBox.warning(self, 'Devam eden işlem', 'Mevcut işlem bitmeden paketlemeye geçilemez.')
            return
        # Align the selected application with the registered source; the packaging
        # form must not silently inherit an unrelated application's profile.
        self.host._load_project_choices()
        catalog = self.host._load_project_choices.__globals__
        CATEGORIES, APPLICATIONS = catalog['CATEGORIES'], catalog['APPLICATIONS']
        for category, apps in CATEGORIES.items():
            if result['app'] in apps.values():
                self.host.category_choice.setCurrentText(category)
                self.host._changed_category(category)
                break
        for title, app_id in APPLICATIONS.items():
            if app_id == result['app']:
                self.host.app_choice.setCurrentText(title)
                break
        if APPLICATIONS.get(self.host.app_choice.currentText()) != result['app']:
            QMessageBox.warning(self, 'Proje seçimi', 'Kaynak uygulama seçimi doğrulanamadı.')
            return
        self.host._project_package_source_pending = repo
        self.host._open_generic_package()

    def _choose_artifact(self):
        filename, _ = QFileDialog.getOpenFileName(self, 'Hazır paketi seç', '',
                                                   'Windows paketleri (*.exe *.msi);;Tüm dosyalar (*)')
        if filename:
            self.artifact_path.setText(filename)
            self._artifact_active_path = None
            self.inspection.clear()
            self._artifact_result = None
            self.verify_artifact_button.setEnabled(False)
            self.artifact_step_label.setText('Dosya seçildi · Güvenli ön inceleme bekleniyor.')
            self.artifact_step_label.show()
            self._set_artifact_active_step(1)

    def _inspect_artifact(self):
        path = Path(self.artifact_path.text())
        if path.suffix.lower() not in ('.exe', '.msi') or not path.is_file() or path.is_symlink():
            QMessageBox.warning(self, 'Dosya geçersiz', 'Var olan, normal bir EXE veya MSI dosyası seçin.')
            return
        if self._artifact_worker is not None:
            self.inspection.setPlainText('Dosya incelemesi devam ediyor…')
            return
        self._artifact_result = None
        self.verify_artifact_button.setEnabled(False)
        self._artifact_active_path = str(path)
        self.review_artifact_button.setEnabled(False)
        self.review_artifact_button.setText('İnceleniyor…')
        self._set_artifact_active_step(2)
        self.inspection.setPlainText('Dosya güvenli biçimde okunuyor… %0\nBu adım henüz test, kurulum veya imza doğrulaması değildir.')
        worker = ArtifactInspectionWorker(str(path), self)
        self._artifact_worker = worker
        worker.progress.connect(self._artifact_progress)
        worker.completed.connect(self._artifact_inspected)
        worker.finished.connect(self._artifact_inspection_finished)
        worker.start()

    def _artifact_progress(self, filename, percent):
        if filename == self._artifact_active_path:
            self.inspection.setPlainText(f'Dosya güvenli biçimde okunuyor… %{percent}\n'
                                         'Bu adım henüz test, kurulum veya imza doğrulaması değildir.')

    def _artifact_inspected(self, filename, result, error):
        if filename != self._artifact_active_path:
            return
        if error:
            self.inspection.setPlainText('Dosya incelemesi başarısız: ' + error)
            self.artifact_step_label.setText('Ön inceleme başarısız · Dosyayı kontrol edip yeniden deneyin.')
            self.artifact_step_label.show()
            self._set_artifact_active_step(2)
            return
        self._artifact_result = result
        is_setup = result['name'].lower().endswith('.exe')
        self.verify_artifact_button.setEnabled(is_setup)
        self.artifact_step_label.setText('Ön inceleme tamamlandı · Paket kanıtlarının doğrulanması gerekiyor.')
        self.artifact_step_label.show()
        self._set_artifact_active_step(3)
        self.inspection.setPlainText(f"Dosya: {result['name']}\nBoyut: {result['size']:,} bayt\n"
                                     f"SHA-256: {result['sha256']}\n"
                                     'Durum: Dosya bütünlüğü okundu. Test, kurulum ve imza kanıtı '
                                     'henüz doğrulanmadı; yayın engelli.\n'
                                     + ('Sonraki adım: Paket kanıtlarını doğrula ve yayına hazırlan.'
                                        if is_setup else 'MSI ön incelemesi tamamlandı. Yayın için Setup EXE seçin.'))

    def _artifact_inspection_finished(self):
        self._artifact_worker = None
        self.review_artifact_button.setEnabled(True)
        self.review_artifact_button.setText('Hazır Dosyayı İncele')

    def _open_existing_release_preparation(self):
        # Separate managed publisher flow; inspect_setup rechecks package receipt,
        # application identity and version before displaying any signing actions.
        path = self.artifact_path.text().strip()
        result = self._artifact_result
        if (not result or not path or Path(path).name != result.get('name')
                or not path.lower().endswith('.exe')):
            QMessageBox.warning(self, 'Setup incelemesi gerekli',
                                'Önce mevcut Setup EXE dosyasını inceleyin.')
            return
        if self.host.thread is not None:
            QMessageBox.warning(self, 'Devam eden işlem', 'Önce mevcut işlemi tamamlayın.')
            return
        self.host._release_preparation_context = {'artifact': path}
        self.host._open_release_preparation()

    def _verify_artifact_evidence(self):
        self._open_existing_release_preparation()
