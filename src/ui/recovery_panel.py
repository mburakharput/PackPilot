"""Desktop controls for persistent projects and one managed local job."""
import json
import re
import sys
from pathlib import Path
from datetime import datetime, timezone
from PySide6.QtCore import QThread, Signal, Qt, QEvent, QTimer, QSize
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import (QVBoxLayout, QHBoxLayout, QGridLayout, QGroupBox, QPushButton, QMenu,
    QLabel, QLineEdit, QFileDialog, QInputDialog, QMessageBox, QListWidget, QListWidgetItem, QScrollArea, QWidget, QTabWidget, QSizePolicy, QDialog, QDialogButtonBox, QAbstractItemView, QLayout, QStyledItemDelegate, QStyle, QStyleOptionViewItem, QFrame, QComboBox)
from project_registry import registry_path
from project_registry import load, save_project, remove_project
from app_badges import make_app_icon
from github_logo_cache import github_logo, store_logo
from visual_identity import application_kind_text, set_application_kind_icon

PROJECT_COLUMNS = (('Uygulama Adı', 4), ('Türü', 1), ('Teknoloji', 4), ('Kaynak', 3), ('Sürüm', 2), ('Son Kontrol', 2))


class LogoFetchWorker(QThread):
    completed = Signal(str, str, str, str)

    def __init__(self, project):
        super().__init__()
        self.project = dict(project)

    def run(self):
        slug, repository = self.project['id'], self.project['repository']
        preferred = self.project.get('logo_source') or (self.project.get('source_facts') or {}).get('icon') or ''
        if preferred == 'github-discovered':
            preferred = ''
        try:
            icon = github_logo(repository, slug, preferred=preferred)
            self.completed.emit(slug, repository, preferred, icon or '')
        except (OSError, ValueError, RuntimeError, TimeoutError, __import__('subprocess').SubprocessError):
            self.completed.emit(slug, repository, preferred, '')



class RegisteredSourceRefreshWorker(QThread):
    """Inspect a registered source without blocking the UI.

    Results are display hints only, never build or release evidence.
    """
    completed = Signal(str, str, object, str)

    def __init__(self, project):
        super().__init__()
        self.project = dict(project)

    def run(self):
        from github_repository_preview import preview_repository
        from registered_project_sync import source_facts
        import subprocess
        try:
            if self.project.get('source_type') == 'local':
                from expert_project_profile import inspect_profile
                preview = inspect_profile(self.project['source_path'], include_icon=True)
                if 'eklentisi' in str(preview.get('technology') or '').casefold():
                    preview['kind'] = 'extension'
            else:
                preview = preview_repository(self.project['repository'], include_icon=True)
                if preview.get('source_version'):
                    preview['version'] = preview['source_version']
            facts = source_facts(preview, preview.get('commit_sha', ''))
            if preview.get('_icon_bytes'):
                facts['_icon_bytes'] = preview['_icon_bytes']
            self.completed.emit(self.project['id'], self.project['repository'], facts, '')
        except (OSError, ValueError, subprocess.SubprocessError) as exc:
            # Do not expose repository URLs, gh stderr or tokens in the UI.
            message = ('Yerel kaynak bilgileri okunamadı. Kaynak yolunu ve erişim izinlerini kontrol edin.'
                       if self.project.get('source_type') == 'local' else
                       'GitHub kaynak bilgileri alınamadı. gh auth status ve depo erişimini kontrol edin.')
            self.completed.emit(self.project['id'], self.project['repository'], {}, message)


class GithubRepositoryWorker(QThread):
    completed = Signal(object, str)

    def run(self):
        from github_project_catalog import available_repositories
        try:
            self.completed.emit(available_repositories(inspect_extensions=True), '')
        except (ValueError, OSError) as exc:
            self.completed.emit([], str(exc))


class _ClearableApplicationList(QListWidget):
    """Clicking unused list space clears selection without changing a project."""

    def mousePressEvent(self, event):
        if self.itemAt(event.pos()) is None:
            self.setCurrentRow(-1)
            self.clearSelection()
        else:
            super().mousePressEvent(event)


class _ApplicationListDelegate(QStyledItemDelegate):
    """Item painting is entirely owned by the embedded row widget.

    Avoid native Windows focus/selection corners leaking around the widget.
    """

    def paint(self, painter, option, index):
        # An embedded widget paints the full row, including its selection.
        # Painting a native item under it causes the white corner artifacts.
        return


