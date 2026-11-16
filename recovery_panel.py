"""Desktop controls for persistent projects and one managed local job."""
import json
import re
import sys
from pathlib import Path
from PySide6.QtCore import QThread, Signal, Qt, QEvent, QTimer, QSize
from PySide6.QtWidgets import (QVBoxLayout, QHBoxLayout, QGridLayout, QGroupBox, QPushButton, QMenu,
    QLabel, QLineEdit, QFileDialog, QInputDialog, QMessageBox, QListWidget, QListWidgetItem, QScrollArea, QWidget, QTabWidget, QSizePolicy, QDialog, QDialogButtonBox, QAbstractItemView, QLayout, QStyledItemDelegate, QStyle, QStyleOptionViewItem)
from project_registry import load, save_project, remove_project
from app_badges import make_app_icon
from github_logo_cache import github_logo


class LogoFetchWorker(QThread):
    completed = Signal(str, str)

    def __init__(self, project):
        super().__init__()
        self.project = dict(project)

    def run(self):
        try:
            icon = github_logo(self.project['repository'], self.project['id'])
            self.completed.emit(self.project['id'], icon or '')
        except (OSError, ValueError, RuntimeError, TimeoutError, __import__('subprocess').SubprocessError):
            self.completed.emit(self.project['id'], '')



