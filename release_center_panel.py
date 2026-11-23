"""Release Center first milestone: navigation and safe configuration UI.

This page cannot silently publish. Existing signed/verified release job handlers
provide the only draft/publish pathways.
"""
from project_registry import registry_path
from action_layout import ActionGridLayout
from editor_form_standard import normalize_editor_form
from release_navigation_card import ReleaseNavigationCard
from expert_chooser_card import ExpertStageMark
from adaptive_content import scrollable_content
from pathlib import Path
from hashlib import sha256
import re
import subprocess
from PySide6.QtCore import QThread, Signal, Slot, Qt, QTimer, QEvent
from PySide6.QtWidgets import (QWidget, QVBoxLayout, QHBoxLayout, QLabel,
    QPushButton, QComboBox, QLineEdit, QTabWidget, QFormLayout,
    QFrame, QMessageBox, QFileDialog, QPlainTextEdit, QTableWidget, QTableWidgetItem,
    QSizePolicy, QGridLayout, QListView, QLayout,
    QAbstractItemView, QHeaderView)
from github_sync import repositories
from source_drop_widgets import AutomaticSourceDropField
from release_center_profiles import (configured_mapping, save_mapping,
                                     target_for, validate_repository)

PACKAGE_RELEASE_STEPS = (
    'Paket seçimi', 'Kimlik, boyut ve SHA-256', 'Ed25519 manifest ve imza',
    'GitHub deposu ve etiket', 'Taslak yayın', 'Taslak dosyaları',
    'Kullanıcı onayıyla yayın', 'Uzaktan yayın doğrulaması',
)
PACKAGE_WORKER_STEPS = {
    'universal-draft': (2, 4, 3, 5, 6),
    'universal-publish': (3, 7, 6, 7, 8),
}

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
    preliminary = Signal(object)

    def __init__(self, repository, parent=None):
        super().__init__(parent)
        self.repository = repository

    def run(self):
        from github_repository_preview import preview_repository
        try:
            self.completed.emit(preview_repository(
                self.repository, on_progress=self.preliminary.emit), '')
        except (ValueError, OSError, subprocess.SubprocessError) as exc:
            self.completed.emit({}, str(exc)[:300])
        except Exception:
            # Unexpected parser errors must not leave the UI waiting forever.
            self.completed.emit({}, 'GitHub proje önizlemesi beklenmeyen bir hatayla durdu.')


