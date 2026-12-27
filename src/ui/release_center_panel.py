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
from source_drop_widgets import AutomaticSourceDropField, SetupDropField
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


from packpilot_core.ui.release_center_tabs_mixin import ReleaseCenterTabsMixin
from packpilot_core.ui.release_center_source_mixin import ReleaseCenterSourceMixin


class ReleaseCenterPanel(ReleaseCenterTabsMixin, ReleaseCenterSourceMixin, QWidget):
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
        category = 'Tarayıcı Eklentileri' if meta.get('kind') == 'extension' else 'Windows Uygulamaları'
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
        self._run_release_read(worker, 'GitHub sürüm kayıtlarını oku', show=False)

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


    # Keep historical entry points for older UI/test integrations.


    def _set_artifact_active_step(self, number):
        """Highlight the current action; never mark evidence or publication verified."""
        number = (1, 1, 2, 2, 3, 3, 4, 4)[number - 1]
        for index, dot in enumerate(self.artifact_flow_dots, 1):
            dot.setProperty('activeStep', index == number)
            dot.style().unpolish(dot)
            dot.style().polish(dot)
            dot.update()

    def update_artifact_release_step(self, context, task, *, stage=None, result=None, verified=False):
        from core_workflow_evidence import process_succeeded
        steps = PACKAGE_WORKER_STEPS.get(task)
        inspected = self._artifact_result
        if (not steps or not inspected
                or context.get('artifact_sha256') != inspected.get('sha256')
                or Path(context.get('artifact') or '') != Path(self.artifact_path.text())):
            return
        if stage is not None and 1 <= stage <= len(steps):
            number = steps[stage - 1]
            message = PACKAGE_RELEASE_STEPS[number - 1] + ' · İşlem sürüyor'
        elif process_succeeded(result) and verified is True:
            number = 7 if task == 'universal-draft' else 8
            message = ('Taslak doğrulandı. Son yayın onayına geçerek ilk yayın veya güncelleme türünü seçin.'
                       if number == 7 else 'Yayın ve uzaktaki dosyalar doğrulandı.')
        elif result is not None:
            self.artifact_step_label.setText('İşlem iptal edildi.' if type(result) is int and result == 130 else
                                             'İşlem doğrulanamadı. Ayrıntılı günlüğü inceleyin.')
            self.artifact_step_label.show()
            return
        else:
            return
        self._set_artifact_active_step(number)
        self.artifact_step_label.setText(message)
        self.artifact_step_label.show()
        self._update_artifact_publish_continuation()

    def _update_artifact_publish_continuation(self):
        """Present the existing evidence-gated publication path, never publish."""
        from release_publish_continuation import can_offer_verified_publish

        button = getattr(self, 'continue_artifact_publish_button', None)
        if button is None:
            return
        eligible = can_offer_verified_publish(
            getattr(self.host, '_release_preparation_context', None),
            self._artifact_result,
            self.artifact_path.text().strip(),
        )
        button.setVisible(eligible)
        # _worker_result may report verified completion before host.thread is
        # reset. Do not leave the continuation permanently disabled as a result.
        # The click handler and open_preparation still refuse overlapping work.
        button.setEnabled(eligible)
        if eligible:
            button.setToolTip('İmzalı taslağı yeniden doğrula; yayın türü ve açık son onay ayrıca istenir.')

    def _continue_verified_artifact_publish(self):
        """Re-open preparation for the same verified Setup; never auto-publish."""
        from release_publish_continuation import can_offer_verified_publish
        if not can_offer_verified_publish(
                getattr(self.host, '_release_preparation_context', None),
                self._artifact_result,
                self.artifact_path.text().strip()):
            QMessageBox.warning(self, 'Yayın onayı',
                'Bu Setup için doğrulanmış taslak veya aynı dosyaya bağlı yayın kaydı bulunamadı. '
                'Paket kanıtlarını yeniden doğrulayın.')
            self._update_artifact_publish_continuation()
            return
        self._open_existing_release_preparation()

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


    def _choose_artifact(self):
        filename, _ = QFileDialog.getOpenFileName(self, 'Hazır paketi seç', '',
                                                   'Windows paketleri (*.exe *.msi);;Tüm dosyalar (*)')
        self._select_artifact(filename)

    def _select_artifact(self, filename):
        if filename and self._artifact_worker is None:
            self.artifact_path.setText(filename)
            self.artifact_browse_button.setText('Dosyayı değiştir')
            self._artifact_active_path = None
            self.inspection.clear()
            self._artifact_result = None
            self.verify_artifact_button.setEnabled(False)
            self._update_artifact_publish_continuation()
            self.artifact_step_label.setText('Dosya seçildi · Güvenli ön inceleme bekleniyor.')
            self.artifact_step_label.show()
            self._set_artifact_active_step(1)
            self.verify_artifact_button.hide()
            self.review_artifact_button.show()
            self._inspect_artifact()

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
        self._update_artifact_publish_continuation()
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
        self._update_artifact_publish_continuation()
        is_setup = result['name'].lower().endswith('.exe')
        self.verify_artifact_button.setEnabled(is_setup)
        self.review_artifact_button.setVisible(not is_setup)
        self.verify_artifact_button.setVisible(is_setup)
        self.artifact_path.setToolTip(filename)
        self.artifact_step_label.setText(f"{result['name']} · {result['size'] / 1048576:.1f} MiB · Dosya özeti alındı")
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
        self._update_artifact_publish_continuation()
        if self._artifact_result is None:
            self.review_artifact_button.show()
        self.review_artifact_button.setEnabled(True)
        self.review_artifact_button.setText('Hazır Dosyayı İncele')


    def _verify_artifact_evidence(self):
        self._open_existing_release_preparation()