class GithubRepositoryWorker(QThread):
    completed = Signal(object, str)

    def run(self):
        from github_project_catalog import available_repositories
        try:
            self.completed.emit(available_repositories(), '')
        except (ValueError, OSError) as exc:
            self.completed.emit([], str(exc))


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
        self.root = Path(__file__).parent
        self.registry = self.root / 'local-state' / 'projects.json'
        self._logo_workers = []
        outer = QVBoxLayout(self)
        outer.setContentsMargins(4, 4, 4, 4)
        outer.setSpacing(10)
        summary = QLabel('Uygulama kayıtlarını buradan yönetin. Paket ve kaynak gönderimi Yayın Merkezi’ndedir.')
        summary.setWordWrap(True)
        outer.addWidget(summary)
        tabs = QTabWidget(self)
        self.tabs = tabs
        tabs.setObjectName('recoveryTabs')
        tabs.tabBar().hide()
        outer.addWidget(tabs, 1)

        project_tab = QWidget()
        project_layout = QVBoxLayout(project_tab)
        project_layout.setContentsMargins(14, 12, 14, 14)
        project_layout.setSpacing(10)
        back_row = QHBoxLayout()
        back_row.addStretch(1)
        self.projects_back_button = QPushButton('Uygulama ve depo yönetimine dön')
        self.projects_back_button.setObjectName('releaseReturnButton')
        from visual_identity import icon as navigation_icon
        dark = getattr(getattr(self.host, 'theme', None), 'currentIndex', lambda: 0)() == 0
        self.projects_back_button.setIcon(navigation_icon('back', '#cbd5e1' if dark else '#334155'))
        self.projects_back_button.setMinimumHeight(40)
        self.projects_back_button.clicked.connect(self._return_to_release_management)
        back_row.addWidget(self.projects_back_button)
        project_layout.addLayout(back_row)
        title = QLabel('Uygulamalarım')
        title.setObjectName('releaseChooserHeading')
        project_layout.addWidget(title)
        description = QLabel('Kayıtlı uygulamaları ve depo bağlantılarını yönetin.')
        description.setObjectName('releaseChooserSubtitle')
        description.setWordWrap(True)
        project_layout.addWidget(description)
        search_line = QHBoxLayout()
        search_line.setSpacing(8)
        self.project_filter = QLineEdit()
        self.project_filter.setPlaceholderText('Uygulamalarda ara...')
        self.project_filter.setFixedHeight(44)
        self.project_filter.textChanged.connect(self._filter_projects)
        search_line.addWidget(self.project_filter, 1)
        add_button = QPushButton('Uygulama ekle')
        add_button.setObjectName('primaryButton')
        add_button.setMinimumHeight(44)
        add_button.setMinimumWidth(148)
        add_menu = QMenu(add_button)
        for label, handler in (('GitHub hesabımdan', self.add_from_github),
                               ('Yerel klasör veya ZIP', self.add_local),
                               ('Depo adresiyle', self.add),
                               ('Kayıtlı kaynaklardan', self.add_known_source)):
            add_menu.addAction(label, handler)
        add_button.setMenu(add_menu)
        search_line.addWidget(add_button)
        project_layout.addLayout(search_line)
        self.project_count = QLabel('Kayıtlı uygulamalar · Listeden bir uygulama seçerek ayrıntıları ve depo işlemlerini yönetin.')
        self.project_count.setObjectName('subtitle')
        project_layout.addWidget(self.project_count)
        # Real column headings, not a concatenated 'name · kind · repo' line.
        # The row widgets below use exactly these relative widths.
        self.project_columns_header = QWidget()
        self.project_columns_header.setObjectName('registeredApplicationsHeader')
        columns_header_layout = QHBoxLayout(self.project_columns_header)
        columns_header_layout.setContentsMargins(14, 0, 14, 0)
        columns_header_layout.setSpacing(12)
        for caption, stretch in (('Uygulama Adı', 4), ('Türü', 2), ('Yayın Deposu', 5)):
            header = QLabel(caption)
            header.setObjectName('registeredApplicationsColumnLabel')
            header.setMinimumWidth(0)
            header.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Fixed)
            columns_header_layout.addWidget(header, stretch)
        project_layout.addWidget(self.project_columns_header)
        self.projects = QListWidget()
        self.projects.setObjectName('registeredApplicationsList')
        self.projects.setItemDelegate(_ApplicationListDelegate(self.projects))
        self.projects.setAlternatingRowColors(False)
        self.projects.setTextElideMode(Qt.ElideRight)
        self.projects.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.projects.setSpacing(5)
        self.projects.setUniformItemSizes(True)
        self.projects.setMinimumHeight(160)
        self.projects.setMaximumHeight(370)
        self.projects.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Preferred)
        project_layout.addWidget(self.projects)
        self.selected_project_hint = QLabel('İşlem yapmak için bir uygulama seçin.')
        self.selected_project_hint.setObjectName('releaseSelectionSummary')
        self.selected_project_hint.setWordWrap(True)
        project_layout.addWidget(self.selected_project_hint)
        project_actions = QGridLayout()
        self.project_actions = project_actions
        project_actions.setSpacing(8)
        edit_button = QPushButton('Düzenle')
        edit_button.setMinimumHeight(44)
        edit_button.clicked.connect(self.edit)
        self.repository_button = QPushButton('Depo bağlantısı')
        self.repository_button.setMinimumHeight(44)
        self.repository_button.setToolTip('Yayın Merkezi’ndeki uygulama ve depo eşleştirmelerini yönetir.')
        self.repository_button.clicked.connect(self.open_repository_settings)
        self.remove_project_button = QPushButton('Listeden kaldır')
        self.remove_project_button.setToolTip('Yalnız proje kaydı kaldırılır; kaynak dosyaları ve çıktılar korunur.')
        self.remove_project_button.setMinimumHeight(44)
        self.remove_project_button.clicked.connect(self.remove)
        for button in (edit_button, self.repository_button, self.remove_project_button):
            button.setMinimumWidth(0)
            button.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self.project_action_buttons = [edit_button, self.repository_button, self.remove_project_button]
        for index, button in enumerate(self.project_action_buttons):
            project_actions.addWidget(button, 0, index)
        project_layout.addLayout(project_actions)
        project_layout.addStretch(1)
        self.projects.currentItemChanged.connect(self._project_selection_changed)
        self._project_selection_changed(None, None)
        from adaptive_content import scrollable_content
        self.project_scroll = scrollable_content(project_tab)
        self.project_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        project_tab.setMinimumWidth(0)
        project_tab.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        project_layout.setSizeConstraint(QLayout.SetDefaultConstraint)
        self.project_scroll.viewport().installEventFilter(self)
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

    def _return_to_release_management(self):
        self.host._open_release_center()
        self.host.release_center_panel._open_release_task(
            self.host.release_center_panel.management_index)

    def open_repository_settings(self):
        if not self.projects.currentItem():
            return
        # Editing a repository mapping remains inside the original Release
        # Center route; no unreviewed remote action is dispatched here.
        self.host._open_release_center()
        self.host.release_center_panel._open_release_task(2)

    def _project_selection_changed(self, current, previous):
        selected = current is not None
        # A single QSS-painted surface owns the selected border; no native
        # QListWidget border is allowed behind the embedded row.
        for item in (previous, current):
            if item is None:
                continue
            row_widget = self.projects.itemWidget(item)
            if row_widget is not None:
                row_widget.setProperty('selected', item is current)
                row_widget.style().unpolish(row_widget)
                row_widget.style().polish(row_widget)
                row_widget.update()
        idle = getattr(self.host, 'thread', None) is None
        for button in self.project_action_buttons:
            button.setEnabled(selected and idle)
        self.selected_project_hint.setText(
            'Seçili uygulama: ' + self.items[self.projects.currentRow()]['name']
            if selected else 'İşlem yapmak için bir uygulama seçin.')

    def apply_execution_mode(self, mode):
        """Expert stage visibility is controlled by the shared navigation."""
        return

    def eventFilter(self, watched, event):
        from shiboken6 import isValid
        if hasattr(self, 'project_scroll') and isValid(self.project_scroll) and watched is self.project_scroll.viewport() and event.type() in (QEvent.Resize, QEvent.Show):
            QTimer.singleShot(0, self._reflow_project_actions)
        return super().eventFilter(watched, event)

    def _reflow_project_actions(self):
        from shiboken6 import isValid
        if not isValid(self) or not isValid(self.project_scroll):
            return
        width = self.project_scroll.viewport().width()
        columns = 3 if width >= 920 else 2 if width >= 664 else 1
        self.project_actions.setAlignment(Qt.AlignLeft | Qt.AlignTop)
        if getattr(self, '_project_columns', None) == columns:
            return
        self._project_columns = columns
        for button in self.project_action_buttons:
            self.project_actions.removeWidget(button)
            button.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        for index, button in enumerate(self.project_action_buttons):
            self.project_actions.addWidget(button, index // columns, index % columns)
        for column in range(3):
            self.project_actions.setColumnStretch(column, 1 if column < columns else 0)

    def _filter_projects(self, query):
        needle = query.casefold().strip()
        for index, project in enumerate(getattr(self, 'items', ())):
            self.projects.item(index).setHidden(
                needle not in (project['name'] + ' ' + project.get('repository', '')).casefold())

    def add_from_github(self):
        if getattr(self, '_github_worker', None) is not None:
            return
        self._github_worker = GithubRepositoryWorker(self)
        self._github_worker.completed.connect(self._github_repositories_ready)
        self._github_worker.finished.connect(self._github_worker_finished)
        self._github_worker.start()

    def _github_worker_finished(self):
        self._github_worker = None

    def _github_repositories_ready(self, repos, error):
        try:
            if error:
                raise ValueError(error)
            if hasattr(self.host, '_append_log'):
                self.host._append_log(f'GITHUB_REPOSITORIES_LISTED={len(repos)}')
            from github_sync import REPOSITORIES
            stored = {p.get('repository', '').casefold() for p in self.items}
            stored.update(repo.casefold() for repo in REPOSITORIES.values())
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
            from catalog import APPLICATIONS
            used_names = {p['name'].casefold() for p in self.items} | {n.casefold() for n in APPLICATIONS}
            for item in chooser.selectedItems():
                repo = item.data(Qt.UserRole)
                slug = re.sub(r'[^a-z0-9]+', '-', repo['repository'].lower()).strip('-')
                display_name = repo['name'] if repo['name'].casefold() not in used_names else repo['repository']
                try:
                    record = {'id': 'gh-' + slug, 'name': display_name,
                                 'repository': repo['repository'], 'source_type': 'github',
                                 'kind': 'windows', 'logo': None}
                    save_project(self.registry, record)
                    used_names.add(display_name.casefold())
                    self._fetch_logo(record)
                    added += 1
                except ValueError as exc:
                    if hasattr(self.host, '_append_log'):
                        self.host._append_log('PROJE_EKLENEMEDI=' + str(exc))
            self.refresh()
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
            'ZIP arşivi seçilsin mi? Hayır seçerseniz proje klasörü seçilir.',
            QMessageBox.Yes | QMessageBox.No | QMessageBox.Cancel)
        if choice == QMessageBox.Cancel:
            return
        if choice == QMessageBox.Yes:
            path, _ = QFileDialog.getOpenFileName(self, 'Proje ZIP seç', '', 'ZIP arşivi (*.zip)')
        else:
            path = QFileDialog.getExistingDirectory(self, 'Proje klasörünü seç')
        if not path:
            return
        from hashlib import sha256
        from project_registry import save_project
        source = Path(path).resolve()
        name = source.stem if source.is_file() else source.name
        slug = 'local-' + sha256(str(source).casefold().encode('utf-8')).hexdigest()[:16]
        try:
            save_project(self.registry, {'id': slug, 'name': name,
                           'repository': str(source), 'source_path': str(source),
                           'source_type': 'local', 'kind': 'windows'})
            self.refresh()
        except (ValueError, OSError) as exc:
            QMessageBox.warning(self, 'Yerel proje kaydı', str(exc))

    def refresh(self):
        from catalog import CATEGORIES, SELF_APP
        from github_sync import REPOSITORIES
        active = self.host.saved_profile_ids()
        self.items = [
            {'id': slug, 'name': name, 'repository': REPOSITORIES.get(slug, 'Yerel uygulama'),
             'kind': 'extension' if category == 'Chrome / Edge Eklentileri' else 'windows',
             'logo': str(self.root / 'assets' / 'packpilot-logo.png') if slug == SELF_APP else None,
             'known_source': True}
            for category, entries in CATEGORIES.items() for name, slug in entries.items() if slug in active
        ] + load(self.registry)
        selected_id = None
        row = self.projects.currentRow()
        if 0 <= row < self.projects.count() and row < len(getattr(self, '_displayed_project_ids', ())):
            selected_id = self._displayed_project_ids[row]
        self.projects.clear()
        self._displayed_project_ids = [project['id'] for project in self.items]
        for p in self.items:
            kind = p.get('kind', 'windows')
            icon = make_app_icon(p['name'], p['id'], kind=kind, logo_path=p.get('logo'))
            # The embedded row owns the only visible application icon.  A
            # QListWidgetItem icon would appear again in the item gutter.
            item = QListWidgetItem(f"{p['name']} · {p['kind']} · {p['repository']}")
            item.setSizeHint(QSize(0, 53))
            item.setToolTip(f"{p['name']}\n{kind}\n{p['repository']}")
            self.projects.addItem(item)
            self.projects.setItemWidget(item, self._project_row(p, icon))
        self.project_count.setText(f'Kayıtlı uygulamalar · {len(self.items)} kayıt')
        # clear()/repopulation may not emit currentItemChanged for the old
        # selection; ensure row surfaces always match the real current item.
        for n in range(self.projects.count()):
            w = self.projects.itemWidget(self.projects.item(n))
            if w is not None:
                w.setProperty('selected', False)
        self._filter_projects(self.project_filter.text())
        if selected_id in self._displayed_project_ids:
            index = self._displayed_project_ids.index(selected_id)
            if not self.projects.item(index).isHidden():
                self.projects.setCurrentRow(index)
                self.projects.scrollToItem(self.projects.item(index))
        else:
            self._project_selection_changed(self.projects.currentItem(), None)
        if hasattr(self.host, 'log'):
            selected = self.host.app_choice.currentText()
            version = self.host.version.text()
            self.host._load_project_choices()
            self.host._changed_category(self.host.category_choice.currentText())
            index = self.host.app_choice.findText(selected)
            if index >= 0:
                self.host.app_choice.setCurrentIndex(index)
                self.host.version.setText(version)

    def _project_row(self, project, icon):
        '''Three soft, aligned columns; selection and actions still use the QListWidget item.'''
        from PySide6.QtWidgets import QWidget
        row = QWidget(self.projects)
        row.setObjectName('registeredApplicationRow')
        row.setAttribute(Qt.WA_StyledBackground, True)
        row.setProperty('selected', False)
        row.setAttribute(Qt.WA_TransparentForMouseEvents, True)
        layout = QHBoxLayout(row)
        layout.setContentsMargins(10, 4, 10, 4)
        layout.setSpacing(12)
        app_cell = QWidget(row)
        app_layout = QHBoxLayout(app_cell)
        app_layout.setContentsMargins(0, 0, 0, 0)
        app_layout.setSpacing(9)
        app_icon = QLabel(app_cell)
        app_icon.setFixedSize(28, 28)
        app_icon.setPixmap(icon.pixmap(26, 26))
        app_layout.addWidget(app_icon)
        app_name = QLabel(project['name'], app_cell)
        app_name.setObjectName('registeredApplicationName')
        app_name.setToolTip(project['name'])
        app_name.setMinimumWidth(0)
        app_name.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        app_layout.addWidget(app_name, 1)
        app_cell.setMinimumWidth(0)
        app_cell.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        layout.addWidget(app_cell, 4)
        kind = 'Tarayıcı eklentisi' if project.get('kind') == 'extension' else 'Windows uygulaması'
        kind_label = QLabel(kind, row)
        kind_label.setObjectName('registeredApplicationMeta')
        kind_label.setMinimumWidth(0)
        kind_label.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        layout.addWidget(kind_label, 2)
        repository = project.get('repository', '') or 'Yerel kaynak'
        repo_label = QLabel(repository, row)
        repo_label.setObjectName('registeredApplicationMeta')
        repo_label.setToolTip(repository)
        repo_label.setMinimumWidth(0)
        repo_label.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        layout.addWidget(repo_label, 5)
        return row

    def selected(self):
        index = self.projects.currentRow()
        if index < 0:
            raise ValueError('Bir ek proje seçin')
        return self.items[index]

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
        return {**old, **result, 'kind': kind, 'logo': logo_path}

    def add_known_source(self):
        from catalog import APPLICATIONS
        from github_sync import REPOSITORIES
        active = self.host.saved_profile_ids()
        sources = {f"{name} · {REPOSITORIES.get(slug, 'Yerel uygulama')}": slug
                   for name, slug in APPLICATIONS.items() if slug not in active}
        if not sources:
            QMessageBox.information(self, 'Projelerim', 'Tüm hazır kaynaklar eklenmiş.')
            return
        selected, accepted = QInputDialog.getItem(
            self, 'Hazır kaynak ekle', 'Listene eklemek istediğin kaynağı seç', list(sources), 0, False)
        if accepted and selected in sources:
            self.host.set_saved_profile(sources[selected], True)
            self.refresh()

    def add(self):
        try:
            data = self.fields()
            if data:
                save_project(self.registry, data); self.refresh(); self._fetch_logo(data)
        except (ValueError, OSError) as exc:
            QMessageBox.warning(self, 'Proje kaydı', str(exc))

    def edit(self):
        try:
            current = self.selected()
            if current.get('known_source'):
                raise ValueError('Hazır kaynağın depo adresi sabittir. Farklı bir depo için yeni proje ekleyin.')
            data = self.fields(current)
            if data:
                save_project(self.registry, data, replace=True); self.refresh(); self._fetch_logo(data)
        except (ValueError, OSError) as exc:
            QMessageBox.warning(self, 'Proje kaydı', str(exc))

    def _fetch_logo(self, project):
        if project.get('logo') or project.get('source_type') == 'local':
            return
        worker = LogoFetchWorker(project)
        self._logo_workers.append(worker)
        worker.completed.connect(self._logo_ready)
        worker.finished.connect(lambda w=worker: self._logo_workers.remove(w) if w in self._logo_workers else None)
        worker.start()

    def _logo_ready(self, slug, icon_path):
        if not icon_path:
            return  # Keep the generated monogram if GitHub has no usable image.
        try:
            current = next((p for p in load(self.registry) if p['id'] == slug), None)
            if current and not current.get('logo'):
                save_project(self.registry, {**current, 'logo': icon_path}, replace=True)
                self.refresh()
        except (OSError, ValueError):
            pass

    def remove(self):
        try:
            project = self.selected()
            if project.get('known_source'):
                self.host.set_saved_profile(project['id'], False)
            else:
                remove_project(self.registry, project['id'])
            self.refresh()
        except (ValueError, OSError) as exc:
            QMessageBox.warning(self, 'Proje kaydı', str(exc))

    def toggle(self):
        try:
            data = self.selected()
            if data.get('known_source'):
                raise ValueError('Hazır kaynağı listeden kaldırabilir ve daha sonra yeniden ekleyebilirsiniz.')
            save_project(self.registry, {**data, 'enabled': not data['enabled']}, replace=True)
            self.refresh()
        except (ValueError, OSError) as exc:
            QMessageBox.warning(self, 'Proje kaydı', str(exc))

    def recipe(self):
        try:
            data = self.selected()
            if data.get('known_source'):
                raise ValueError('Paketleme yöntemi kaynak incelendiğinde otomatik belirlenir.')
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
            order = ['source', 'test', 'build', 'sign', 'draft', 'publish', 'remote_verify']
            completed = [step for step in order if step in data['steps']]
            next_step = next((step for step in order if step not in data['steps']), 'tamamlandı')
            labels = {'source': 'Kaynak alma', 'test': 'Yerel test', 'build': 'Derleme', 'sign': 'İmzalama',
                      'draft': 'Taslak yayın', 'publish': 'Son yayın', 'remote_verify': 'Uzak dosya doğrulama'}
            from common_evidence_status import review_status
            package = review_status(self.job.text())['signed_package']
            package_label = '' if package['status'] == 'missing' else f" · Hazır paket: {package['status']}"
            self.job_status.setText(f"{data['owner']['app']} {data['owner']['version']} · kayıtlı aşama: {len(completed)}/{len(order)} · sıradaki: {labels.get(next_step, next_step)}{package_label}")
        except (ValueError, OSError) as exc:
            self.job_status.setText(str(exc))

    def run(self, action):
        if not self.host._require_application():
            return
        app = self.host.current_app()
        command = [sys.executable, str(self.root / 'recovery_cli.py'), action]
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
        self.host._launch(command, 'Yerel iş: ' + action)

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