class SourcePRListWorker(QThread):
    """Fetch source PRs away from the GUI thread (no terminal windows)."""
    completed = Signal(str, str, object, str)

    def __init__(self, app, repo, parent=None):
        super().__init__(parent)
        self.app, self.repo = app, repo

    def run(self):
        from github_pr_management import list_source_prs
        try:
            records = list_source_prs(self.app)
            self.completed.emit(self.app, self.repo, records, '')
        except (ValueError, RuntimeError, OSError, subprocess.SubprocessError, TypeError):
            self.completed.emit(self.app, self.repo, [], 'PR listesi okunamadı; GitHub bağlantısını kontrol edin.')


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
    def _run_release_read(self, worker, title, *, show=True, cancellable=False):
        if show and self.host._begin_release_read(worker, title, cancellable=cancellable):
            worker.journal_error = 'Okuma işlemi sonuç üretmedi.'
            worker.completed.connect(self._release_read_result, Qt.ConnectionType.QueuedConnection)
            worker.finished.connect(self._release_read_finished, Qt.ConnectionType.QueuedConnection)
        worker.start()

    @Slot(object, str)
    @Slot(str, object, str)
    @Slot(str, str, object, str)
    def _release_read_result(self, *values):
        worker = self.sender()
        if worker is not None:
            worker.journal_error = values[-1]

    @Slot()
    def _release_read_finished(self):
        worker = self.sender()
        if worker is not None:
            self.host._end_release_read(worker, worker.journal_error)

    def __init__(self, host, config_path):
        super().__init__(host)
        self.host = host
        self.config_path = Path(config_path)
        self._repository_worker = None
        self._available_repositories = []
        self._preview_worker = None
        self._preview_pending = None
        self._preview_repository = ''
        self._preview_expired = False
        self._preview_timer = QTimer(self)
        self._preview_timer.setSingleShot(True)
        self._preview_timer.timeout.connect(self._preview_timed_out)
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
        self._source_pr_list_worker = None
        self._source_pr_records = {}
        self._source_pr_context = None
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
        self.source_pr_management_index = self.tabs.addTab(scrollable_content(self._make_pr_management_tab()), 'PR Yönetimi')
        self.tabs.currentChanged.connect(self._release_page_changed)
        self._install_return_navigation()
        self._install_release_responsive_viewports()
        self._normalize_release_forms()
        self._reflow_artifact_actions()
        self._reflow_source_actions()
        self._reflow_source_context()
        self.tabs.setCurrentIndex(self.home_tab_index)
        self.refresh()
        # Remote repository enumeration is explicitly user-triggered. Running
        # a potentially slow QThread on every window opening can delay close.
        # The refresh control still invokes _refresh_github_repositories().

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
        self._run_release_read(worker, 'Yerel kaynak kimliğini oku')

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
        registry = registry_path()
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
            from registered_project_sync import registered_repository
            raw = registered_repository(app, getattr(self.host, 'project_meta', {}), repositories())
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
        self.home_source_intelligence = QLabel('Kaynak tanıma: geçerli önizleme yok.')
        self.home_source_intelligence.setObjectName('releaseHomeIntelligenceSummary')
        self.home_source_intelligence.setTextFormat(Qt.PlainText)
        self.home_source_intelligence.setWordWrap(True)
        outer.addWidget(self.home_source_intelligence)
        self.component_choice = QComboBox()
        self.component_choice.setAccessibleName('Uygulama bileşeni')
        self.component_choice.setMinimumHeight(40)
        self.component_choice.currentIndexChanged.connect(self.host._select_source_component)
        self.component_choice.hide()
        outer.addWidget(self.component_choice)
        self.logo_choice = QComboBox()
        self.logo_choice.setAccessibleName('Uygulama simgesi')
        self.logo_choice.setMinimumHeight(40)
        self.logo_choice.currentIndexChanged.connect(self.host._select_source_logo)
        self.logo_choice.hide()
        outer.addWidget(self.logo_choice)
        grid = QGridLayout()
        grid.setHorizontalSpacing(12)
        grid.setVerticalSpacing(12)
        cards = (
            ('Uygulamalarım', 'Kayıtlı uygulamaları ve depo bağlantılarını yönet.', 'expert-config',
             lambda: self.host._navigation_activate_route('publish-projects')),
            ('Paket Yayını', 'Setup dosyasını ve yayın kanıtlarını incele.', 'expert-package',
             lambda: self._open_release_task(0)),
            ('Kaynak Gönderimi', 'Yerel kaynak değişikliklerini önizle ve taslak PR aç.', 'expert-source',
             lambda: self._open_release_task(6)),
            ('PR Yönetimi', 'Açık ve taslak PR’ları, CI durumunu ve işlemleri incele.', 'expert-build',
             lambda: self._open_release_task(self.source_pr_management_index)),
            ('Sürümler', 'Taslak ve yayımlanmış sürümleri incele.', 'expert-release',
             lambda: self._open_release_task(3)),
        )
        self.home_buttons = []
        for title, detail, icon, action in cards:
            card = self._navigation_card(title, detail, icon, featured=False)
            card.clicked.connect(lambda checked=False, callback=action: callback())
            self.home_buttons.append(card)
        grid.setColumnStretch(0, 1)
        grid.setColumnStretch(1, 1)
        self.home_grid = grid
        outer.addLayout(grid)
        self._reflow_home_cards(2 if self.width() >= 760 else 1)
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
        self._reflow_home_cards(columns)
        self._reflow_hub_card_grids()
        self._reflow_artifact_actions()
        self._reflow_home_selection()
        self._reflow_source_actions()
        self._reflow_source_context()

    def _reflow_source_context(self):
        # Keep repo confirmation and the six step labels usable at 800x600.
        if not hasattr(self, 'source_target_row'):
            return
        from PySide6.QtWidgets import QBoxLayout
        # The actual Release Center content is narrower than this widget by its
        # navigation sidebar, scroll frame and padding.
        narrow = self.width() < 880
        direction = (QBoxLayout.Direction.TopToBottom if narrow else
                     QBoxLayout.Direction.LeftToRight)
        if self.source_target_row.direction() != direction:
            self.source_target_row.setDirection(direction)
        for caption in getattr(self, 'source_flow_captions', ()):
            caption.setVisible(not narrow)
        for connector in getattr(self, 'source_flow_connectors', ()):
            connector.setMinimumWidth(2 if narrow else 0)
        self.source_repo_verification_status.setMinimumWidth(0)

    def _reflow_source_actions(self):
        """Show the three source actions in one balanced row when room permits.

        At narrow widths reflow rather than allowing the global 320px action
        standard or Qt minimum sizes to squeeze and overlap the labels.
        """
        if not hasattr(self, 'source_action_grid'):
            return
        width = max(0, self.width())
        columns = 3 if width >= 740 else (2 if width >= 520 else 1)
        if getattr(self, '_source_action_columns', None) == columns:
            return
        self._source_action_columns = columns
        for button in self.source_action_buttons:
            self.source_action_grid.removeWidget(button)
        for index, button in enumerate(self.source_action_buttons):
            self.source_action_grid.addWidget(button, index // columns, index % columns)
        for index in range(3):
            self.source_action_grid.setColumnStretch(index, 1 if index < columns else 0)
            self.source_action_grid.setColumnMinimumWidth(index, 0)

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
            QMessageBox.warning(self, 'Uygulama seçimi', 'Bu uygulama artık kayıtlı değil. Listeyi yenileyin.')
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
        # Cache identity includes all displayed names, icon paths and category.
        profiles = dict(getattr(self.host, 'project_meta', {}))
        selected_category = self.host.category_choice.currentText()
        fingerprint = (previous, selected_category, tuple(sorted(
            (identity, str(meta.get('name')), str(meta.get('kind')),
             str(meta.get('logo'))) for identity, meta in profiles.items())))
        if getattr(self, '_home_selector_signature', None) == fingerprint:
            return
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
        self._home_selector_signature = fingerprint
        summary = getattr(self, 'home_selection_summary', None)
        if summary is not None:
            selected = combo.currentText() if combo.currentData() else ''
            summary.setText(
                f'Seçili uygulama: {selected} · Yayın işlemleri son onay gerektirir.'
                if selected else 'Uygulama seçilmedi · Kaynaktan yayımlama için doğrudan kaynak da seçebilirsiniz.')

    def _install_return_navigation(self):
        """Give *every* task page an Expert-Mode-like heading and fixed back action."""
        titles = {
            0: ('Paket Yayını', 'Mevcut kurulum dosyasını incele ve yayın kanıtlarını doğrula.', 'expert-package'),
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
        titles[self.source_pr_management_index] = ('PR Yönetimi', 'Kayıtlı kaynak deposunun PR işlemlerini yönet.', 'expert-build')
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
            back = QPushButton('Geri')
            back.setObjectName('releaseReturnButton')
            from visual_identity import icon as navigation_icon
            back.setIcon(navigation_icon('back', '#cbd5e1' if dark else '#334155'))
            back.setFixedHeight(40)
            back.setMinimumWidth(0)
            back.setSizePolicy(QSizePolicy.Maximum, QSizePolicy.Fixed)
            back.clicked.connect(lambda checked=False, page=index: self._return_to_parent(page))
            horizontal.addWidget(back)
            home = QPushButton('Ana Sayfa')
            home.setObjectName('releaseReturnButton')
            home.setFixedHeight(44)
            home.clicked.connect(self.host._open_dashboard)
            horizontal.addWidget(home)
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
        if index in (3, 4, 5):
            self.versions_filter.setCurrentIndex(index - 3)
            app = self.versions_app.currentData()
            if self._version_worker is None and app and (self._version_app != app or not self._version_records):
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

    def refresh_source_intelligence(self, *, force=False):
        """Display only the currently selected source's fresh preview.

        No GitHub request, build, signing, or publication is performed here.
        """
        if not hasattr(self, 'home_source_intelligence'):
            return
        # Source analysis is expensive and must not rerun on every navigation.
        # The selected source, component, commit, app and metadata fingerprint
        # form the in-memory cache identity. Explicit refresh bypasses cache.
        context = (self.host._expert_profile_context()
                   if hasattr(self.host, '_expert_profile_context') else ())
        meta = getattr(self.host, 'project_meta', {}).get(
            self.host.selected_application_id(), {})
        signature = (self.host.selected_application_id(), context,
                     getattr(self.host, '_expert_source_commit', ''),
                     repr(sorted(meta.items())))
        if not force and getattr(self, '_source_preview_signature', None) == signature:
            return
        if hasattr(self.host, '_refresh_source_component_controls'):
            self.host._refresh_source_component_controls()
        from source_intelligence_summary import shared_evidence_summary
        information = self.host.current_source_information()
        self.home_source_intelligence.setText(shared_evidence_summary(information))
        from source_intelligence_summary import shared_group_details
        from source_preparation_hints import preparation_hint_text
        from source_preparation_audit import preparation_audit_text
        self.home_source_intelligence.setToolTip(shared_group_details(information) + "\n\n" + preparation_hint_text(information) + "\n\n" + preparation_audit_text(information))
        self._source_preview_signature = signature

    def show_home(self):
        self.refresh_source_intelligence()
        self._release_return_stack.clear()
        self.tabs.setCurrentIndex(self.home_tab_index)

    def _open_release_task(self, target):
        # A queued Release Center entrance refresh may otherwise reset a nested
        # task back to Start after the user has already navigated into it.
        # Cancel only that deferred refresh, not the selected page or back stack.
        if target != self.home_tab_index:
            self.host._release_center_navigation_token = None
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
        self.versions_app.setMinimumHeight(44)
        self.versions_app.setAccessibleName('Sürümleri listelenecek uygulama')
        self._version_app_choices = [self.versions_app]
        self.versions_app.currentIndexChanged.connect(self._select_version_application)
        layout.addWidget(self.versions_app)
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
        sections = QHBoxLayout()
        for label, mode in (('Taslaklar', 1), ('Yayımlanmış', 2)):
            button = QPushButton(label)
            button.setFixedSize(144, 44)
            button.clicked.connect(lambda checked=False, target=mode: self._open_release_task(3 + target))
            sections.addWidget(button)
        sections.addStretch(1)
        layout.addLayout(sections)
        layout.addWidget(QLabel('Sürüm Ayrıntıları'))
        self.version_details = QPlainTextEdit()
        self.version_details.setReadOnly(True)
        self.version_details.setMaximumHeight(150)
        self.version_details.setPlaceholderText('Ayrıntıları görmek için bir sürüm satırı seçin.')
        self.versions_table.currentCellChanged.connect(self._show_version_details)
        layout.addWidget(self.version_details)
        self._version_views = {0: {'table': self.versions_table, 'status': self.versions_status, 'refresh': self.versions_refresh}}
        return panel

    def _show_version_details(self, row, _column, _old_row, _old_column):
        if not 0 <= row < len(self._version_records):
            self.version_details.clear()
            return
        record = self._version_records[row]
        app = self.versions_app.currentData()
        meta = getattr(self.host, 'project_meta', {}).get(app, {})
        project = meta.get('name') or self.versions_app.currentText() or 'Belirlenemedi'
        status = 'Taslak' if record['draft'] else 'Ön sürüm' if record['prerelease'] else 'Yayımlandı'
        date = record.get('published_at')
        lines = [f"{project} · {record['version']} · {status}", f"Etiket: {record['tag']}",
                 'Yayın tarihi: ' + (date if isinstance(date, str) and date else 'Belirlenemedi'),
                 'İmza: doğrulanmadı']
        for file in record.get('files', ()):
            size = file.get('size')
            size_text = f'{size} bayt' if type(size) is int and size >= 0 else 'Boyut bilinmiyor'
            digest = file.get('digest')
            digest_text = digest[7:] if isinstance(digest, str) and re.fullmatch(r'sha256:[0-9a-f]{64}', digest) else 'Belirlenemedi'
            lines.append(f"{file['name']} · {size_text} · SHA-256: {digest_text}")
        self.version_details.setPlainText('\n'.join(lines))

    def _select_version_application(self):
        self._versions_local_choice = True
        self._version_selection_changed()

    def _version_selection_changed(self):
        app = self.versions_app.currentData()
        for combo in self._version_app_choices[1:]:
            combo.blockSignals(True)
            combo.setCurrentIndex(max(0, combo.findData(app)))
            combo.blockSignals(False)
        self._version_records = []
        self._version_app = None
        self._render_versions()
        for view in self._version_views.values():
            view['refresh'].setEnabled(bool(app) and self._version_worker is None)
        if self.tabs.currentIndex() in (3, 4, 5) and self.host.stage_stack.currentWidget() is self:
            self._load_versions()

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
        self._run_release_read(worker, 'GitHub sürüm kayıtlarını oku')

    def _versions_finished(self):
        previous_app = self._version_worker.app
        self._version_worker = None
        for view in self._version_views.values():
            view['refresh'].setEnabled(bool(self.versions_app.currentData()))
        self._draft_selection_changed()
        if self.versions_app.currentData() != previous_app:
            QTimer.singleShot(0, self, self._load_versions)

    def _versions_loaded(self, app, records, error):
        if self.versions_app.currentData() != app:
            return
        self._version_app = app
        self._version_records = list(records) if not error else []
        self._render_versions()
        # _render_versions reports the *visible* count for each filtered page.
        # Replacing it with the unfiltered total makes the Published page claim
        # "1 found" even when that one record is actually a draft.
        if error:
            for view in self._version_views.values():
                view['status'].setText('Sürümler alınamadı: ' + error)

    def _make_filtered_versions_tab(self, mode):
        panel = QWidget()
        layout = QVBoxLayout(panel)
        title = 'Taslak yayınlar' if mode == 1 else 'Yayımlanmış sürümler'
        layout.setContentsMargins(16, 12, 16, 16)
        layout.setSpacing(12)
        layout.addWidget(self._release_section(title,
            'Henüz yayımlanmamış GitHub taslakları.' if mode == 1 else
            'GitHub’da yayımlanmış sürümler; taslaklar bu listede gösterilmez.'))
        app_choice = QComboBox()
        app_choice.setMinimumHeight(44)
        app_choice.setAccessibleName('Sürümleri listelenecek uygulama')
        app_choice.currentIndexChanged.connect(self.versions_app.setCurrentIndex)
        self._version_app_choices.append(app_choice)
        layout.addWidget(app_choice)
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
        details = QPlainTextEdit()
        details.setReadOnly(True)
        details.setMaximumHeight(135)
        details.setPlaceholderText('Bir sürüm seçerek GitHub kaydı ve dosya ayrıntılarını görün.')
        view = {'table': table, 'status': status, 'refresh': refresh, 'details': details}
        table.itemSelectionChanged.connect(lambda selected_mode=mode: self._show_filtered_version_details(selected_mode))
        if mode == 1:
            actions = QHBoxLayout()
            actions.setSpacing(8)
            verify = QPushButton('Seçili Taslağı Doğrula…')
            publish = QPushButton('Seçili Taslaktan Yayına Devam Et…')
            for button in (verify, publish):
                button.setMinimumHeight(44)
                button.setEnabled(False)
                button.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
                actions.addWidget(button)
            verify.clicked.connect(lambda: self._resume_selected_draft('verify'))
            publish.clicked.connect(lambda: self._resume_selected_draft('publish'))
            table.itemSelectionChanged.connect(self._draft_selection_changed)
            view['verify'] = verify
            view['publish'] = publish
            layout.addLayout(actions)
            warning = QLabel('GitHub kaydı tek başına yayın kanıtı değildir. '
                             'Devam etmek için aynı sürüme ait yerel, imzalı yayın işi ve açık yayın onayı gerekir.')
            warning.setObjectName('releaseChooserSubtitle')
            warning.setWordWrap(True)
            layout.addWidget(warning)
        layout.addWidget(details)
        self._version_views[mode] = view
        return panel

    def _show_filtered_version_details(self, mode):
        view = self._version_views.get(mode)
        if view is None:
            return
        from release_center_version_views import filtered_versions
        table = view['table']
        row = table.currentRow()
        records = filtered_versions(self._version_records, mode)
        if row < 0 or row >= len(records):
            view['details'].clear()
            return
        record = records[row]
        lines = [f"{record['version']} · {'Taslak' if record['draft'] else 'Yayımlandı'}",
                 'Depo: ' + str(record['repository']), 'Etiket: ' + str(record['tag']),
                 'GitHub kayıt numarası: ' + str(record['id']),
                 'Dosyalar: ' + str(record['assets']),
                 'İmza ve bütünlük: yerel kanıtlarla yeniden doğrulanmalı']
        for item in record.get('files', ()):
            lines.append('• ' + item['name'])
        view['details'].setPlainText('\n'.join(lines))

    def _selected_draft_record(self):
        view = self._version_views.get(1)
        if not view or self._version_app != self.versions_app.currentData():
            return None
        row = view['table'].currentRow()
        drafts = [record for record in self._version_records if record['draft']]
        return drafts[row] if 0 <= row < len(drafts) else None

    def _draft_selection_changed(self):
        chosen = self._selected_draft_record()
        view = self._version_views.get(1)
        if view:
            for key in ('verify', 'publish'):
                view[key].setEnabled(chosen is not None and
                    self._version_worker is None and
                    getattr(self.host, 'thread', None) is None)

    def _resume_selected_draft(self, operation):
        """Bind a GitHub draft to its exact owned local job; never publish from list metadata."""
        record = self._selected_draft_record()
        app = self.versions_app.currentData()
        if not record or not app or not record['draft']:
            QMessageBox.warning(self, 'Taslak seçimi', 'Önce bir GitHub taslağı seçin.')
            return
        if getattr(self.host, 'thread', None) is not None:
            QMessageBox.warning(self, 'Devam eden işlem', 'Aktif işlem tamamlanmadan yayın başlatılamaz.')
            return
        if self.host.selected_application_id() != app or self.host.current_app() != app:
            QMessageBox.warning(self, 'Uygulama uyuşmuyor',
                'Önce ana ekranda taslağın ait olduğu uygulamayı seçin.')
            return
        if self.host.version.text().strip() != record['version']:
            QMessageBox.warning(self, 'Sürüm uyuşmuyor',
                f'Ana ekrandaki sürümün {record["version"]} olması gerekir. '
                'Taslak sürümüne geçin; yeniden derleme yapmanız gerekmez.')
            return
        try:
            from release_center_jobs import list_managed_jobs
            from common_job_workspace import state
            from managed_job_evidence import require_candidate
            from release_draft_recovery import matching_jobs
            directory = Path(__file__).resolve().parent / 'Jobs'
            jobs = list_managed_jobs(directory, app)
            matches = matching_jobs(jobs, record, state)
        except (ValueError, OSError, KeyError, TypeError) as exc:
            QMessageBox.warning(self, 'Taslak kanıtları', str(exc))
            return
        if not matches:
            QMessageBox.warning(self, 'Yerel yayın işi bulunamadı',
                f'{record["version"]} taslağı GitHub üzerinde mevcut; ancak bu taslağa ait '
                'doğrulanabilir yerel yayın işi bulunamadı. Taslağı silmeyin. '
                'Orijinal Jobs/job-… klasörünü geri yükleyip tekrar deneyin. '
                'Yalnızca GitHub dosya listesiyle doğrudan yayın yapılamaz.')
            return
        if len(matches) != 1:
            QMessageBox.warning(self, 'Birden fazla yayın işi',
                'Taslağa uyan birden fazla yerel iş bulundu. Doğrulanmış İşler ekranından '
                'doğru işi açıkça seçin; otomatik seçim yapılmadı.')
            return
        candidate = matches[0]
        try:
            require_candidate(candidate, app=app)
            from release_session_bridge import adopt_job
            new_session = adopt_job(self.host._release_session, candidate, app)
        except (ValueError, OSError, KeyError, TypeError) as exc:
            QMessageBox.warning(self, 'Yayın kanıtları geçersiz', str(exc))
            return
        message = (f'{record["repository"]} / {record["tag"]}\n'
                   f'Yerel yayın işi: {Path(candidate).name}\n\n'
                   'İşin imzası ve GitHub dosyalarının bütünlüğü yeniden doğrulanacak. '
                   'Bu işlem kendiliğinden herkese açık yayın yapmaz. Devam edilsin mi?')
        if QMessageBox.question(self, 'Mevcut taslaktan devam et', message,
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No) != QMessageBox.StandardButton.Yes:
            return
        self.host._release_session = new_session
        if hasattr(self.host, 'recovery_panel') and hasattr(self.host.recovery_panel, 'job'):
            self.host.recovery_panel.job.setText(str(candidate))
        if operation == 'verify':
            self.host._verify_release_draft()
        else:
            # The existing publish handler independently rechecks the draft,
            # trusted key, Windows evidence and *typed* target-bound approval.
            self.host._publish_release_job()

    def _render_versions(self):
        if not hasattr(self, '_version_views'):
            return
        labels = {0: 'Tüm sürümler', 1: 'Taslaklar', 2: 'Yayımlanmış sürümler'}
        from release_center_version_views import filtered_versions, version_count_label
        for mode, view in self._version_views.items():
            records = filtered_versions(self._version_records, mode)
            table = view['table']
            table.clearSelection()
            table.setCurrentCell(-1, -1)
            if 'details' in view:
                view['details'].clear()
            table.setRowCount(len(records))
            for row, item in enumerate(records):
                status = 'Taslak' if item['draft'] else 'Ön sürüm' if item['prerelease'] else 'Yayımlandı'
                for col, value in enumerate((item['version'], status, item['assets'], item['repository'])):
                    table.setItem(row, col, QTableWidgetItem(str(value)))
            view['status'].setText(version_count_label(self._version_records, mode)
                if self._version_app else labels[mode] + ': uygulama seçip listeleyin.')
        self._draft_selection_changed()
        # Do not rebind self.versions_table/status/refresh to a filtered page.
        # They are the widgets for the unfiltered page and their signals remain
        # connected to that page's detail presenter. Each view has own widgets.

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
        # Same numbered-circle language as the approved EXE publishing page.
        # These markers indicate the current UI step, not successful PR publication.
        source_steps = QFrame(panel)
        source_steps.setObjectName('releaseArtifactStepsPanel')
        source_steps_row = QHBoxLayout(source_steps)
        source_steps_row.setContentsMargins(12, 10, 12, 10)
        source_steps_row.setSpacing(7)
        self.source_flow_dots = []
        self.source_flow_captions = []
        self.source_flow_connectors = []
        self._source_flow_verified = set()
        for number, caption in enumerate(('Kaynak seç', 'Depoyu doğrula',
                                          'Değişiklikleri incele', 'Taslak PR',
                                          'İncelemeye hazır yap', 'Birleştir'), 1):
            dot = QLabel(str(number))
            dot.setObjectName('releaseArtifactStepDot')
            dot.setProperty('activeStep', number == 1)
            dot.setAlignment(Qt.AlignCenter)
            dot.setFixedSize(32, 32)
            source_steps_row.addWidget(dot)
            description = QLabel(caption)
            description.setObjectName('releaseArtifactStepCaption')
            dot.setToolTip(caption)
            dot.setAccessibleName(f'{number}. {caption}')
            source_steps_row.addWidget(description)
            self.source_flow_captions.append(description)
            self.source_flow_dots.append(dot)
            if number != 6:
                line = QFrame()
                line.setObjectName('releaseArtifactStepConnector')
                line.setFixedHeight(1)
                source_steps_row.addWidget(line, 1)
                self.source_flow_connectors.append(line)
        layout.addWidget(source_steps)
        # Approved compact layout: source and target repository side by side.
        # No separate screen, no second set of selectors.
        source_target_row = QHBoxLayout()
        self.source_target_row = source_target_row
        source_target_row.setSpacing(10)
        source_card = QFrame(panel)
        source_card.setObjectName('releaseArtifactInspectionCard')
        source_card_layout = QVBoxLayout(source_card)
        source_card_layout.setContentsMargins(10, 8, 10, 10)
        source_card_layout.setSpacing(6)
        source_card_layout.addWidget(QLabel('Kaynak Seçimi'))
        self.source_folder = AutomaticSourceDropField()
        self.source_folder.setReadOnly(True)
        self.source_folder.sourceDropped.connect(self._accept_source_upload_path)
        self.source_folder.sourcePickerRequested.connect(self._choose_source_upload_path)
        self.source_folder.setFixedHeight(44)
        self.source_folder.setPlaceholderText('ZIP / RAR / 7z / klasör sürükleyin')
        source_folder_row = QHBoxLayout()
        source_folder_row.setSpacing(6)
        self.source_folder.setMinimumWidth(0)
        self.source_folder.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        source_folder_row.addWidget(self.source_folder, 1)
        self.source_folder_choose_button = QPushButton('Dosya seç…')
        self.source_folder_choose_button.setObjectName('releaseArtifactActionButton')
        # Keep the source drop/preview area wide; the picker is the compact action.
        # Exempt this button from the global 320px action-width standard.
        self.source_folder_choose_button.setProperty('skipButtonStandardization', True)
        self.source_folder_choose_button.setFixedSize(124, 44)
        self.source_folder_choose_button.setSizePolicy(QSizePolicy.Fixed, QSizePolicy.Fixed)
        self.source_folder_choose_button.clicked.connect(self._choose_source_upload_path)
        source_folder_row.addWidget(self.source_folder_choose_button, 0)
        source_card_layout.addLayout(source_folder_row)
        source_target_row.addWidget(source_card, 1)
        target_card = QFrame(panel)
        target_card.setObjectName('releaseArtifactInspectionCard')
        target_layout = QVBoxLayout(target_card)
        target_layout.setContentsMargins(10, 8, 10, 10)
        target_layout.setSpacing(6)
        target_layout.addWidget(QLabel('Hedef Özel Depo'))
        self.source_target = QLabel('Özel hedef GitHub deposu: Uygulama seçin.')
        self.source_target.setWordWrap(True)
        self.source_target.setObjectName('releaseSelectionSummary')
        target_layout.addWidget(self.source_target, 1)
        repo_verification = QHBoxLayout()
        repo_verification.setSpacing(6)
        self.source_repo_verification_status = QLabel('Henüz doğrulanmadı')
        self.source_repo_verification_status.setObjectName('releaseChooserSubtitle')
        self.source_repo_verification_status.setWordWrap(True)
        self.source_repo_verification_status.setMinimumWidth(0)
        self.source_repo_verification_status.setSizePolicy(
            QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        self.source_repo_verification_status.setAccessibleName('Hedef GitHub deposu doğrulama durumu')
        repo_verification.addWidget(self.source_repo_verification_status, 1)
        self.source_repo_verify_button = QPushButton('Doğrula')
        self.source_repo_verify_button.setObjectName('releaseArtifactActionButton')
        self.source_repo_verify_button.setMinimumHeight(44)
        self.source_repo_verify_button.setProperty('skipButtonStandardization', True)
        self.source_repo_verify_button.setFixedWidth(106)
        self.source_repo_verify_button.clicked.connect(self._verify_private_source_repository)
        repo_verification.addWidget(self.source_repo_verify_button)
        target_layout.addLayout(repo_verification)
        source_target_row.addWidget(target_card, 1)
        source_card.setMinimumWidth(0)
        target_card.setMinimumWidth(0)
        layout.addLayout(source_target_row)
        self.source_zip_mode = QComboBox()
        self.source_zip_mode.setAccessibleName('ZIP gönderim biçimi')
        self.source_zip_mode.addItem('ZIP’i aç ve kaynak dosyalarını gönder', 'zip-files')
        self.source_zip_mode.addItem('ZIP’i tek arşiv dosyası olarak gönder', 'zip-archive')
        self.source_zip_mode.hide()
        layout.addWidget(self.source_zip_mode)
        mode_label = QLabel('GitHub kaynak gönderme yöntemi')
        layout.addWidget(mode_label)
        self.source_upload_method = QComboBox()
        self.source_upload_method.setAccessibleName('Kaynak gönderme yöntemi')
        self.source_upload_method.addItem('Mevcut depoyu güncelle · eski dosyalar korunur', 'update')
        self.source_upload_method.addItem('Depoyu kaynakla eşitle · eski dosyalar için silme önizlemesi', 'sync')
        self.source_upload_method.setMinimumHeight(44)
        self.source_upload_method.currentIndexChanged.connect(lambda: self._set_source_active_step(2))
        layout.addWidget(self.source_upload_method)
        self.source_upload_note = QLabel(
            'Eşitleme: Kaynakta bulunmayan izlenen dosyaların silinmesi önerilir; '
            '.github, güven dosyaları ve depo ayarları korunur. '
            'Silme listesi önizlemeden sonra ayrıca onaylanır.')
        self.source_upload_note.setWordWrap(True)
        self.source_upload_note.setObjectName('releaseChooserSubtitle')
        layout.addWidget(self.source_upload_note)
        self.source_folder.textChanged.connect(lambda path: self.source_zip_mode.hide())
        self.source_zip_mode.currentIndexChanged.connect(lambda: self._set_source_active_step(2))
        layout.addWidget(self._source_instruction('Değişiklikleri incele ve onayla',
            'Test Merkezi sonucu bu gönderimde doğrulanmaz. Test yapılmamış kaynak da güvenlik kontrollerinden geçerek taslak PR olarak gönderilebilir. Ön inceleme ve açık kullanıcı onayı zorunludur.'))
        controls = QGridLayout()
        controls.setHorizontalSpacing(10)
        controls.setVerticalSpacing(8)
        download = QPushButton('Güncel kaynağı indir')
        download.clicked.connect(self._download_source)
        inspect = QPushButton('Değişiklikleri incele')
        inspect.clicked.connect(lambda: self._source_action(False))
        # Source PR is not gated by Test Merkezi evidence; secure source checks still run.
        upload = QPushButton('Taslak PR oluştur')
        upload.clicked.connect(lambda: self._source_action(True))
        self.source_action_buttons = (download, inspect, upload)
        for index, button in enumerate(self.source_action_buttons):
            button.setObjectName('releaseArtifactPrimaryButton' if button is inspect else 'releaseArtifactActionButton')
            # This is a three-column responsive row, not a 320px standard action.
            button.setProperty('skipButtonStandardization', True)
            button.setMinimumHeight(44)
            button.setMinimumWidth(0)
            button.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
            controls.addWidget(button, 0, index)
            controls.setColumnStretch(index, 1)
        self.source_action_grid = controls
        layout.addLayout(controls)
        # Source PR chain reuses the same GitHub listing/action implementation
        # as PR Management, including live merge gates and explicit approval.
        chain_heading = QLabel('PR Zinciri · Taslak → İncelemeye hazır → Ana depoya birleştir')
        chain_heading.setObjectName('releaseArtifactSectionHeading')
        layout.addWidget(chain_heading)
        chain_row = QHBoxLayout()
        chain_row.setSpacing(8)
        self.source_chain_pr = QComboBox()
        self.source_chain_pr.setAccessibleName('Kaynak Gönderimi için mevcut PR seçimi')
        self.source_chain_pr.setMinimumHeight(44)
        self.source_chain_pr.addItem('PR listesini yenileyin…', None)
        self.source_chain_pr.currentIndexChanged.connect(self._source_chain_pr_changed)
        chain_row.addWidget(self.source_chain_pr, 1)
        self.source_chain_refresh_button = QPushButton('PR listesini yenile')
        self.source_chain_refresh_button.setMinimumHeight(44)
        self.source_chain_refresh_button.clicked.connect(self._source_chain_refresh)
        chain_row.addWidget(self.source_chain_refresh_button)
        layout.addLayout(chain_row)
        chain_actions = QHBoxLayout()
        chain_actions.setSpacing(8)
        self.source_chain_ready_button = QPushButton('İncelemeye hazır yap')
        self.source_chain_ready_button.setMinimumHeight(44)
        self.source_chain_ready_button.clicked.connect(lambda: self._source_pr_action('ready', from_chain=True))
        self.source_chain_merge_button = QPushButton('Ana depoya birleştir')
        self.source_chain_merge_button.setMinimumHeight(44)
        self.source_chain_merge_button.clicked.connect(lambda: self._source_pr_action('merge', from_chain=True))
        for button in (self.source_chain_ready_button, self.source_chain_merge_button):
            button.setEnabled(False)
            chain_actions.addWidget(button, 1)
        layout.addLayout(chain_actions)
        self.source_chain_note = QLabel('Önce taslak PR oluşturun veya mevcut PR listesini yenileyin. '
            'Birleştirme öncesi GitHub durumu, commit ve CI yeniden denetlenir; açık onay istenir.')
        self.source_chain_note.setObjectName('releaseChooserSubtitle')
        self.source_chain_note.setWordWrap(True)
        layout.addWidget(self.source_chain_note)
        self.source_folder.textChanged.connect(self._source_chain_source_changed)
        self.source_plan_details = QPlainTextEdit()
        self.source_plan_details.setReadOnly(True)
        self.source_plan_details.setMinimumHeight(120)
        self.source_plan_details.setPlaceholderText('Eklenen, değişen ve silinecek dosyalar burada gösterilir.')
        layout.addWidget(self.source_plan_details)
        for signal in (self.source_folder.textChanged, self.source_app_choice.currentIndexChanged,
                       self.source_zip_mode.currentIndexChanged, self.source_upload_method.currentIndexChanged):
            signal.connect(self.source_plan_details.clear)
        note = QLabel('ⓘ  Kaynak gönderimi imzalı paket yayınlamaz. Taslak PR oluşturmadan önce hedefi ve değişiklikleri gözden geçirin.')
        note.setObjectName('releaseChooserSubtitle')
        note.setWordWrap(True)
        layout.addWidget(note)
        layout.addStretch(1)
        return panel

    def show_source_plan(self, plan):
        sections = (('added', 'Eklenecek dosyalar'), ('modified', 'Değiştirilecek dosyalar'),
                    ('deleted', 'Silinecek dosyalar'), ('workflow_changes', 'GitHub Actions workflow değişiklikleri (ayrı onay gerekli)'),
                    ('protected', 'Korunacak dosyalar'))
        self.source_plan_details.setPlainText('\n\n'.join(
            title + '\n' + ('\n'.join(plan.get(key, [])) or 'Yok') for key, title in sections))

    def _make_pr_management_tab(self):
        panel = QWidget()
        layout = QVBoxLayout(panel)
        layout.setSpacing(10)
        title = QLabel('GitHub PR Yönetimi')
        title.setObjectName('pageTitle')
        layout.addWidget(title)
        note = QLabel('Yalnızca seçili uygulamanın kayıtlı deposundaki PR’lar. '
            'Merge, kapatma ve kaynak dalı silme birbirinden ayrı onay ister. '
            'Bu işlemler paket yayımlamaz.')
        note.setWordWrap(True)
        layout.addWidget(note)
        self.source_pr_status = QLabel('PR listesi henüz yüklenmedi.')
        self.source_pr_status.setWordWrap(True)
        layout.addWidget(self.source_pr_status)
        self.source_pr_app = QComboBox()
        self.source_pr_app.setMinimumHeight(44)
        self.source_pr_app.setAccessibleName('PR deposu için uygulama seçin')
        self.source_pr_app.currentIndexChanged.connect(self._select_source_pr_application)
        layout.addWidget(self.source_pr_app)
        self.source_pr_combo = QComboBox()
        self.source_pr_combo.setMinimumHeight(44)
        self.source_pr_combo.addItem('Önce PR listesini yenileyin', None)
        self.source_pr_combo.currentIndexChanged.connect(self._source_pr_selected)
        layout.addWidget(self.source_pr_combo)
        self.source_pr_detail = QPlainTextEdit()
        self.source_pr_detail.setReadOnly(True)
        self.source_pr_detail.setMinimumHeight(125)
        self.source_pr_detail.setMaximumHeight(190)
        layout.addWidget(self.source_pr_detail)
        grid = QGridLayout()
        actions = [
            ('PR listesini yenile', self._source_pr_refresh),
            ('PR ve CI durumunu görüntüle', self._source_pr_check),
            ('Taslağı incelemeye hazır yap', lambda: self._source_pr_action('ready')),
            ('Ana depoya birleştir (Merge)', lambda: self._source_pr_action('merge')),
            ('PR’ı kapat', lambda: self._source_pr_action('close')),
            ('PR kaynak dalını sil', lambda: self._source_pr_action('delete-branch')),
        ]
        self.source_pr_buttons = []
        for i, (label, callback) in enumerate(actions):
            btn = QPushButton(label)
            btn.setMinimumHeight(44)
            btn.clicked.connect(callback)
            grid.addWidget(btn, i // 2, i % 2)
            self.source_pr_buttons.append(btn)
        layout.addLayout(grid)
        optional_tests = QHBoxLayout()
        self.source_pr_actions_link = QPushButton('GitHub Actions’ı aç (isteğe bağlı)')
        self.source_pr_actions_link.setMinimumHeight(38)
        self.source_pr_actions_link.clicked.connect(self._open_source_pr_actions)
        optional_tests.addWidget(self.source_pr_actions_link)
        test_center_button = QPushButton('Test Merkezi’ni aç (isteğe bağlı)')
        test_center_button.setMinimumHeight(38)
        test_center_button.clicked.connect(lambda: self.host._navigation_activate_route('tests-home'))
        optional_tests.addWidget(test_center_button)
        layout.addLayout(optional_tests)
        self.source_pr_action_note = QLabel(
            'İşlem başlatıldığında PackPilot’un ortak aşamalı işlem günlüğünde izlenir. '
            'GitHub bağlantısına göre bazı aşamalarda aktarım yüzdesi ölçülemeyebilir. '
            'Testler isteğe bağlıdır: GitHub Actions veya Test Merkezi üzerinden ayrı başlatılır. '
            'GitHub deposunda otomatik tetikleyiciler ya da zorunlu dal kontrolleri varsa '
            'bunlar depo ayarlarından ayrıca yönetilir.')
        self.source_pr_action_note.setWordWrap(True)
        layout.addWidget(self.source_pr_action_note)
        layout.addStretch(1)
        return panel

    def _open_source_pr_actions(self):
        # Opens only the user's verified repository Actions page. Opening does
        # not dispatch a workflow or make a remote mutation.
        app = self.source_pr_app.currentData()
        repo = repositories().get(app) if app else None
        if not isinstance(repo, str) or not re.fullmatch(r'[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+', repo):
            QMessageBox.warning(self, 'GitHub Actions', 'Önce kayıtlı bir GitHub uygulaması seçin.')
            return
        from PySide6.QtCore import QUrl
        from PySide6.QtGui import QDesktopServices
        if not QDesktopServices.openUrl(QUrl(f'https://github.com/{repo}/actions')):
            QMessageBox.warning(self, 'GitHub Actions', 'GitHub Actions sayfası açılamadı.')

    def _source_pr_refresh(self):
        if self._source_pr_list_worker is not None or self.host.thread is not None:
            return
        app = self.source_pr_app.currentData()
        from registered_project_sync import registered_repository
        repo = registered_repository(app, getattr(self.host, 'project_meta', {}), repositories()) if app else None
        if not repo:
            self.source_pr_status.setText('Önce yukarıdan kaynak deposu kayıtlı bir uygulama seçin.')
            return
        self._source_pr_application_changed()
        self.source_pr_status.setText('GitHub PR listesi okunuyor…')
        self.source_pr_buttons[0].setEnabled(False)
        worker = SourcePRListWorker(app, repo, self)
        self._source_pr_list_worker = worker
        worker.completed.connect(self._source_pr_loaded)
        worker.finished.connect(self._source_pr_finished)
        self._run_release_read(worker, 'GitHub PR listesini oku')

    def _source_pr_loaded(self, app, repo, records, error):
        from registered_project_sync import registered_repository
        if (self.source_pr_app.currentData() != app or
                registered_repository(app, getattr(self.host, 'project_meta', {}), repositories()) != repo):
            self.source_pr_status.setText('Uygulama/depo değişti; PR listesini yenileyin.')
            return
        self.source_pr_combo.blockSignals(True)
        previous = self.source_pr_combo.currentData()
        self.source_pr_combo.clear()
        self.source_pr_combo.addItem('PR seçin…', None)
        if error:
            self.source_pr_status.setText(error)
            self._source_pr_records = {}
            self._populate_source_chain_pr(app, repo, [])
        else:
            self._source_pr_records = {row['number']: row for row in records}
            self._source_pr_context = (app, repo)
            # Keep Source Sending's chain synchronized with PR Management.
            self._populate_source_chain_pr(app, repo, records)
            for row in records:
                label = ('Taslak' if row.get('isDraft') else row.get('state'))
                self.source_pr_combo.addItem(f"#{row['number']} · {label} · {row.get('title') or 'Başlıksız'}", row['number'])
            index = self.source_pr_combo.findData(previous)
            if index >= 0:
                self.source_pr_combo.setCurrentIndex(index)
            self.source_pr_status.setText(f'{repo} · {len(records)} PR listelendi. Son işlem için yeniden kontrol gerekir.')
        self.source_pr_combo.blockSignals(False)
        self._source_pr_selected()

    def _source_pr_finished(self):
        self._source_pr_list_worker = None
        self.source_pr_buttons[0].setEnabled(bool(self.source_pr_app.currentData()))

    def _source_pr_application_changed(self):
        self._source_pr_context = None
        self._source_pr_records.clear()
        self.source_pr_combo.clear()
        self.source_pr_combo.addItem('Önce PR listesini yenileyin', None)
        self.source_pr_detail.clear()
        selected = bool(self.source_pr_app.currentData())
        self.source_pr_status.setText('PR listesini yenileyin.' if selected else 'Önce bir uygulama seçin.')
        self.source_pr_buttons[0].setEnabled(selected and self._source_pr_list_worker is None)
        self._source_pr_selected()

    def _select_source_pr_application(self):
        self._pr_local_choice = True
        self._source_pr_application_changed()

    def _selected_source_pr(self):
        app = self.source_pr_app.currentData()
        if self._source_pr_context != (app, repositories().get(app)):
            return None
        return self._source_pr_records.get(self.source_pr_combo.currentData())

    def _source_pr_selected(self):
        record = self._selected_source_pr()
        for button in self.source_pr_buttons[1:]:
            button.setEnabled(bool(record))
        if not record:
            self.source_pr_detail.clear()
            return
        self.source_pr_detail.setPlainText(
            f"PR #{record['number']} · {record.get('title') or ''}\n"
            f"Durum: {record.get('state')} · Taslak: {'Evet' if record.get('isDraft') else 'Hayır'}\n"
            f"Dal: {record.get('headRefName')} → {record.get('baseRefName')}\n"
            f"Commit: {record.get('headRefOid')}\n"
            f"Adres: {record.get('url')}")

    def _source_pr_check(self):
        record = self._selected_source_pr()
        if not record or self.host.thread is not None:
            return
        import sys
        from pathlib import Path
        app, repo = self._source_pr_context
        self.host._launch([sys.executable, str(Path(__file__).resolve().parent / 'github_pr_gate.py'),
                           '--app', app, '--pr', str(record['number']), '--expected-repo', repo],
                          'GitHub PR ve CI durum kontrolü',
                          workflow_stages=['GitHub PR kaydını oku', 'Değişen dosyaları ve CI sonucunu göster'])

    def _populate_source_chain_pr(self, app, repo, records):
        if not hasattr(self, 'source_chain_pr'):
            return
        from registered_project_sync import registered_repository
        selected_app = self.source_app_choice.currentData()
        expected = registered_repository(selected_app, getattr(self.host, 'project_meta', {}), repositories()) if selected_app else None
        if (app, repo) != (selected_app, expected):
            return
        combo = self.source_chain_pr
        previous = combo.currentData()
        combo.blockSignals(True)
        combo.clear()
        combo.addItem('PR seçin…', None)
        for row in records:
            if row.get('state') == 'OPEN':
                label = 'Taslak' if row.get('isDraft') else 'İncelemeye hazır'
                combo.addItem(f"#{row['number']} · {label} · {row.get('title') or ''}", row['number'])
        idx = combo.findData(previous)
        if idx < 0 and combo.count() == 2:
            idx = 1
        combo.setCurrentIndex(idx if idx >= 0 else 0)
        combo.blockSignals(False)
        self._source_chain_pr_changed()

    def _source_chain_source_changed(self, _path):
        self._source_flow_verified = set()
        # Changing the upload input invalidates the PR selection displayed
        # for that specific source. Existing GitHub PRs are not modified.
        if not hasattr(self, 'source_chain_pr'):
            return
        self.source_chain_pr.clear()
        self.source_chain_pr.addItem('Kaynak değişti · PR listesini yenileyin', None)
        self._source_chain_pr_changed()
        self.source_chain_note.setText('Yeni kaynak seçildi. Önce değişiklikleri inceleyin; PR işlemlerinde güncel liste gerekir.')

    def _source_chain_refresh(self):
        # Reuse PR Management's asynchronous list worker (no second GitHub
        # request and no custom, weaker PR state reader).
        app = self.source_app_choice.currentData()
        if not app or not hasattr(self, 'source_pr_app'):
            return
        index = self.source_pr_app.findData(app)
        if index < 0:
            self.source_chain_note.setText('Uygulamanın PR deposu bulunamadı.')
            return
        if self.source_pr_app.currentIndex() != index:
            self.source_pr_app.setCurrentIndex(index)
        self._source_pr_refresh()
        self.source_chain_note.setText('Güncel PR listesi okunuyor. GitHub durumuna göre sonraki adımı seçin.')

    def _selected_chain_pr(self):
        if not hasattr(self, 'source_chain_pr'):
            return None
        app = self.source_app_choice.currentData()
        from registered_project_sync import registered_repository
        repo = registered_repository(app, getattr(self.host, 'project_meta', {}), repositories()) if app else None
        if not repo or self._source_pr_context != (app, repo):
            return None
        return self._source_pr_records.get(self.source_chain_pr.currentData())

    def _source_chain_pr_changed(self):
        if not hasattr(self, 'source_chain_ready_button'):
            return
        record = self._selected_chain_pr()
        available = bool(record) and self.host.thread is None
        self.source_chain_ready_button.setEnabled(available and bool(record.get('isDraft')))
        # Do not use a stale list isDraft flag to block the merge button:
        # the merge worker authoritatively rechecks current GitHub state.
        self.source_chain_merge_button.setEnabled(available)
        if record:
            self.source_chain_note.setText(
                f"PR #{record['number']} · {'Taslak' if record.get('isDraft') else 'İncelemeye hazır (liste anı)'} · "
                'GitHub kontrolü ve açık kullanıcı onayı olmadan birleştirilmez.')

    def _source_pr_action(self, action, *, from_chain=False):
        record = self._selected_chain_pr() if from_chain else self._selected_source_pr()
        if not record or self.host.thread is not None:
            return
        from github_pr_management import _repo, SHA
        import sys
        app, repo = self._source_pr_context
        if repo != _repo(app):
            return
        number = record['number']
        sha = record.get('headRefOid') or ''
        branch = record.get('headRefName') or ''
        if not SHA.fullmatch(sha) or record.get('baseRefName') != 'main':
            QMessageBox.warning(self, 'PR doğrulama', 'PR commit veya hedef dal bilgisi geçerli değil.')
            return
        if action in ('ready', 'close') and record.get('state') != 'OPEN':
            QMessageBox.warning(self, 'PR durumu', 'Bu işlem yalnızca açık PR için kullanılabilir.')
            return
        if action == 'ready' and not record.get('isDraft'):
            QMessageBox.warning(self, 'PR durumu', 'Seçilen PR zaten taslak değil.')
            return
        # PR lists are snapshots. A PR can be marked ready after the list was
        # fetched, so never reject a merge based on its stale isDraft flag.
        # github_pr_merge.py fetches live GitHub PR state, target and SHA; branch protection stays remote.
        if action == 'merge' and record.get('state') != 'OPEN':
            QMessageBox.warning(self, 'PR durumu', 'Merge için açık bir PR seçin ve durumunu yenileyin.')
            return
        if action == 'delete-branch' and record.get('state') not in ('CLOSED', 'MERGED'):
            QMessageBox.warning(self, 'PR durumu', 'Kaynak dalı yalnızca kapanmış veya birleştirilmiş PR için silinebilir.')
            return
        labels = {'ready': 'İncelemeye hazır yap', 'merge': 'ANA DEPOYA BİRLEŞTİR',
                  'close': 'PR’ı kapat', 'delete-branch': 'PR kaynak dalını SİL'}
        message = (f"Depo: {repo}\nPR #{number}: {record.get('title') or ''}\n"
                   f"Hedef: main\nCommit: {sha}\nKaynak dal: {branch}\n\n"
                   f"İşlem: {labels[action]}\n"
                   'Sunucudaki commit işlemden hemen önce yeniden denetlenecek. '
                   'Bu işlem GitHub Release yayımlamaz. Devam edilsin mi?')
        if QMessageBox.question(self, 'GitHub PR işlem onayı', message,
              QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
              QMessageBox.StandardButton.No) != QMessageBox.StandardButton.Yes:
            return
        root = Path(__file__).resolve().parent
        if action == 'merge':
            command = [sys.executable, str(root / 'github_pr_merge.py'),
                       '--app', app, '--pr', str(number), '--expected-sha', sha, '--expected-repo', repo]
        else:
            command = [sys.executable, str(root / 'github_pr_management.py'),
                       '--app', app, '--repo', repo, '--pr', str(number),
                       '--expected-sha', sha, '--action', action]
            if action == 'delete-branch':
                command += ['--expected-branch', branch]
        self.source_pr_status.setText('PR işlemi ortak işlem günlüğünde başlatılıyor; bitince listeyi yenileyin.')
        if from_chain:
            self.source_chain_note.setText('İşlem başlatıldı. Tamamlanınca PR listesini yenileyin; otomatik birleştirme yapılmaz.')
            self._set_source_active_step(5 if action == 'ready' else 6)
        self.host._launch(command, 'GitHub PR · ' + labels[action],
                          workflow_stages=['PR ve depoyu doğrula', 'Commit ve güvenlik koşullarını denetle',
                                           'Onaylanan işlemi GitHub’a gönder', 'GitHub sonucunu işle'])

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
        if hasattr(self, 'source_chain_pr'):
            self.source_chain_pr.clear()
            self.source_chain_pr.addItem('Kaynak değişti · PR listesini yenileyin', None)
            self._source_chain_pr_changed()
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
        from registered_project_sync import registered_repository
        repo = registered_repository(app, getattr(self.host, 'project_meta', {}), repositories()) if app else None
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
        self._run_release_read(worker, 'Özel GitHub deposunu doğrula')

    def _private_source_repository_checked(self, app, repo, result, error):
        # Ignore responses belonging to a previous app/depot selection.
        current_app = self.host.selected_application_id()
        from registered_project_sync import registered_repository
        if current_app != app or registered_repository(current_app, getattr(self.host, 'project_meta', {}), repositories()) != repo:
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
        self._source_flow_verified.add(2)
        self._set_source_active_step(2)

    def _private_source_repository_check_finished(self):
        self._private_repo_check_worker = None
        self.source_repo_verify_button.setEnabled(True)

    def observe_source_pr_worker_step(self, number, description):
        from source_pr_stage_feedback import source_pr_step_for_worker
        stage = source_pr_step_for_worker(
            number, uploading='taslak PR' in description and 'ön incelemesi' not in description)
        if stage is not None:
            self._set_source_active_step(stage)

    def source_pr_preview_verified(self):
        self._source_flow_verified.add(3)
        self._set_source_active_step(3)

    def source_pr_draft_verified(self):
        # A backend-reported confirmed draft is not the same as final publication.
        self._source_flow_verified.add(4)
        self._set_source_active_step(4)

    def _set_source_active_step(self, number):
        # Workflow labels must not imply that inspection or GitHub submission succeeded.
        for index, dot in enumerate(getattr(self, 'source_flow_dots', ()), 1):
            dot.setProperty('activeStep', index == number)
            dot.setProperty('verifiedStep', index in getattr(self, '_source_flow_verified', set()))
            dot.style().unpolish(dot)
            dot.style().polish(dot)
            dot.update()

    def _accept_source_upload_path(self, selected):
        """One validation gate for dialog selection, field click and drag/drop."""
        from archive_source import is_source_archive
        from local_source_prepare import _path_has_link_component
        try:
            path = Path(selected).expanduser().absolute()
            if not path.exists() or _path_has_link_component(path):
                raise ValueError('Kaynak bulunamadı veya bağlantılı bir yol içeriyor.')
            if not (path.is_dir() or is_source_archive(path)):
                raise ValueError('Yalnızca klasör veya ZIP/RAR/7z arşivi kabul edilir.')
        except (ValueError, OSError) as exc:
            QMessageBox.warning(self, 'Geçersiz kaynak', str(exc))
            return False
        self.source_folder.setText(str(path))
        self._source_flow_verified.add(1)
        self._set_source_active_step(2)
        # Local file selection is a genuine validation event, unlike an
        # unverified repo/PR action. Show it immediately in the common journal.
        recorder = getattr(self.host, '_record_source_pr_selection', None)
        if callable(recorder):
            recorder()
        return True

    def _choose_source_upload_path(self):
        """Choose a file or the selected/current directory in the same dialog."""
        from PySide6.QtWidgets import QDialog, QDialogButtonBox
        current = Path(self.source_folder.text()).expanduser() if self.source_folder.text() else Path.home()
        directory = current if current.is_dir() else current.parent
        dialog = QFileDialog(self, 'Gönderilecek kaynak klasörü veya arşivi seç', str(directory))
        dialog.setOption(QFileDialog.DontUseNativeDialog, True)
        dialog.setFileMode(QFileDialog.ExistingFile)
        dialog.setNameFilters(['Kaynak arşivleri (*.zip *.rar *.7z *.tar *.tar.gz *.tgz *.tar.bz2 *.tar.xz)',
                               'Tüm dosyalar (*)'])
        chosen_folder = []
        button_box = dialog.findChild(QDialogButtonBox)
        if button_box is not None:
            folder_button = QPushButton('Bu klasörü seç')
            button_box.addButton(folder_button, QDialogButtonBox.ActionRole)
            def choose_folder():
                options = [Path(value) for value in dialog.selectedFiles()]
                selected = next((value for value in options if value.is_dir()),
                                Path(dialog.directory().absolutePath()))
                chosen_folder.append(str(selected))
                dialog.done(QDialog.Accepted)
            folder_button.clicked.connect(choose_folder)
        if dialog.exec() != QDialog.Accepted:
            return
        candidate = chosen_folder[0] if chosen_folder else next(iter(dialog.selectedFiles()), '')
        if candidate:
            self._accept_source_upload_path(candidate)

    # Keep historical entry points for older UI/test integrations.
    def _choose_source_folder(self):
        self._choose_source_upload_path()

    def _choose_source_zip(self):
        self._choose_source_upload_path()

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
        from archive_source import is_source_archive
        archive = bool(source) and is_source_archive(source)
        if not (folder or archive):
            QMessageBox.warning(self, 'Kaynak gerekli', 'Önce güncel kaynak klasörünü veya ZIP/RAR/7z arşivini seçin.')
            return
        # Show the requested operation phase, never a false completion state.
        self._set_source_active_step(4 if upload else 3)
        self.host._local_to_github_pr(upload, source=source,
                                      source_mode='folder' if folder else 'zip-files',
                                      sync=self.source_upload_method.currentData() == 'sync')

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
        """Show the same Setup from local inspection through remote verification."""
        panel = QWidget()
        panel.setObjectName('releaseArtifactPage')
        layout = QVBoxLayout(panel)
        layout.setContentsMargins(12, 10, 12, 16)
        layout.setSpacing(12)

        steps_panel = QFrame(panel)
        steps_panel.setObjectName('releaseArtifactStepsPanel')
        steps_row = QGridLayout(steps_panel)
        steps_row.setContentsMargins(12, 10, 12, 10)
        steps_row.setSpacing(7)
        self.artifact_flow_dots = []
        for number, caption in enumerate(PACKAGE_RELEASE_STEPS, 1):
            row, column = divmod(number - 1, 2)
            dot = QLabel(str(number))
            dot.setObjectName('releaseArtifactStepDot')
            dot.setProperty('activeStep', number == 1)
            dot.setAlignment(Qt.AlignCenter)
            dot.setFixedSize(32, 32)
            steps_row.addWidget(dot, row, 2 * column)
            step_caption = QLabel(caption)
            step_caption.setObjectName('releaseArtifactStepCaption')
            step_caption.setWordWrap(True)
            steps_row.addWidget(step_caption, row, 2 * column + 1)
            self.artifact_flow_dots.append(dot)
        steps_row.setColumnStretch(1, 1)
        steps_row.setColumnStretch(3, 1)
        layout.addWidget(steps_panel)

        # Existing status text is retained for real-time inspection/evidence messages.
        self.artifact_step_label = QLabel()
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
        source = QPushButton('Kaynaktan paket hazırla')
        source.clicked.connect(lambda: self._open_release_task(self.source_publish_index))
        source.setFixedHeight(44)
        layout.addWidget(source, 0, Qt.AlignLeft)
        existing = QPushButton('Doğrulanmış paket işinden devam et')
        existing.clicked.connect(lambda: self._open_release_task(1))
        existing.setFixedHeight(44)
        layout.addWidget(existing, 0, Qt.AlignLeft)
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

    def update_artifact_release_step(self, context, task, *, stage=None, result=None, verified=False):
        steps = PACKAGE_WORKER_STEPS.get(task)
        inspected = self._artifact_result
        if (not steps or not inspected
                or context.get('artifact_sha256') != inspected.get('sha256')
                or Path(context.get('artifact') or '') != Path(self.artifact_path.text())):
            return
        if stage is not None and 1 <= stage <= len(steps):
            number = steps[stage - 1]
            message = PACKAGE_RELEASE_STEPS[number - 1] + ' · İşlem sürüyor'
        elif result == 0 and verified:
            number = 7 if task == 'universal-draft' else 8
            message = ('Taslak dosyaları doğrulandı. Yayın için ayrı onay gerekiyor.'
                       if number == 7 else 'Yayın ve uzaktaki dosyalar doğrulandı.')
        elif result is not None:
            self.artifact_step_label.setText('İşlem iptal edildi.' if result == 130 else
                                             'İşlem doğrulanamadı. Ayrıntılı günlüğü inceleyin.')
            self.artifact_step_label.show()
            return
        else:
            return
        self._set_artifact_active_step(number)
        self.artifact_step_label.setText(message)
        self.artifact_step_label.show()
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
        delta = QPushButton('İmzalı Delta İşinden GitHub Taslağı…')
        delta.setObjectName('releaseResponsiveAction')
        delta.setMinimumHeight(44)
        delta.setMaximumWidth(520)
        delta.setToolTip('DELTA_ONLY işinin kuyruk, imza ve yayın kanıtlarını doğrular; yalnızca taslak açar')
        delta.clicked.connect(self._create_contract_delta_draft)
        layout.addWidget(delta)
        self.contract_delta_draft_button = delta
        # r401: explicit LOCAL EXE build only, never releases or installs.
        patch_build = QPushButton('İmzalı Yama EXE Üret…')
        patch_build.setObjectName('releaseResponsiveAction')
        patch_build.setMinimumHeight(44)
        patch_build.setMaximumWidth(520)
        patch_build.setToolTip('Ortak r401 planı ile yalnızca yerel doğrulama EXE dosyası üretir; yayımlamaz')
        patch_build.clicked.connect(self._build_local_binary_patch_exe)
        layout.addWidget(patch_build)
        self.binary_patch_build_button = patch_build
        note = QLabel('ⓘ  Taslak hazırlığı ile herkese açık yayın ayrı işlemlerdir. Yayın yalnızca açık son onayla yapılır.')
        note.setWordWrap(True)
        note.setObjectName('releaseChooserSubtitle')
        layout.addWidget(note)
        layout.addStretch(1)
        return panel

    def _create_contract_delta_draft(self):
        """Use the independently verified delta CLI, never the full-Setup receipt path."""
        selected = self.app_combo.currentData()
        if (not selected or self.host.selected_application_id() != selected
                or self.host.current_app() != selected):
            QMessageBox.warning(self, 'Uygulama seçimi',
                'Önce Yayın Merkezi ile ana ekranda aynı uygulamayı seçin.')
            return
        if getattr(self.host, 'thread', None) is not None or self._version_worker is not None:
            QMessageBox.warning(self, 'Devam eden işlem',
                'Aktif paketleme veya yayın işlemi tamamlanmadan yeni taslak başlatılamaz.')
            return
        from contract_delta_draft_dialog import DeltaDraftDialog
        dialog = DeltaDraftDialog(self, expected_app=selected)
        if dialog.exec() != dialog.DialogCode.Accepted or not dialog.command:
            return
        # The worker and CLI re-verify all evidence. No publishing authority is granted.
        self.host._launch(dialog.command,
            'DELTA_ONLY GitHub taslağı · yeniden imza ve uzak dosya doğrulaması',
            release_app=selected)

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

    def _build_local_binary_patch_exe(self):
        """Publishing view shares the same fail-closed local build path."""
        if self.app_combo.currentData() != self.host.selected_application_id():
            QMessageBox.warning(self, 'Uygulama seçimi uyuşmuyor',
                                'Önce Yayın Merkezi ve aktif uygulama seçimlerini eşitleyin.')
            return
        from local_binary_patch_ui import build_local_binary_patch_exe
        build_local_binary_patch_exe(self.host, self)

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
        create_repo = QPushButton('GitHub’da yeni depo aç')
        create_repo.clicked.connect(self._open_github_new_repository)
        layout.addWidget(create_repo)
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

    def _open_github_new_repository(self):
        from PySide6.QtCore import QUrl
        from PySide6.QtGui import QDesktopServices
        QDesktopServices.openUrl(QUrl('https://github.com/new'))

    def refresh(self, *, force=True):
        if not force and getattr(self, '_navigation_cache_ready', False):
            # Returning to the same application needs no catalog/icon/source scan.
            # A changed selection is synchronized only once.
            selected = self.host.selected_application_id()
            if selected != getattr(self, '_selected_context', None):
                self.sync_application(selected)
            return
        repo_map = repositories()
        entries = sorted(repo_map)
        for combo, identities in ((self.app_combo, entries),
                                  (self.mapping_app, sorted(self.host.project_meta))):
            previous = combo.currentData()
            combo.blockSignals(True)
            combo.clear()
            for key in identities:
                combo.addItem(self.host.project_meta.get(key, {}).get('name', key), key)
            combo.setCurrentIndex(combo.findData(previous))
            combo.blockSignals(False)
        data = configured_mapping(self.config_path)
        self.default_repo.setEditText(data['default_public_repository'])
        self._show_target()
        self._show_mapping()
        # sync_application updates the home selector and source summary too.
        # Do not rebuild icons and run source inspection a second time.
        self.sync_application(self.host.selected_application_id())
        self._navigation_cache_ready = True

    def sync_application(self, app):
        """All release views use the shared header; invalidate stale local context."""
        changed = app != self._selected_context
        self._selected_context = app
        for combo in (self.app_combo, self.mapping_app):
            combo.blockSignals(True)
            combo.setCurrentIndex(combo.findData(app) if app else -1)
            combo.blockSignals(False)
        meta = getattr(self.host, 'project_meta', {}).get(app, {}) if app else {}
        source_details = ''
        if meta.get('technology'):
            source_details += ' · Teknoloji: ' + str(meta['technology'])
        if meta.get('source_version'):
            source_details += ' · Kaynak sürümü: ' + str(meta['source_version'])
        self.application_context.setText(
            'Seçili uygulama: ' + self.host.app_choice.currentText() + source_details if app else
            'Başlangıç ekranından bir uygulama seçin.')
        from registered_project_sync import registered_repository
        repo = registered_repository(app, getattr(self.host, 'project_meta', {}), repositories()) if app else ''
        self._refresh_release_app_choices(app)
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
            self.previous_job_combo.clear()
            self.previous_job_combo.addItem('İş seçin…', '')
            self.previous_job_status.setText('Seçili uygulamanın işlerini yeniden listeleyin.')
        self._show_target()
        self._show_mapping()
        self._sync_home_application()
        self.refresh_source_intelligence(force=changed)

    def _refresh_release_app_choices(self, default_app):
        from app_badges import make_app_icon

        # The Versions selector shares the canonical registered application
        # catalog with the Release Center home. A central GitHub release
        # repository applies to all registered apps; it must not be mistaken
        # for a missing per-app source-repository mapping.
        registered = repositories()
        projects = getattr(self.host, 'project_meta', {})
        from registered_project_sync import registered_repository
        entries = sorted((meta.get('name') or identity, identity, meta)
                         for identity, meta in projects.items())
        # PR operations still require a real GitHub *source* repository.
        pr_entries = [entry for entry in entries
                      if registered_repository(entry[1], projects, registered)
                      and entry[2].get('source_type', 'github') == 'github']
        groups = ((self._version_app_choices, '_versions_local_choice', self._version_selection_changed,
                   entries),
                  ([self.source_pr_app], '_pr_local_choice', self._source_pr_application_changed, pr_entries))
        for choices, local_choice, changed, available in groups:
            first = choices[0]
            previous = first.currentData()
            first_population = not first.count()
            selected = previous if getattr(self, local_choice, False) else default_app
            for combo in choices:
                combo.blockSignals(True)
                combo.clear()
                combo.addItem('Uygulama seçin…', None)
                for title, identity, meta in available:
                    icon = make_app_icon(title, identity, kind=meta.get('kind', 'windows'),
                                         logo_path=meta.get('logo'))
                    combo.addItem(icon, title, identity)
                combo.setCurrentIndex(max(0, combo.findData(selected)))
                combo.blockSignals(False)
            if first_population or first.currentData() != previous:
                changed()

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
        stack = getattr(self.host, 'stage_stack', None)
        self._run_release_read(worker, 'GitHub depolarını oku', show=bool(stack and stack.currentWidget() is self))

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
        self._preview_expired = False
        self._preview_timer.start(55000)
        self.source_identity.setPlainText('GitHub proje bilgileri okunuyor…')
        worker = RepositoryPreviewWorker(repository, self)
        self._preview_worker = worker
        worker.preliminary.connect(self._preview_preliminary, Qt.ConnectionType.QueuedConnection)
        worker.completed.connect(self._preview_loaded)
        worker.finished.connect(self._preview_finished)
        stack = getattr(self.host, 'stage_stack', None)
        self._run_release_read(worker, 'GitHub kaynak deposunu incele', show=bool(stack and stack.currentWidget() is self))

    def _preview_timed_out(self):
        # Never forcibly kill a QThread inside a native OS call.
        if self._preview_worker is None:
            return
        self._preview_expired = True
        self._confirmed_preview = None
        self.register_source_button.setEnabled(False)
        self.package_registered_button.setEnabled(False)
        if self.source_repo.currentData() == self._preview_repository:
            self.source_identity.setPlainText(
                'GitHub proje bilgileri belirlenen sürede okunamadı. '
                'Bağlantıyı kontrol edip depoyu yeniden seçin. Kayıt yapılmadı.')

    def _preview_preliminary(self, data):
        # A provisional profile cannot authorize application registration.
        if self._preview_expired or self.source_repo.currentData() != self._preview_repository:
            return
        labels = (('Uygulama adı', 'name'), ('Sürüm', 'version'),
                  ('Teknoloji', 'technology'), ('Yayıncı', 'publisher'),
                  ('Simge', 'icon'), ('Güncelleme kimliği', 'app_id'))
        self.source_identity.setPlainText('GitHub incelemesi sürüyor…\n' + '\n'.join(
            f'{label}: {data.get(key) or "İnceleniyor / bulunamadı"}' for label, key in labels))

    def _preview_loaded(self, data, error):
        if self._preview_expired:
            return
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
        self._preview_timer.stop()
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
        data = configured_mapping(self.config_path)
        self.mapping_repo.setEditText(data['applications'].get(app, ''))

    def _save_mapping(self):
        app = self.mapping_app.currentData()
        try:
            default = validate_repository(self.default_repo.currentText().strip())
            repository = self.mapping_repo.currentText().strip() or None
            current = configured_mapping(self.config_path)
            pinned_id = current.get('default_repository_id')
            if pinned_id is not None and default.casefold() != current['default_public_repository'].casefold():
                raise ValueError('Merkezi yayın deposunu Geliştirici Profili bölümünden GitHub ID ile değiştirin')
            if pinned_id is not None and repository:
                raise ValueError('Merkezi GitHub ID seçiliyken uygulamaya özel yayın deposu kullanılamaz')
            save_mapping(self.config_path, default=None if pinned_id else default, app=app,
                         repository=repository, source_repository=repositories().get(app))
        except (ValueError, OSError) as exc:
            QMessageBox.warning(self, 'Depo ayarı kaydedilemedi', str(exc))
            return
        self._show_target()
        self._refresh_release_app_choices(self.host.selected_application_id())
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
            path = registry_path()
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
        self._run_release_read(worker, 'Setup dosyasının boyutunu ve SHA-256 değerini doğrula',
                               cancellable=True)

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
        if (not result or not path or path != self._artifact_active_path
                or Path(path).name != result.get('name')
                or not path.lower().endswith('.exe')):
            QMessageBox.warning(self, 'Setup incelemesi gerekli',
                                'Önce mevcut Setup EXE dosyasını inceleyin.')
            return
        if self.host.thread is not None:
            QMessageBox.warning(self, 'Devam eden işlem', 'Önce mevcut işlemi tamamlayın.')
            return
        context = self.host._release_preparation_context
        if context.get('artifact') != path:
            context = {'artifact': path}
        context['inspected_artifact_sha256'] = result['sha256']
        self.host._release_preparation_context = context
        self.host._open_release_preparation()

    def _verify_artifact_evidence(self):
        self._open_existing_release_preparation()