class RecoveryPanel(QWidget):
    def __init__(self, parent):
        super().__init__(parent)
        self.host = parent
        self.root = Path(__file__).resolve().parents[2]
        self.registry = registry_path()
        self._logo_workers = []
        self._source_workers = []
        self._source_refresh_status = {}
        self._metadata_pending = []
        self._metadata_checked = set()  # Refresh every repository once per launch.
        # Selection callbacks may run before refresh() populates the registry.
        self.items = []
        outer = QVBoxLayout(self)
        outer.setContentsMargins(4, 4, 4, 4)
        outer.setSpacing(10)
        tabs = QTabWidget(self)
        self.tabs = tabs
        tabs.setObjectName('recoveryTabs')
        tabs.tabBar().hide()
        outer.addWidget(tabs, 1)

        project_tab = QWidget()
        project_layout = QVBoxLayout(project_tab)
        project_layout.setContentsMargins(14, 12, 14, 14)
        project_layout.setSpacing(10)
        from expert_chooser_card import ExpertStageMark
        from visual_identity import icon as navigation_icon
        dark = getattr(getattr(self.host, 'theme', None), 'currentIndex', lambda: 0)() == 0
        header = QFrame()
        header.setObjectName('releaseTaskCompactHeader')
        heading_row = QHBoxLayout(header)
        heading_row.setContentsMargins(4, 4, 4, 8)
        heading_row.setSpacing(12)
        heading_row.addWidget(ExpertStageMark('expert-config', 32, dark=dark))
        words = QVBoxLayout()
        words.setSpacing(3)
        title = QLabel('Uygulamalarım')
        title.setObjectName('releaseTaskHeading')
        words.addWidget(title)
        description = QLabel('Kayıtlı uygulamaları ve kaynak bağlantılarını yönet.')
        description.setObjectName('releaseTaskSubheading')
        description.setWordWrap(True)
        words.addWidget(description)
        heading_row.addLayout(words, 1)
        self.projects_back_button = QPushButton('Geri')
        self.projects_back_button.setObjectName('releaseReturnButton')
        self.projects_back_button.setIcon(navigation_icon('back', '#cbd5e1' if dark else '#334155'))
        self.projects_back_button.setFixedHeight(40)
        self.projects_back_button.setSizePolicy(QSizePolicy.Maximum, QSizePolicy.Fixed)
        self.projects_back_button.clicked.connect(self.host._open_release_center)
        heading_row.addWidget(self.projects_back_button)
        sync_button = QPushButton('Yenile')
        sync_button.setObjectName('releaseReturnButton')
        sync_button.setIcon(navigation_icon('refresh', '#cbd5e1' if dark else '#334155'))
        sync_button.setMinimumHeight(40)
        sync_button.setToolTip('GitHub depolarını eşitle ve kayıtlı kaynakları yenile.')
        sync_button.clicked.connect(self.sync_github_repositories)
        self.sync_github_button = sync_button
        heading_row.insertWidget(heading_row.indexOf(self.projects_back_button), sync_button)
        home_button = QPushButton('Ana Sayfa')
        home_button.setObjectName('releaseReturnButton')
        home_button.setIcon(navigation_icon('home', '#cbd5e1' if dark else '#334155'))
        home_button.setFixedHeight(44)
        home_button.clicked.connect(self.host._open_dashboard)
        heading_row.addWidget(home_button)
        project_layout.addWidget(header)
        description = QLabel('Özel GitHub depolarınız açılışta otomatik eşitlenir. Uygulama Ekle bölümünde tüm depolar görünür; ad ve simgeler kaynaklardan okunur.')
        description.setObjectName('releaseChooserSubtitle')
        description.setWordWrap(True)
        project_layout.addWidget(description)
        filter_row = QGridLayout()
        filter_row.setHorizontalSpacing(0)  # Each filter has its own margin-bearing cell
        filter_row.setVerticalSpacing(7)
        filter_row.setContentsMargins(0, 0, 0, 0)
        self.project_category_buttons = {}
        self.project_filter_cells = []
        for key, caption in (('all', 'Tümü'), ('windows', 'Windows'), ('extension', 'Eklenti')):
            button = QPushButton(caption)
            button.setObjectName('registeredApplicationFilter')
            button.setProperty('categoryIcon', key)
            button.setProperty('skipButtonStandardization', True)
            from visual_identity import icon as brand_icon
            button.setIcon(brand_icon({'all': 'package', 'windows': 'windows-logo', 'extension': 'extension-puzzle'}[key], '#cbd5e1' if dark else '#334155'))
            button.setIconSize(QSize(17, 17))
            button.setCheckable(True)
            button.setChecked(key == 'all')
            button.setFixedHeight(38)
            button.setFixedWidth(142 if key == 'all' else 154)
            button.setSizePolicy(QSizePolicy.Fixed, QSizePolicy.Fixed)
            button.clicked.connect(lambda checked=False, category=key: self._set_project_category(category))
            self.project_category_buttons[key] = button
            filter_cell = QWidget(project_tab)
            filter_cell.setObjectName('registeredFilterCell')
            filter_cell_layout = QHBoxLayout(filter_cell)
            filter_cell_layout.setContentsMargins(6, 0, 6, 0)
            filter_cell_layout.setSpacing(0)
            filter_cell_layout.addWidget(button)
            self.project_filter_cells.append(filter_cell)
            filter_row.addWidget(filter_cell, 0, len(self.project_filter_cells) - 1)
        self.project_sort = QComboBox()
        self.project_sort.setObjectName('registeredApplicationSort')
        self.project_sort.addItem(navigation_icon('queue', '#aabbd2' if dark else '#53657c'), 'Ad (A-Z)', 'name')
        self.project_sort.addItem('Ad (Z-A)', 'name_desc')
        self.project_sort.addItem('Sürüm', 'version')
        self.project_sort.addItem('Tür', 'kind')
        self.project_sort.setFixedHeight(38)
        self.project_sort.setFixedWidth(170)
        self.project_sort.currentIndexChanged.connect(self._rebuild_project_list)
        filter_row.addWidget(self.project_sort, 0, 3)
        filter_row.setColumnStretch(4, 1)
        self.project_filter_row = filter_row
        project_layout.addLayout(filter_row)
        self._project_category = 'all'
        search_line = QGridLayout()
        search_line.setHorizontalSpacing(8)
        search_line.setVerticalSpacing(8)
        self.project_search_row = search_line
        self.project_filter = QLineEdit()
        self.project_filter.setPlaceholderText('Uygulamalarda ara...')
        self.project_filter.setFixedHeight(44)
        self.project_filter.textChanged.connect(self._filter_projects)
        search_line.addWidget(self.project_filter, 0, 0)
        search_line.setColumnStretch(0, 1)
        self.project_technology = QComboBox()
        self.project_technology.setObjectName('registeredApplicationTechnologyFilter')
        self.project_technology.addItem('Tüm teknolojiler', '')
        self.project_technology.setMinimumHeight(44)
        self.project_technology.setMinimumWidth(150)
        self.project_technology.currentIndexChanged.connect(self._filter_projects)
        search_line.addWidget(self.project_technology, 0, 1)
        add_button = QPushButton('Uygulama ekle')
        add_button.setObjectName('primaryButton')
        add_button.setIcon(navigation_icon('add', '#ffffff' if dark else '#334155'))
        add_button.setMinimumHeight(44)
        add_button.setMinimumWidth(148)
        add_menu = QMenu(add_button)
        for label, handler in (('GitHub hesabımdan', self.add_from_github),
                               ('Yerel klasör veya ZIP', self.add_local),
                               ('Depo adresiyle', self.add)):
            add_menu.addAction(label, handler)
        add_button.setMenu(add_menu)
        search_line.addWidget(add_button, 0, 2)
        self.project_add_button = add_button
        project_layout.addLayout(search_line)
        self.project_count = QLabel('Kayıtlı uygulamalar · Listeden bir uygulama seçerek ayrıntıları ve depo işlemlerini yönetin.')
        self.project_count.setObjectName('subtitle')
        project_layout.addWidget(self.project_count)
        self.project_columns_header = QWidget()
        self.project_columns_header.setObjectName('registeredApplicationsHeader')
        columns_header_layout = QHBoxLayout(self.project_columns_header)
        columns_header_layout.setContentsMargins(11, 0, 11, 0)
        columns_header_layout.setSpacing(10)
        for caption, stretch in PROJECT_COLUMNS:
            header = QLabel(caption)
            if caption == 'Türü':
                header.setAlignment(Qt.AlignCenter)
            if caption == 'Son Kontrol':
                self.project_last_checked_header = header
            header.setObjectName('registeredApplicationsColumnLabel')
            header.setMinimumWidth(0)
            header.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Fixed)
            columns_header_layout.addWidget(header, stretch)
        project_layout.addWidget(self.project_columns_header)
        self.projects = _ClearableApplicationList()
        self.projects.setObjectName('registeredApplicationsList')
        self.projects.setItemDelegate(_ApplicationListDelegate(self.projects))
        self.projects.setAlternatingRowColors(False)  # embedded row owns its subtle alternating surface
        self.projects.setTextElideMode(Qt.ElideRight)
        self.projects.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.projects.setSpacing(2)
        self.projects.setUniformItemSizes(False)  # Section headings have their own compact height.
        # Give the registered applications list the available vertical space.
        # The enclosing scroll area keeps footer actions reachable at 800x600.
        self.projects.setMinimumHeight(220)
        self.projects.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        project_layout.addWidget(self.projects, 1)
        # Selection-only compact panel: details at left, actions at right.
        self.selected_project_panel = QFrame()
        self.selected_project_panel.setObjectName('registeredSelectedProjectPanel')
        self.selected_project_panel.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        selected_layout = QHBoxLayout(self.selected_project_panel)
        selected_layout.setContentsMargins(14, 12, 14, 12)
        selected_layout.setSpacing(16)
        self.selected_project_details = QWidget(self.selected_project_panel)
        self.selected_project_details.setObjectName('registeredSelectedProjectDetails')
        details_layout = QHBoxLayout(self.selected_project_details)
        details_layout.setContentsMargins(0, 0, 0, 0)
        details_layout.setSpacing(12)
        self.selected_project_icon = QLabel()
        self.selected_project_icon.setObjectName('registeredSelectedProjectIcon')
        self.selected_project_icon.setFixedSize(58, 58)
        self.selected_project_icon.setScaledContents(True)
        self.selected_project_icon.setAlignment(Qt.AlignCenter)
        details_layout.addWidget(self.selected_project_icon, 0, Qt.AlignVCenter)
        text_layout = QVBoxLayout()
        text_layout.setSpacing(3)
        self.selected_project_title = QLabel()
        self.selected_project_title.setObjectName('registeredSelectedProjectName')
        title_row = QHBoxLayout()
        title_row.setContentsMargins(0, 0, 0, 0)
        title_row.setSpacing(4)
        title_row.addWidget(self.selected_project_title, 1)
        self.clear_project_selection_button = QPushButton('×')
        self.clear_project_selection_button.setObjectName('registeredClearSelectionButton')
        # Global 320x44 action standard must never resize the compact dismiss control.
        self.clear_project_selection_button.setProperty('skipButtonStandardization', True)
        self.clear_project_selection_button.setToolTip('Seçimi kaldır')
        self.clear_project_selection_button.setAccessibleName('Seçimi kaldır')
        self.clear_project_selection_button.setFixedSize(34, 34)
        self.clear_project_selection_button.setIcon(QIcon())
        self.clear_project_selection_button.setIconSize(QSize(0, 0))
        self.clear_project_selection_button.clicked.connect(self.clear_project_selection)
        text_layout.addLayout(title_row)
        # Identity facts are icon-label pairs, not a concatenated technical string.
        def fact_row(icon_name):
            row = QWidget(self.selected_project_details)
            row.setObjectName('registeredSelectedProjectFactRow')
            layout = QHBoxLayout(row)
            layout.setContentsMargins(0, 0, 0, 0)
            layout.setSpacing(6)
            glyph = QLabel(row)
            glyph.setObjectName('registeredSelectedProjectFactIcon')
            glyph.setFixedSize(15, 15)
            from visual_identity import icon as brand_icon
            glyph.setPixmap(brand_icon(icon_name, '#aabbd2' if dark else '#53657c').pixmap(15, 15))
            layout.addWidget(glyph)
            fact = QLabel(row)
            fact.setObjectName('registeredSelectedProjectMeta')
            fact.setMinimumWidth(0)
            fact.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
            layout.addWidget(fact, 1)
            text_layout.addWidget(row)
            return fact
        self.selected_project_kind = fact_row('windows-logo')
        self.selected_project_kind_icon = self.selected_project_kind.parent().findChild(QLabel, 'registeredSelectedProjectFactIcon')
        self.selected_project_technology = fact_row('fingerprint')
        self.selected_project_technology_icon = self.selected_project_technology.parent().findChild(QLabel, 'registeredSelectedProjectFactIcon')
        tech_fact_row = self.selected_project_technology.parent()
        self.selected_project_technology_inline = QWidget(tech_fact_row)
        self.selected_project_technology_inline.setObjectName('registeredSelectedProjectTechnologyInline')
        self.selected_project_technology_inline.hide()
        tech_fact_row.layout().addWidget(self.selected_project_technology_inline, 1)
        self.selected_project_repository = fact_row('github')
        self.selected_project_repository_icon = self.selected_project_repository.parent().findChild(QLabel, 'registeredSelectedProjectFactIcon')
        self.selected_project_hint = QLabel()
        self.selected_project_hint.setObjectName('registeredSourceRefreshStatus')
        self.selected_project_hint.setWordWrap(False)
        self.selected_project_hint.setMinimumWidth(0)
        self.selected_project_hint.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Fixed)
        self.selected_project_hint.setVisible(False)
        # Status belongs to the footer, never to the identity column: source
        # refresh cannot stretch or shift the selected-application card.
        details_layout.addLayout(text_layout, 1)
        selected_layout.addWidget(self.selected_project_details, 5)
        self.selected_project_separator = QFrame(self.selected_project_panel)
        self.selected_project_separator.setObjectName('registeredSelectedProjectSeparator')
        self.selected_project_separator.setFrameShape(QFrame.VLine)
        self.selected_project_separator.setFixedWidth(1)
        selected_layout.addWidget(self.selected_project_separator)
        self.project_actions_container = QWidget(self.selected_project_panel)
        self.project_actions_container.setObjectName('registeredSelectedProjectActions')
        project_actions = QGridLayout(self.project_actions_container)
        self.project_actions = project_actions
        project_actions.setContentsMargins(0, 0, 0, 0)
        project_actions.setHorizontalSpacing(0)  # Real spacer columns enforce 12px gaps even under QSS.
        project_actions.setVerticalSpacing(6)
        edit_button = QPushButton('Düzenle')
        edit_button.setFixedHeight(38)
        edit_button.clicked.connect(self.edit)
        self.repository_button = QPushButton('Depo bağlantısı')
        self.repository_button.setFixedHeight(38)
        self.repository_button.setToolTip('Seçili uygulamanın kayıtlı kaynak deposunu görüntüle veya düzenle.')
        self.repository_button.clicked.connect(self.open_repository_settings)
        refresh_button = QPushButton('Kaynak bilgisini yenile')
        refresh_button.setFixedHeight(38)
        refresh_button.setToolTip('Seçili uygulamanın yerel veya GitHub kaynağını yeniden oku.')
        refresh_button.clicked.connect(self.refresh_selected_source)
        self.refresh_source_button = refresh_button
        self.remove_project_button = QPushButton('Listeden kaldır')
        self.remove_project_button.setToolTip('Yalnız proje kaydı kaldırılır; kaynak dosyaları ve çıktılar korunur.')
        self.remove_project_button.setFixedHeight(38)
        self.remove_project_button.clicked.connect(self.remove)
        self.project_action_buttons = [edit_button, self.repository_button, refresh_button, self.remove_project_button]
        self.project_action_cells = []
        action_icons = ('sign', 'link', 'refresh', 'delete')
        dark_theme = getattr(getattr(self.host, 'theme', None), 'currentIndex', lambda: 0)() == 0
        action_colors = (('#eab308', '#cbd5e1', '#cbd5e1', '#ef7777') if dark_theme
                         else ('#b45309', '#334155', '#334155', '#dc2626'))
        for index, button in enumerate(self.project_action_buttons):
            button.setObjectName('registeredProjectActionButton')
            # Actions use a responsive grid and must not inherit the global fixed 320px width.
            button.setProperty('skipButtonStandardization', True)
            button.setIcon(navigation_icon(action_icons[index], action_colors[index]))
            button.setIconSize(QSize(19, 19))
            button.setMinimumWidth(0)
            # Buttons must fill the available action column. A 220px cap
            # leaves unused space at medium desktop widths and breaks the card.
            button.setMaximumWidth(16777215)
            button.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
            # A dedicated margin-bearing container creates an actual visible
            # strip of empty pixels on both sides of every button. Unlike
            # grid spacing, it cannot be painted over by an adjacent button.
            cell = QWidget(self.project_actions_container)
            cell.setObjectName('registeredActionCell')
            cell_layout = QHBoxLayout(cell)
            cell_layout.setContentsMargins(6, 0, 6, 0)
            cell_layout.setSpacing(0)
            cell_layout.addWidget(button)
            self.project_action_cells.append(cell)
            project_actions.addWidget(cell, index // 2, index % 2)
        project_actions.setHorizontalSpacing(0)
        self.project_actions_container.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        selected_layout.addWidget(self.project_actions_container, 5)
        selected_layout.addWidget(self.clear_project_selection_button, 0, Qt.AlignTop | Qt.AlignRight)
        project_layout.addWidget(self.selected_project_panel)
        footer = QHBoxLayout()
        footer.setSpacing(12)
        footer.addWidget(self.selected_project_hint, 1)
        footer.addStretch(0)
        history_button = QPushButton('İşlem Geçmişi')
        history_button.setObjectName('releaseReturnButton')
        history_button.setMinimumHeight(40)
        history_button.clicked.connect(lambda checked=False: self.host._open_history_page())
        footer.addWidget(history_button)
        project_layout.addLayout(footer)
        self.projects.currentItemChanged.connect(self._project_selection_changed)
        self._project_selection_changed(None, None)
        from adaptive_content import scrollable_content
        self.project_scroll = scrollable_content(project_tab)
        self.project_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        project_tab.setMinimumWidth(0)
        project_tab.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        project_layout.setSizeConstraint(QLayout.SetDefaultConstraint)
        self.project_scroll.viewport().installEventFilter(self)
        self.project_count.installEventFilter(self)
        self.project_columns_header.installEventFilter(self)
        tabs.addTab(self.project_scroll, 'Projeler')

        # Job identity is owned by the Source stage in Expert Mode.  Keep the
        # validated model and callbacks, not a second legacy job/actions page.
        self.job = QLineEdit(self)
        self.job.hide()  # The Expert Source stage owns the visible job selector.
        self.job.setPlaceholderText('İş klasörü seçin veya otomatik bulun')
        self.job_status = QLabel('İş seçilmedi', self)
        self.job_status.hide()  # Do not float over the Uygulamalarım header.
        self.job_status.setWordWrap(True)
        self.job.textChanged.connect(self.refresh_job_status)
        self.refresh()
        # Offline-first startup: never launch optional GitHub network workers
        # before the user requests refresh. A slow gh/API timeout otherwise
        # keeps QThreads alive and delays closing an otherwise idle window.
        # Saved project metadata remains visible immediately through refresh().

    def open_repository_settings(self):
        """Inspect/edit only the selected application's source association."""
        try:
            selected = self.selected()
        except ValueError:
            return
        repository = selected.get('repository', '')
        if selected.get('source_type') == 'local':
            self.host._open_release_center()
            panel = self.host.release_center_panel
            panel._open_release_task(2)
            panel.mapping_app.setCurrentIndex(panel.mapping_app.findData(selected['id']))
            return
        proposed, accepted = QInputDialog.getText(
            self, 'Seçili uygulamanın deposu',
            f"{selected['name']} için GitHub deposu (owner/repo):",
            text=repository)
        if not accepted:
            return
        proposed = proposed.strip()
        if proposed == repository:
            return
        if getattr(self.host, 'thread', None) is not None:
            QMessageBox.warning(self, 'Depo bağlantısı', 'Çalışan işlem bitmeden depo değiştirilemez.')
            return
        try:
            # Persistence validates the repository and application identity.
            # A changed source invalidates cached display metadata; it never
            # inherits the previous repository's package or release evidence.
            updated = {**selected, 'repository': proposed, 'source_facts': {}, 'logo': None}
            save_project(self.registry, updated, replace=True)
            from github_application_registry import set_hidden
            set_hidden(self.registry, repository, True)
            set_hidden(self.registry, proposed, False)
        except (ValueError, OSError) as exc:
            QMessageBox.warning(self, 'Depo bağlantısı', str(exc))
            return
        self.refresh()
        self._sync_host_projects()
        self._fetch_logo(updated)
        self._fetch_source_facts(updated)

    def _sync_host_projects(self):
        """Reload repository-backed selectors without navigating or clearing a source."""
        host = self.host
        if not hasattr(host, '_load_project_choices') or getattr(host, 'thread', None) is not None:
            return
        selected_id = host.selected_application_id()
        category = host.category_choice.currentText()
        from catalog import CATEGORIES
        host._load_project_choices()
        if selected_id:
            for group, applications in CATEGORIES.items():
                if selected_id in applications.values() and group != category:
                    category_signals = host.category_choice.blockSignals(True)
                    host.category_choice.setCurrentText(group)
                    host.category_choice.blockSignals(category_signals)
                    category = group
                    break
        expert = getattr(host, 'expert_app_selection', None)
        expert_signals = expert.blockSignals(True) if expert is not None else False
        app_signals = host.app_choice.blockSignals(True)
        try:
            extension = category == 'Tarayıcı Eklentileri'
            host.app_choice.clear()
            host.app_choice.addItem('Eklenti seç...' if extension else 'Uygulama seç...')
            selected_row = 0
            for name, app_id in CATEGORIES.get(category, {}).items():
                meta = host.project_meta.get(app_id, {})
                host.app_choice.addItem(make_app_icon(
                    name, app_id, kind=meta.get('kind', 'extension' if extension else 'windows'),
                    logo_path=meta.get('logo')), name)
                if app_id == selected_id:
                    selected_row = host.app_choice.count() - 1
            host.app_choice.setCurrentIndex(selected_row)
            if expert is not None:
                expert.setCurrentIndex(selected_row)
        finally:
            host.app_choice.blockSignals(app_signals)
            if expert is not None:
                expert.blockSignals(expert_signals)

    def _sync_display_record(self, project):
        """Update shared display metadata without resetting the user's form."""
        host = self.host
        app = project.get('id', '')
        if app not in getattr(host, 'registered_projects', {}):
            return
        from registered_project_sync import project_display, cached_logo
        host.registered_projects[app] = project
        previous_label = host.project_meta.get(app, {}).get('name')
        host.project_meta[app] = {**project_display(project), 'logo': cached_logo(project)}
        if previous_label != host.project_meta[app]['name']:
            self._sync_host_projects()
        from catalog import APPLICATIONS
        index = next((i for i in range(1, host.app_choice.count())
                      if APPLICATIONS.get(host.app_choice.itemText(i)) == app), -1)
        if index >= 0:
            host.app_choice.setItemIcon(index, make_app_icon(
                project['name'], app, kind=project.get('kind', 'windows'),
                logo_path=host.project_meta[app]['logo']))
        if hasattr(host, 'release_center_panel') and host.selected_application_id() == app:
            host.release_center_panel.sync_application(app)

    def _project_selection_changed(self, current, previous):
        # Section headings never represent projects, and cannot enable actions.
        selected_id = (current.data(Qt.UserRole) if current is not None else None)
        selected = bool(selected_id)
        for item in (previous, current):
            if item is None or not item.data(Qt.UserRole):
                continue
            row_widget = self.projects.itemWidget(item)
            if row_widget is not None:
                row_widget.setProperty('selected', item is current and selected)
                row_widget.style().unpolish(row_widget)
                row_widget.style().polish(row_widget)
                row_widget.update()
        self.selected_project_panel.setVisible(selected)
        idle = getattr(self.host, 'thread', None) is None
        for button in self.project_action_buttons:
            button.setEnabled(selected and idle)
        project = next((p for p in self.items if p['id'] == selected_id), None)
        pending, message = self._source_refresh_status.get(
            (selected_id, project.get('repository')) if project else None, (False, ''))
        self.refresh_source_button.setEnabled(selected and idle and not pending)
        if project:
            facts = project.get('source_facts') or {}
            facts = facts if isinstance(facts, dict) else {}
            technology = str(facts.get('technology') or 'Teknoloji belirtilmedi')
            repository = project.get('repository') or 'Yerel kaynak'
            from PySide6.QtGui import QImageReader, QPainter, QPixmap
            logo_file = project.get('logo')
            raw_pm = None
            if logo_file and Path(str(logo_file)).is_file():
                reader = QImageReader(str(logo_file))
                best_img = None
                best_area = 0
                count = reader.imageCount()
                if count and count > 1:
                    for frame in range(count):
                        if reader.jumpToImage(frame):
                            candidate = reader.read()
                            if not candidate.isNull():
                                area = candidate.width() * candidate.height()
                                if area > best_area:
                                    best_area = area
                                    best_img = candidate
                else:
                    candidate = reader.read()
                    if not candidate.isNull():
                        best_img = candidate
                if best_img is not None:
                    raw_pm = QPixmap.fromImage(best_img)
            if raw_pm is None or raw_pm.isNull():
                raw_pm = make_app_icon(
                    project['display_name'], project['id'], kind=project.get('kind', 'windows'),
                    logo_path=logo_file).pixmap(256, 256)
            img = raw_pm.toImage()
            if not img.isNull() and img.hasAlphaChannel():
                w, h = img.width(), img.height()
                xs, ys = [], []
                for y in range(0, h, 2):
                    for x in range(0, w, 2):
                        if img.pixelColor(x, y).alpha() > 48:
                            xs.append(x)
                            ys.append(y)
                if xs and ys:
                    x0, x1 = max(0, min(xs) - 2), min(w - 1, max(xs) + 2)
                    y0, y1 = max(0, min(ys) - 2), min(h - 1, max(ys) + 2)
                    if (x1 - x0) > w * 0.25 and (y1 - y0) > h * 0.25:
                        raw_pm = QPixmap.fromImage(img.copy(x0, y0, x1 - x0 + 1, y1 - y0 + 1))
            scaled = raw_pm.scaled(116, 116, Qt.AspectRatioMode.KeepAspectRatio,
                                   Qt.TransformationMode.SmoothTransformation)
            canvas = QPixmap(116, 116)
            canvas.fill(Qt.GlobalColor.transparent)
            painter = QPainter(canvas)
            painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)
            painter.drawPixmap((116 - scaled.width()) // 2, (116 - scaled.height()) // 2, scaled)
            painter.end()
            canvas.setDevicePixelRatio(2.0)
            self.selected_project_icon.setPixmap(canvas)
            self.selected_project_title.setText(project['display_name'])
            self.selected_project_title.setToolTip(project['display_name'])
            from visual_identity import icon as brand_icon
            dark = getattr(getattr(self.host, 'theme', None), 'currentIndex', lambda: 0)() == 0
            icon_color = '#cbd5e1' if dark else '#334155'
            kind_mark = 'extension-puzzle' if project.get('kind') == 'extension' else 'windows-logo'
            from packpilot_core.ui.technology_icons import populate_technology_row, technology_icon_keys
            self.selected_project_kind_icon.setPixmap(brand_icon(kind_mark, icon_color).pixmap(15, 15))
            self.selected_project_repository_icon.setPixmap(brand_icon('github', icon_color).pixmap(15, 15))
            self.selected_project_kind.setText(
                'Tarayıcı eklentisi' if project.get('kind') == 'extension' else 'Windows uygulaması')
            self.selected_project_technology.setText(technology)
            if technology_icon_keys(technology):
                populate_technology_row(
                    self.selected_project_technology_inline, technology, size=15,
                    max_parts=3, label_object_name='registeredSelectedProjectMeta',
                )
                self.selected_project_technology_inline.setToolTip(technology)
                self.selected_project_technology_inline.show()
                self.selected_project_technology.hide()
                self.selected_project_technology_icon.hide()
            else:
                self.selected_project_technology_inline.hide()
                self.selected_project_technology.show()
                self.selected_project_technology_icon.setPixmap(brand_icon('fingerprint', icon_color).pixmap(15, 15))
                self.selected_project_technology_icon.show()
            self.selected_project_repository.setText(repository)
            self.selected_project_repository.setToolTip(repository)
            self.selected_project_hint.setText(message)
            self.selected_project_hint.setToolTip(message)
            self.selected_project_hint.setVisible(bool(message))
        else:
            self.selected_project_icon.clear()
            for label in (self.selected_project_title, self.selected_project_kind,
                          self.selected_project_technology, self.selected_project_repository):
                label.clear()
            self.selected_project_hint.clear()
            self.selected_project_hint.hide()
            self.selected_project_technology_inline.hide()

    def clear_project_selection(self):
        """Explicitly dismiss details without modifying the saved registry."""
        self.projects.setCurrentRow(-1)
        self.projects.clearSelection()
        self._project_selection_changed(None, None)

    def apply_execution_mode(self, mode):
        """Expert stage visibility is controlled by the shared navigation."""
        return

    def eventFilter(self, watched, event):
        from shiboken6 import isValid
        if hasattr(self, 'project_scroll') and isValid(self.project_scroll):
            if watched is self.project_scroll.viewport():
                if event.type() in (QEvent.Resize, QEvent.Show):
                    QTimer.singleShot(0, self._reflow_project_actions)
                elif event.type() == QEvent.MouseButtonPress and event.button() == Qt.LeftButton:
                    self.clear_project_selection()
            elif watched in (self.project_count, self.project_columns_header) and event.type() == QEvent.MouseButtonPress:
                self.clear_project_selection()
        return super().eventFilter(watched, event)

    @staticmethod
    def _move_grid_widgets(layout, widgets, positions):
        """Relocate existing widgets without destroying their Qt connections."""
        for widget in widgets:
            layout.removeWidget(widget)
        for widget, (row, column, row_span, column_span) in zip(widgets, positions):
            layout.addWidget(widget, row, column, row_span, column_span)

    def _reflow_project_actions(self):
        """Switch complete layouts instead of squeezing the wide layout.

        The outer scroll viewport (not the physical desktop screen) controls
        breakpoints because the navigation sidebar takes significant width.
        """
        from shiboken6 import isValid
        if not isValid(self) or not isValid(self.project_scroll):
            return
        width = max(0, self.project_scroll.viewport().width())
        # A horizontal card needs room for *both* the icon/facts and four
        # readable actions, rather than only room for four buttons.
        from registered_card_breakpoints import card_layout_for_width
        horizontal_card, columns = card_layout_for_width(width)
        state = (horizontal_card, columns)
        if getattr(self, '_project_card_layout_state', None) != state:
            self._project_card_layout_state = state
            for cell in self.project_action_cells:
                self.project_actions.removeWidget(cell)
            for index, cell in enumerate(self.project_action_cells):
                self.project_actions.addWidget(cell, index // columns, index % columns)
            for column in range(4):
                self.project_actions.setColumnStretch(column, 1 if column < columns else 0)
                self.project_actions.setColumnMinimumWidth(column, 0)
            self.project_actions.setVerticalSpacing(6)
            layout = self.selected_project_panel.layout()
            layout.setDirection(QHBoxLayout.LeftToRight if horizontal_card else QHBoxLayout.TopToBottom)
            self.selected_project_separator.setVisible(horizontal_card)
            # In stacked mode, the entire card width belongs to its facts.
            self.selected_project_details.setMinimumWidth(0)
            self.project_actions_container.setMinimumWidth(0)
            # Never cap the stacked action strip. One/two-column
            # layouts occupy the full card width, with their own inset cells.
            self.project_actions_container.setMaximumWidth(16777215)
        # Keep the category tabs compact; move sorting to its own line when
        # it would otherwise compress the available category controls.
        toolbar_mode = 2 if width >= 850 else 1 if width >= 540 else 0
        if getattr(self, '_project_toolbar_mode', None) != toolbar_mode:
            self._project_toolbar_mode = toolbar_mode
            controls = self.project_filter_cells + [self.project_sort]
            if toolbar_mode == 2:
                positions = [(0, i, 1, 1) for i in range(4)]
            elif toolbar_mode == 1:
                positions = [(0, i, 1, 1) for i in range(3)] + [(1, 0, 1, 3)]
            else:
                positions = [(0, 0, 1, 1), (0, 1, 1, 1),
                             (1, 0, 1, 1), (1, 1, 1, 1)]
            self._move_grid_widgets(self.project_filter_row, controls, positions)
            self.project_filter_row.setColumnStretch(3, 0)
            self.project_filter_row.setColumnStretch(4, 1 if toolbar_mode == 2 else 0)
        search_mode = 2 if width >= 780 else 1 if width >= 490 else 0
        if getattr(self, '_project_search_mode', None) != search_mode:
            self._project_search_mode = search_mode
            controls = [self.project_filter, self.project_technology, self.project_add_button]
            if search_mode == 2:
                positions = [(0, 0, 1, 1), (0, 1, 1, 1), (0, 2, 1, 1)]
            elif search_mode == 1:
                positions = [(0, 0, 1, 2), (1, 0, 1, 1), (1, 1, 1, 1)]
            else:
                positions = [(0, 0, 1, 2), (1, 0, 1, 2), (2, 0, 1, 2)]
            self._move_grid_widgets(self.project_search_row, controls, positions)
            self.project_search_row.setColumnStretch(0, 1)
            self.project_search_row.setColumnStretch(1, 1 if search_mode != 2 else 0)
        self._set_last_checked_visibility(width)

    def _set_last_checked_visibility(self, width):
        """Show factual last source inspection only where six columns fit."""
        show = width >= 1110
        if hasattr(self, 'project_last_checked_header'):
            self.project_last_checked_header.setVisible(show)
        for row in range(self.projects.count()):
            widget = self.projects.itemWidget(self.projects.item(row))
            if widget is not None:
                value = widget.findChild(QLabel, 'registeredApplicationLastChecked')
                if value is not None:
                    value.setVisible(show)

    def _set_project_category(self, category):
        self._project_category = category
        for key, button in self.project_category_buttons.items():
            button.setChecked(key == category)
        self._filter_projects()

    def _rebuild_project_list(self, *_):
        if hasattr(self, 'projects') and hasattr(self, 'project_sort'):
            self.refresh()

    def _refresh_technology_choices(self):
        """Only expose technologies actually present in registered source evidence."""
        previous = self.project_technology.currentData()
        technologies = sorted({str((p.get('source_facts') or {}).get('technology', '')).strip()
                               for p in self.items if isinstance(p.get('source_facts'), dict)} - {''},
                              key=str.casefold)
        self.project_technology.blockSignals(True)
        self.project_technology.clear()
        self.project_technology.addItem('Tüm teknolojiler', '')
        for technology in technologies:
            self.project_technology.addItem(technology, technology)
        index = self.project_technology.findData(previous)
        self.project_technology.setCurrentIndex(index if index >= 0 else 0)
        self.project_technology.blockSignals(False)

    def _filter_projects(self, query=None):
        from registered_app_view import project_matches
        needle = self.project_filter.text() if hasattr(self, 'project_filter') else ''
        technology = self.project_technology.currentData() if hasattr(self, 'project_technology') else ''
        visible_groups = set()
        current = self.projects.currentItem()
        current_id = current.data(Qt.UserRole) if current is not None else None
        for row in range(self.projects.count()):
            item = self.projects.item(row)
            app_id = item.data(Qt.UserRole)
            if not app_id:
                continue
            project = next((p for p in self.items if p['id'] == app_id), None)
            show = bool(project and project_matches(project, needle,
                                                    self._project_category, technology or ''))
            item.setHidden(not show)
            if show:
                visible_groups.add('extension' if project.get('kind') == 'extension' else 'windows')
            elif current_id == app_id:
                self.projects.setCurrentRow(-1)
                self.projects.clearSelection()
        for row in range(self.projects.count()):
            item = self.projects.item(row)
            if not item.data(Qt.UserRole):
                item.setHidden(item.data(Qt.UserRole + 1) not in visible_groups)

    def add_from_github(self):
        if getattr(self, '_github_worker', None) is not None:
            return
        self._github_worker = GithubRepositoryWorker(self)
        self._github_auto_sync = False
        self._github_worker.completed.connect(self._github_repositories_ready)
        self._github_worker.finished.connect(self._github_worker_finished)
        self._github_worker.start()

    def sync_github_repositories(self):
        """Refresh registry from the authenticated account without blocking Qt."""
        if getattr(self, '_github_worker', None) is not None:
            return
        self._github_worker = GithubRepositoryWorker(self)
        self._github_auto_sync = True
        self._github_worker.completed.connect(self._github_repositories_ready)
        self._github_worker.finished.connect(self._github_worker_finished)
        self._github_worker.start()

    def _github_worker_finished(self):
        self._github_worker = None

    def _github_repositories_ready(self, repos, error):
        try:
            if error:
                if getattr(self, '_github_auto_sync', False):
                    self.project_count.setToolTip('GitHub eşitlemesi başarısız: ' + error)
                    return
                raise ValueError(error)
            if getattr(self, '_github_auto_sync', False):
                from github_application_registry import sync_discovered
                before_records = [(p['id'], p.get('kind')) for p in self.items]
                new_records = sync_discovered(self.registry, repos)
                self.refresh()
                if new_records or before_records != [(p['id'], p.get('kind')) for p in self.items]:
                    self._sync_host_projects()
                self._queue_metadata_warmup()
                return
            if hasattr(self.host, '_append_log'):
                self.host._append_log(f'GITHUB_REPOSITORIES_LISTED={len(repos)}')
            from github_sync import REPOSITORIES
            stored = {p.get('repository', '').casefold() for p in self.items}
            candidates = [p for p in repos if p['repository'].casefold() not in stored]
            if not candidates:
                QMessageBox.information(self, 'Projelerim', 'Eklenebilecek yeni GitHub deposu bulunamadı.')
                return
            dialog = QDialog(self)
            dialog.setWindowTitle('GitHub hesabımdan ekle')
            dialog.resize(640, 440)
            layout = QVBoxLayout(dialog)
            search = QLineEdit()
            search.setPlaceholderText('Depolarda ara veya filtrele...')
            layout.addWidget(search)
            chooser = QListWidget()
            chooser.setSelectionMode(QAbstractItemView.ExtendedSelection)
            for repo in candidates:
                item = QListWidgetItem(repo['repository'] + (' · Özel' if repo['private'] else ' · Herkese açık'))
                item.setData(Qt.UserRole, repo)
                chooser.addItem(item)
            layout.addWidget(chooser)
            def filter_items(value):
                for index in range(chooser.count()):
                    chooser.item(index).setHidden(value.casefold() not in chooser.item(index).text().casefold())
            search.textChanged.connect(filter_items)
            buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
            buttons.accepted.connect(dialog.accept)
            buttons.rejected.connect(dialog.reject)
            layout.addWidget(buttons)
            if dialog.exec() != QDialog.Accepted:
                return
            from project_registry import save_project
            added = 0
            from github_application_registry import set_hidden
            used_names = {p['name'].casefold() for p in self.items}
            for item in chooser.selectedItems():
                repo = item.data(Qt.UserRole)
                slug = re.sub(r'[^a-z0-9]+', '-', repo['repository'].lower()).strip('-')
                from project_display_names import readable_name
                suggested_name = readable_name(repo['name'])
                display_name = suggested_name if suggested_name.casefold() not in used_names else repo['repository']
                try:
                    record = {'id': 'gh-' + slug, 'name': display_name,
                                 'repository': repo['repository'], 'source_type': 'github',
                                 'kind': __import__('github_application_registry').discovered_kind(repo) or 'windows',
                                 'logo': None, 'auto_name': True,
                                 'registration_source': 'manual'}
                    save_project(self.registry, record)
                    set_hidden(self.registry, repo['repository'], False)
                    used_names.add(display_name.casefold())
                    self._fetch_logo(record)
                    self._fetch_source_facts(record)
                    added += 1
                except ValueError as exc:
                    if hasattr(self.host, '_append_log'):
                        self.host._append_log('PROJE_EKLENEMEDI=' + str(exc))
            self.refresh()
            if added:
                self._sync_host_projects()
            QMessageBox.information(self, 'Projelerim', f'{added} GitHub deposu kaydedildi.')
        except (ValueError, OSError) as exc:
            QMessageBox.warning(self, 'GitHub bağlantısı', str(exc))

    def package_selected(self):
        try:
            project = self.selected()
            source = (project.get('source_path') if project.get('source_type') == 'local'
                      else project.get('repository'))
            if not source:
                raise ValueError('Kayıtlı kaynak adresi bulunamadı')
            if project.get('source_type') == 'local' and not Path(source).exists():
                raise ValueError('Yerel kaynak taşınmış veya silinmiş; yeni konumunu seçin.')
            self.host._project_package_source_pending = source
            self.host._open_generic_package()
        except (ValueError, OSError) as exc:
            QMessageBox.warning(self, 'Paket hazırla', str(exc))

    def add_local(self):
        choice = QMessageBox.question(self, 'Yerel proje ekle',
            'Kaynak arşivi seçilsin mi? Hayır seçerseniz proje klasörü seçilir.',
            QMessageBox.Yes | QMessageBox.No | QMessageBox.Cancel)
        if choice == QMessageBox.Cancel:
            return
        if choice == QMessageBox.Yes:
            path, _ = QFileDialog.getOpenFileName(self, 'Proje arşivini seç', '', 'Kaynak arşivi (*.zip *.rar *.7z)')
        else:
            path = QFileDialog.getExistingDirectory(self, 'Proje klasörünü seç')
        if not path:
            return
        from hashlib import sha256
        from project_registry import save_project
        from local_source_prepare import _path_has_link_component
        try:
            source = Path(path).absolute()
            if _path_has_link_component(source):
                raise ValueError('Kaynak yolu bağlantı içeremez.')
            name = source.stem if source.is_file() else source.name
            slug = 'local-' + sha256(str(source).casefold().encode('utf-8')).hexdigest()[:16]
            saved = save_project(self.registry, {'id': slug, 'name': name,
                           'repository': str(source), 'source_path': str(source),
                           'source_type': 'local', 'kind': 'windows', 'app_id': slug,
                           'auto_name': True})
            self.refresh()
            self._sync_host_projects()
            self._fetch_source_facts(saved)
        except (ValueError, OSError) as exc:
            QMessageBox.warning(self, 'Yerel proje kaydı', str(exc))

    def refresh(self):
        from registered_project_sync import cached_logo, project_display
        from registered_app_view import sort_projects
        self.items = sort_projects([
            {**p, 'logo': cached_logo(p),
             'display_name': project_display(p)['name'],
             'source_facts': project_display(p)['source_facts']}
            for p in load(self.registry)
        ], self.project_sort.currentData() or 'name')
        self._refresh_technology_choices()
        previous = self.projects.currentItem()
        selected_id = previous.data(Qt.UserRole) if previous is not None else None
        self.projects.clear()
        self._displayed_project_ids = []
        last_group = None
        for p in self.items:
            group_key = 'extension' if p.get('kind') == 'extension' else 'windows'
            if group_key != last_group:
                title = 'Eklentiler' if group_key == 'extension' else 'Windows uygulamaları'
                heading = QListWidgetItem()
                heading.setData(Qt.UserRole + 1, group_key)
                heading.setFlags(Qt.NoItemFlags)  # Non-selectable section label.
                heading.setSizeHint(QSize(0, 28))
                self.projects.addItem(heading)
                label = QLabel(title)
                label.setObjectName('registeredApplicationGroupHeading')
                label.setContentsMargins(9, 5, 0, 0)
                self.projects.setItemWidget(heading, label)
                self._displayed_project_ids.append(None)
                last_group = group_key
            kind = p.get('kind', 'windows')
            icon = make_app_icon(p['display_name'], p['id'], kind=kind, logo_path=p.get('logo'))
            item = QListWidgetItem()
            item.setData(Qt.UserRole, p['id'])
            item.setSizeHint(QSize(0, 38))
            facts = p.get('source_facts') or {}
            summary = [p['display_name'], application_kind_text(kind), p['repository']]
            if isinstance(facts, dict):
                summary.extend(str(facts[key]) for key in ('technology', 'version', 'publisher')
                               if isinstance(facts.get(key), str) and facts[key])
            item.setToolTip('\n'.join(summary))
            self.projects.addItem(item)
            self.projects.setItemWidget(item, self._project_row(p, icon))
            self._displayed_project_ids.append(p['id'])
        windows_count = sum(p.get('kind') != 'extension' for p in self.items)
        self.project_category_buttons['all'].setText(f'Tümü ({len(self.items)})')
        self.project_category_buttons['windows'].setText(f'Windows ({windows_count})')
        self.project_category_buttons['extension'].setText(f'Eklenti ({len(self.items) - windows_count})')
        self.project_count.setText(
            f'Windows uygulamaları: {windows_count} · Eklentiler: {len(self.items) - windows_count}')
        self._filter_projects(self.project_filter.text())
        self._reflow_project_actions()
        if selected_id and selected_id in self._displayed_project_ids:
            index = self._displayed_project_ids.index(selected_id)
            if not self.projects.item(index).isHidden():
                self.projects.setCurrentRow(index)
                # Keep the previously selected project in view after a catalog refresh.
                self.projects.scrollToItem(self.projects.item(index))
            else:
                self.projects.setCurrentRow(-1)
        else:
            self.projects.setCurrentRow(-1)
        self._project_selection_changed(self.projects.currentItem(), None)
        if hasattr(self.host, 'log'):
            self._sync_host_projects()

    def _project_row(self, project, icon, *, alternate=False, group_label=''):
        """Keep row fields aligned with the application list headings."""
        row = QWidget(self.projects)
        row.setObjectName('registeredApplicationRow')
        row.setAttribute(Qt.WA_StyledBackground, True)
        row.setProperty('selected', False)
        row.setProperty('alternate', bool(alternate))
        row.setAttribute(Qt.WA_TransparentForMouseEvents, True)
        layout = QHBoxLayout(row)
        layout.setContentsMargins(8, 3, 8, 3)
        layout.setSpacing(10)
        app_cell = QWidget(row)
        app_cell.setObjectName('registeredApplicationNameCell')
        app_layout = QHBoxLayout(app_cell)
        app_layout.setContentsMargins(0, 0, 0, 0)
        app_layout.setSpacing(9)
        app_icon = QLabel(app_cell)
        app_icon.setObjectName('registeredApplicationIcon')
        app_icon.setFixedSize(20, 20)
        app_icon.setPixmap(icon.pixmap(19, 19))
        app_layout.addWidget(app_icon)
        app_name = QLabel(project.get('display_name') or project['name'], app_cell)
        app_name.setObjectName('registeredApplicationName')
        app_name.setToolTip(project.get('display_name') or project['name'])
        app_name.setMinimumWidth(0)
        app_name.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        app_layout.addWidget(app_name, 1)
        source_facts = project.get('source_facts') or {}
        kind_label = QLabel(row)
        kind_label.setObjectName('registeredApplicationKind')
        kind_label.setAlignment(Qt.AlignCenter)
        dark = getattr(getattr(getattr(self, 'host', None), 'theme', None), 'currentIndex', lambda: 0)() == 0
        set_application_kind_icon(kind_label, project.get('kind'), dark=dark)
        from packpilot_core.ui.technology_icons import populate_technology_row
        technology = str(source_facts.get('technology') or '') if isinstance(source_facts, dict) else ''
        tech_cell = QWidget(row)
        tech_cell.setObjectName('registeredApplicationTechnologyCell')
        tech_cell.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        tech_cell.setStyleSheet('QWidget#registeredApplicationTechnologyCell, QLabel { background: transparent; border: none; }')
        tech_layout = QHBoxLayout(tech_cell)
        tech_layout.setContentsMargins(0, 0, 0, 0)
        tech_layout.setSpacing(4)
        tech_badges = QWidget(tech_cell)
        tech_badges.setObjectName('registeredApplicationTechnologyBadges')
        tech_badges.setMinimumWidth(0)
        tech_badges.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        populate_technology_row(tech_badges, technology, size=15, max_parts=3, label_object_name='registeredApplicationTechnology')
        tech_layout.addWidget(tech_badges, 1)
        # Keep the canonical plain-text label for tests/accessibility/filtering.
        technology_label = QLabel(technology or '—', tech_cell)
        technology_label.setObjectName('registeredApplicationTechnology')
        technology_label.setToolTip(technology)
        technology_label.hide()
        tech_cell.setToolTip(technology)
        repository = project.get('repository', '') or 'Yerel kaynak'
        repo_label = QLabel(repository, row)
        repo_label.setObjectName('registeredApplicationMeta')
        repo_label.setToolTip(repository)
        from registered_app_view import project_version
        version = project_version(project)
        version_cell = QWidget(row)
        version_cell.setObjectName('registeredApplicationVersionCell')
        version_layout = QHBoxLayout(version_cell)
        version_layout.setContentsMargins(0, 0, 0, 0)
        version_layout.setSpacing(0)
        version_label = QLabel(version or '—', version_cell)
        version_label.setObjectName('registeredApplicationVersion')
        version_label.setAlignment(Qt.AlignCenter)
        version_label.setProperty('hasVersion', bool(version))
        # Dynamic property selectors need an explicit first polish for rows
        # created after the main stylesheet has already been installed.
        version_label.style().unpolish(version_label)
        version_label.style().polish(version_label)
        version_label.setSizePolicy(QSizePolicy.Fixed, QSizePolicy.Fixed)
        version_layout.addWidget(version_label, 0, Qt.AlignLeft | Qt.AlignVCenter)
        version_layout.addStretch(1)
        version_label.setToolTip('Kaynakta bildirilen sürüm (paket hedef sürümü değildir)' if version else 'Sürüm henüz okunmadı')
        checked = str(project.get('source_checked_at') or '')
        last_checked_label = QLabel(checked[:16].replace('T', ' ') if checked else '—', row)
        last_checked_label.setObjectName('registeredApplicationLastChecked')
        last_checked_label.setToolTip('Kaynak en son başarıyla incelendi (UTC)' if checked else 'Henüz başarılı kaynak incelemesi kaydedilmedi')
        for widget, (_, stretch) in zip((app_cell, kind_label, tech_cell, repo_label, version_cell, last_checked_label), PROJECT_COLUMNS):
            widget.setMinimumWidth(0)
            widget.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
            layout.addWidget(widget, stretch)
        row.setMinimumWidth(0)
        row.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        return row

    def update_registered_source_display(self, app, project):
        """Refresh visible source facts without resetting app selection or mode."""
        from registered_project_sync import cached_logo
        for index, item in enumerate(self.items):
            if item.get('id') != app:
                continue
            updated = {**item, 'source_facts': project.get('source_facts', {}),
                       'logo': cached_logo(project)}
            self.items[index] = updated
            self._refresh_technology_choices()
            list_row = self._displayed_project_ids.index(app) if app in self._displayed_project_ids else -1
            row = self.projects.itemWidget(self.projects.item(list_row)) if list_row >= 0 else None
            if row is None:
                return
            label = row.findChild(QLabel, 'registeredApplicationKind')
            technology_label = row.findChild(QLabel, 'registeredApplicationTechnology')
            icon_label = row.findChild(QLabel, 'registeredApplicationIcon')
            facts = updated.get('source_facts') or {}
            if label is not None:
                dark = getattr(getattr(self.host, 'theme', None), 'currentIndex', lambda: 0)() == 0
                set_application_kind_icon(label, updated.get('kind'), dark=dark)
            if technology_label is not None:
                technology = str(facts.get('technology') or '')
                technology_label.setText(technology or '—')
                technology_label.setToolTip(technology)
                tech_badges = row.findChild(QWidget, 'registeredApplicationTechnologyBadges')
                if tech_badges is not None:
                    from packpilot_core.ui.technology_icons import populate_technology_row
                    populate_technology_row(tech_badges, technology, size=15, max_parts=3, label_object_name='registeredApplicationTechnology')
                    parent_cell = row.findChild(QWidget, 'registeredApplicationTechnologyCell')
                    if parent_cell is not None:
                        parent_cell.setToolTip(technology)
            version_label = row.findChild(QLabel, 'registeredApplicationVersion')
            if version_label is not None:
                from registered_app_view import project_version
                new_version = project_version(updated)
                version_label.setText(new_version or '—')
                version_label.setAlignment(Qt.AlignCenter)
                version_label.setProperty('hasVersion', bool(new_version))
                version_label.style().unpolish(version_label)
                version_label.style().polish(version_label)
            checked_label = row.findChild(QLabel, 'registeredApplicationLastChecked')
            if checked_label is not None:
                checked = str(updated.get('source_checked_at') or '')
                checked_label.setText(checked[:16].replace('T', ' ') if checked else '—')
            if icon_label is not None:
                icon = make_app_icon(updated['name'], app, kind=updated.get('kind', 'windows'),
                                     logo_path=updated.get('logo'))
                icon_label.setPixmap(icon.pixmap(19, 19))
            current = self.projects.currentItem()
            if current is not None and current.data(Qt.UserRole) == app:
                self._project_selection_changed(current, None)
            self._filter_projects()
            self.projects.item(list_row).setToolTip('\n'.join(
                [updated['name'], application_kind_text(updated.get('kind')), updated.get('repository', ''),
                 str(facts.get('technology', '')), str(facts.get('version', '')),
                 str(facts.get('publisher', ''))]))
            return

    def selected(self):
        current = self.projects.currentItem()
        app_id = current.data(Qt.UserRole) if current is not None else None
        project = next((p for p in self.items if p['id'] == app_id), None)
        if project is None:
            raise ValueError('Bir uygulama seçin')
        return project

    def fields(self, old=None):
        old = old or {}
        result = {}
        for key, title in [('id', 'Kısa kimlik'), ('name', 'Proje adı'), ('repository', 'GitHub owner/repo')]:
            if key == 'id' and old:
                result[key] = old[key]; continue
            text, ok = QInputDialog.getText(self, title, title, text=old.get(key, ''))
            if not ok:
                return None
            result[key] = text
        kind, ok = QInputDialog.getItem(self, 'Tür', 'Proje türü', ['windows', 'extension'], 1 if old.get('kind') == 'extension' else 0, False)
        if not ok:
            return None
        logo_path = old.get('logo')
        # Logo GitHub'dan otomatik alınır; eski elle seçilmiş kayıtlar korunur.
        return {**old, **result, 'kind': kind, 'logo': logo_path, 'kind_customized': True,
                'registration_source': 'manual',
                'name_customized': not old or old.get('name_customized', False) or result['name'] != old.get('name'),
                'auto_name': False if result['name'] != old.get('name') else old.get('auto_name', False)}

    def add(self):
        try:
            data = self.fields()
            if data:
                save_project(self.registry, data)
                if data.get('source_type', 'github') == 'github':
                    from github_application_registry import set_hidden
                    set_hidden(self.registry, data['repository'], False)
                self.refresh(); self._sync_host_projects(); self._fetch_logo(data); self._fetch_source_facts(data)
        except (ValueError, OSError) as exc:
            QMessageBox.warning(self, 'Proje kaydı', str(exc))

    def edit(self):
        try:
            current = self.selected()
            data = self.fields(current)
            if data:
                save_project(self.registry, data, replace=True)
                if current.get('source_type', 'github') == 'github' and current.get('repository') != data.get('repository'):
                    from github_application_registry import set_hidden
                    set_hidden(self.registry, current['repository'], True)
                    if data.get('source_type', 'github') == 'github':
                        set_hidden(self.registry, data['repository'], False)
                self.refresh(); self._sync_host_projects(); self._fetch_logo(data); self._fetch_source_facts(data)
        except (ValueError, OSError) as exc:
            QMessageBox.warning(self, 'Proje kaydı', str(exc))

    def refresh_selected_source(self):
        try:
            project = self.selected()
        except ValueError:
            return
        identity = (project['id'], project['repository'])
        self._source_refresh_status[identity] = (True, 'Kaynak bilgileri güncelleniyor…')
        self._show_source_refresh_status(identity)
        self._fetch_source_facts(project)

    def _show_source_refresh_status(self, identity):
        current = self.projects.currentItem()
        if current is not None and current.data(Qt.UserRole) == identity[0]:
            self._project_selection_changed(current, None)

    def _queue_metadata_warmup(self):
        """Refresh project identity at launch without blocking the interface.

        Auto-discovery only registers private repositories, but metadata for
        manually registered public repositories must also be refreshed.
        Cached hints are displayed immediately until GitHub responds.
        """
        known = {(p['id'], p['repository']) for p in self._metadata_pending}
        for project in load(self.registry):
            if project.get('source_type') != 'github' or not project.get('enabled', True):
                continue
            identity = (project['id'], project['repository'])
            if identity not in known and identity not in self._metadata_checked:
                self._metadata_pending.append(project)
                known.add(identity)
        self._pump_metadata_warmup()

    def _pump_metadata_warmup(self):
        # Limit network workers; accounts with many repos must not start a
        # thread per application simultaneously or stall UI startup.
        while self._metadata_pending and (sum(w.isRunning() for w in self._source_workers)
                                            + sum(w.isRunning() for w in self._logo_workers)) < 3:
            project = self._metadata_pending.pop(0)
            try:
                current = next((p for p in load(self.registry) if p['id'] == project['id']), None)
                if current is None or current.get('repository') != project['repository']:
                    continue
                identity = (current['id'], current['repository'])
                if identity in self._metadata_checked:
                    continue
                self._metadata_checked.add(identity)
                self._fetch_source_facts(current)
            except (OSError, ValueError):
                continue

    def _fetch_source_facts(self, project):
        if any((w.project.get('id'), w.project.get('repository')) == (project['id'], project['repository'])
               for w in self._source_workers):
            return
        worker = RegisteredSourceRefreshWorker(project)
        self._source_workers.append(worker)
        worker.completed.connect(self._source_facts_ready)
        worker.finished.connect(lambda w=worker: (self._source_workers.remove(w)
                                if w in self._source_workers else None, self._pump_metadata_warmup()))
        worker.start()

    def _source_facts_ready(self, slug, repository, facts, error):
        # Reject stale workers after a project was removed or its repo changed.
        identity = (slug, repository)
        message = error
        try:
            projects = load(self.registry)
            project = next((item for item in projects if item['id'] == slug), None)
            if project is None or project.get('repository') != repository:
                self._source_refresh_status.pop(identity, None)
                return
            if error:
                return
            facts = dict(facts)
            icon_data = facts.pop('_icon_bytes', None)
            icon_hint = facts.get('icon')
            if not facts:
                message = 'Kaynakta gösterilebilecek proje bilgisi bulunamadı.'
                return
            # Infer project type only from a verified, fresh repository preview;
            # never replace a user choice for already cached registrations.
            changes = {'source_facts': facts}
            # Only pin a missing app_id automatically. When an existing app_id
            # differs from the refreshed source (e.g. Python -> Rust/Tauri rewrite),
            # require explicit operator approval before migrating the registered app_id.
            allow_app_id_migration = False
            new_fact_app_id = facts.get('app_id').strip() if isinstance(facts.get('app_id'), str) else ''
            old_app_id = project.get('app_id').strip() if isinstance(project.get('app_id'), str) else ''
            if not old_app_id and new_fact_app_id:
                changes['app_id'] = new_fact_app_id
            elif old_app_id and new_fact_app_id and old_app_id != new_fact_app_id:
                answer = QMessageBox.question(
                    self, 'Uygulama kimliği (AppId) değişikliği',
                    f"{project['name']} deposunun kaynak kimliği değişmiş:\n\n"
                    f"Kayıtlı AppId: {old_app_id}\n"
                    f"Yeni kaynak AppId: {new_fact_app_id}\n\n"
                    'Yeni kimlik onaylanıp kaynak bilgileri güncellensin mi?\n'
                    '(Eski AppId ile kurulu sürümler için ayrı yükseltme/anahtar geçişi gerekebilir.)',
                    QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                    QMessageBox.StandardButton.No)
                if answer != QMessageBox.StandardButton.Yes:
                    message = 'Kayıtlı AppId ile kaynak kimliği uyuşmuyor; güncelleme onaylanmadı.'
                    return
                changes['app_id'] = new_fact_app_id
                if isinstance(project.get('source_preview'), dict) and project['source_preview'].get('app_id') == old_app_id:
                    updated_preview = dict(project['source_preview'])
                    updated_preview['app_id'] = new_fact_app_id
                    changes['source_preview'] = updated_preview
                allow_app_id_migration = True
            if (icon_hint and icon_data
                    and (not project.get('logo') or project.get('logo_source'))):
                try:
                    icon_path = store_logo(slug, icon_hint, icon_data)
                except OSError:
                    icon_path = None
                if icon_path:
                    changes.update(logo=icon_path, logo_source=icon_hint)
            from project_display_names import sourced_name
            other_names = (item['name'] for item in projects if item['id'] != slug)
            native_name = sourced_name(project, facts, other_names)
            if native_name:
                changes['name'] = native_name
                changes['auto_name'] = True
            if (not project.get('source_facts') and not project.get('kind_customized')
                    and facts.get('kind') in ('windows', 'extension')):
                changes['kind'] = facts['kind']
            # A fresh polling timestamp is not a metadata change. Preserve the
            # previous stamp when the verified identity and source facts match.
            if all(project.get(key) == value for key, value in changes.items()):
                message = 'Kaynak bilgileri zaten güncel.'
                return
            changes['source_checked_at'] = datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%MZ')
            updated = save_project(
                self.registry, {**project, **changes},
                replace=True, allow_app_id_migration=allow_app_id_migration)
            if (native_name or updated['kind'] != project['kind']
                    or self.project_sort.currentData() == 'version'):
                self.refresh()
                self._sync_host_projects()
            else:
                self.update_registered_source_display(slug, updated)
            self._sync_display_record(updated)
            # Replace a stale auto-cached icon when a newer source declaration
            # points at a different asset (not a user-selected external logo).
            if (project.get('source_type') == 'github'
                    and 'logo' not in changes and icon_hint and icon_hint != project.get('logo_source')
                    and (not project.get('logo') or project.get('logo_source'))):
                self._fetch_logo({**updated, 'logo_source': icon_hint}, force=True)
            message = 'Kaynak bilgileri güncellendi.'
        except (ValueError, OSError) as exc:
            message = f'Kaynak bilgileri kaydedilemedi: {exc}'
        finally:
            if self._source_refresh_status.get(identity, (False, ''))[0]:
                self._source_refresh_status[identity] = (False, message)
                self._show_source_refresh_status(identity)

    def _fetch_logo(self, project, *, force=False):
        if project.get('source_type') == 'local':
            return
        if not force and project.get('logo') and Path(project['logo']).is_file():
            return
        if any(w.project.get('id') == project.get('id') and w.isRunning()
               for w in self._logo_workers):
            return
        worker = LogoFetchWorker(project)
        self._logo_workers.append(worker)
        worker.completed.connect(self._logo_ready)
        worker.finished.connect(lambda w=worker: (self._logo_workers.remove(w) if w in self._logo_workers else None, self._pump_metadata_warmup()))
        worker.start()

    def _logo_ready(self, slug, repository, preferred, icon_path):
        if not icon_path:
            return  # Keep the generated monogram if GitHub has no usable image.
        try:
            current = next((p for p in load(self.registry) if p['id'] == slug), None)
            if (current and current.get('repository') == repository
                    and not (current.get('logo') and Path(current['logo']).is_file()
                             and not current.get('logo_source'))):
                updated = save_project(self.registry, {**current, 'logo': icon_path,
                    'logo_source': preferred or 'github-discovered'}, replace=True)
                self.update_registered_source_display(slug, updated)
                self._sync_display_record(updated)
        except (OSError, ValueError):
            pass

    def remove(self):
        try:
            project = self.selected()
            from github_application_registry import set_hidden
            remove_project(self.registry, project['id'])
            if project.get('source_type') == 'github':
                set_hidden(self.registry, project['repository'], True)
            self.refresh()
            self._sync_host_projects()
        except (ValueError, OSError) as exc:
            QMessageBox.warning(self, 'Proje kaydı', str(exc))

    def toggle(self):
        try:
            data = self.selected()
            save_project(self.registry, {**data, 'enabled': not data['enabled']}, replace=True)
            self.refresh()
        except (ValueError, OSError) as exc:
            QMessageBox.warning(self, 'Proje kaydı', str(exc))

    def recipe(self):
        try:
            data = self.selected()
            engine, ok = QInputDialog.getItem(self, 'Tarif', 'Yöntem', ['python', 'powershell', 'npm'], 0, False)
            if not ok:
                return
            entry, ok = QInputDialog.getText(self, 'Tarif', 'Kaynak içindeki giriş dosyası')
            if ok:
                save_project(self.registry, {**data, 'recipe': {'engine': engine, 'entry': entry}}, replace=True)
        except (ValueError, OSError) as exc:
            QMessageBox.warning(self, 'Derleme tarifi', str(exc))

    def choose(self):
        path = QFileDialog.getExistingDirectory(self, 'İş klasörünü seç', str(self.root / 'Jobs'))
        if path:
            self.job.setText(path)

    def discover_job(self):
        try:
            from common_job_discovery import discover
            path = discover(self.root / 'Jobs', self.host.current_app(), self.host.version.text().strip())
            self.job.setText(str(path))
        except (ValueError, OSError) as exc:
            QMessageBox.warning(self, 'İş seçimi', str(exc))

    def refresh_job_status(self):
        if not self.job.text().strip():
            self.job_status.setText('İş seçilmedi'); return
        try:
            from common_job_workspace import state
            data = state(self.job.text())
            from packpilot_core.managed_workflow import STAGES as order
            from job_lock import operation_status
            lock_status = operation_status(self.job.text())
            completed = [step for step in order if step in data['steps']]
            next_step = next((step for step in order if step not in data['steps']), 'tüm kayıtlar mevcut')
            labels = {'source': 'Kaynak alma', 'test': 'Yerel test', 'build': 'Derleme', 'sign': 'İmzalama',
                      'draft': 'Taslak yayın', 'publish': 'Son yayın', 'remote_verify': 'Uzak dosya doğrulama'}
            from common_evidence_status import review_status
            package = review_status(self.job.text())['signed_package']
            package_label = '' if package['status'] == 'missing' else f" · Hazır paket: {package['status']}"
            self.job_status.setText(f"{data['owner']['app']} {data['owner']['version']} · kayıtlı aşama: {len(completed)}/{len(order)} · kayıt eksiği: {labels.get(next_step, next_step)}{package_label} · Kanıtlar yeniden doğrulanmalı{(' · İşlem kilidi incelemesi gerekli' if lock_status['marker_present'] else '')}")
        except (ValueError, OSError) as exc:
            self.job_status.setText(str(exc))

    def run(self, action):
        if not self.host._require_application():
            return
        app = self.host.current_app()
        command = [sys.executable, str(self.root / 'src' / 'release' / 'recovery_cli.py'), action]
        if action == 'source':
            command += ['--app', app, '--version', self.host.version.text().strip()]
        else:
            if not self.job.text().strip():
                QMessageBox.warning(self, 'İş seçimi', 'Önce iş klasörünü seçin.'); return
            try:
                from common_job_workspace import validate
                validate(self.job.text().strip(), app, self.host.version.text().strip() or None)
            except (ValueError, OSError) as exc:
                QMessageBox.warning(self, 'İş seçimi', str(exc)); return
            command += ['--job', self.job.text().strip()]
        if action == 'migration-review':
            directory = QFileDialog.getExistingDirectory(self, 'latest.json, versions.json ve latest.candidate.json bulunan yerel klasör')
            if not directory:
                return
            command += ['--metadata-dir', directory]
        if action in ('test', 'build'):
            command += ['--authorized']
        if action in ('sign', 'draft', 'verify-draft', 'publish', 'readiness', 'import-package'):
            path, _ = QFileDialog.getOpenFileName(self, 'Bağımsız güvenilir açık anahtar', '', 'Public PEM (*.pem)')
            if not path:
                return
            if action != 'import-package':
                command += ['--signing-config', str(Path.home() / '.paketleme-merkezi-signing.json')]
            command += ['--trusted-key', path]
        if action == 'import-package':
            artifact, _ = QFileDialog.getOpenFileName(
                self, 'Önceden imzalanmış Windows paketini seç', str(Path.home()),
                'Windows paketleri (*.exe)')
            if not artifact:
                return
            command += ['--artifact', artifact]
            receipt = Path(artifact).with_name(Path(artifact).name + '.receipt.json')
            if receipt.is_file() and not receipt.is_symlink():
                command += ['--receipt', str(receipt)]
        if action == 'draft':
            if QMessageBox.question(self, 'GitHub taslağı', 'Bu işin doğrulanmış dosyaları ortak yayın deposuna TASLAK olarak yüklensin mi?') != QMessageBox.Yes:
                return
            command += ['--authorized']
        if action == 'publish':
            try:
                from common_job_workspace import state
                from common_release_final import approval_text
                saved = state(self.job.text())['steps'].get('draft')
                if not saved:
                    raise ValueError('Önce doğrulanmış taslak gerekli')
                required = approval_text(saved['plan'])
                from release_preparation_dialog import ask_publication_approval
                approval, first_release = ask_publication_approval(self, required)
                if not approval:
                    return
                command += ['--approval', approval]
                if first_release:
                    command.append('--first-release')
                if QMessageBox.question(self, 'Geçici iş dosyaları', 'Yayın ve uzak dosyalar doğrulandıktan sonra yalnızca bu işin geçici dosyaları temizlensin mi?') == QMessageBox.Yes:
                    command += ['--clean']
            except (ValueError, OSError) as exc:
                QMessageBox.warning(self, 'Yayın', str(exc)); return
        self.host._launch(command, 'Yerel iş: ' + action,
                          workflow_stages=[f'Yerel iş adımını çalıştır ({action})'])

    def test_plan(self):
        try:
            from common_job_workspace import validate, state
            from windows_install_test_session import prepare
            path, _ = validate(self.job.text())
            built = state(path)['steps'].get('build')
            if not built:
                raise ValueError('Önce doğrulanmış Windows paketi oluşturun')
            data = prepare(path / 'output' / built['artifact'], built['receipt'])
            from recovery_storage import write
            target = path / ('windows-test-plan-' + data['session_id'] + '.json')
            write(target, data, exclusive=True)
            self.host.log.appendPlainText('Çalıştırılmamış Windows test planı: ' + str(target))
        except (ValueError, OSError) as exc:
            QMessageBox.warning(self, 'Windows test planı', str(exc))

    def observe(self):
        try:
            from windows_install_observation import observe
            name = self.host.app_choice.currentText()
            observation = observe(name)
            report = {'registry_observation': observation}
            if self.job.text().strip():
                try:
                    from common_job_workspace import validate, state
                    from windows_install_evidence import bind
                    path, _ = validate(self.job.text(), self.host.current_app())
                    built = state(path)['steps'].get('build')
                    if built:
                        report['package_binding'] = bind(path / 'output' / built['artifact'], built['receipt'], observation)
                except (ValueError, OSError) as exc:
                    report['binding_problem'] = str(exc)
            self.host.log.appendPlainText(json.dumps(report, ensure_ascii=False, indent=2))
        except (ValueError, OSError, RuntimeError) as exc:
            QMessageBox.warning(self, 'Kurulum gözlemi', str(exc))

    def test_results(self):
        filename, _ = QFileDialog.getOpenFileName(self, 'Yerel Windows test sonuçları JSON', '', 'JSON (*.json)')
        if not filename:
            return
        try:
            from common_job_workspace import validate, state
            from windows_install_test_results import review
            path, _ = validate(self.job.text())
            built = state(path)['steps'].get('build')
            if not built:
                raise ValueError('Doğrulanmış Windows paketi gerekli')
            result = review(path / 'output' / built['artifact'], built['receipt'], filename)
            self.host.log.appendPlainText(json.dumps(result, ensure_ascii=False, indent=2))
        except (ValueError, OSError) as exc:
            QMessageBox.warning(self, 'Windows sonuçları', str(exc))

    def trust_scan(self):
        folder = QFileDialog.getExistingDirectory(self, 'Kurulu uygulama veya güncelleyici kaynak klasörü')
        if not folder:
            return
        try:
            from updater_key_inventory import inventory
            from updater_trust_source_scan import scan
            from signing_manager import key_status
            registered = key_status(Path.home() / '.paketleme-merkezi-signing.json', self.host.current_app())
            keys = inventory(folder)
            for key in keys['keys']:
                key['matches_registered'] = bool(registered and key['fingerprint'] == registered['fingerprint'])
            self.host.log.appendPlainText(json.dumps({'public_keys': keys, 'source_hints': scan(folder)}, ensure_ascii=False, indent=2))
        except (ValueError, OSError) as exc:
            QMessageBox.warning(self, 'Güven anahtarı incelemesi', str(exc))
