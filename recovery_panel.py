"""Desktop controls for persistent projects and one managed local job."""
import json
import re
import sys
from pathlib import Path
from PySide6.QtCore import QThread, Signal, Qt
from PySide6.QtWidgets import (QVBoxLayout, QHBoxLayout, QGridLayout, QGroupBox, QPushButton,
    QLabel, QLineEdit, QFileDialog, QInputDialog, QMessageBox, QListWidget, QListWidgetItem, QScrollArea, QWidget, QTabWidget, QSizePolicy, QDialog, QDialogButtonBox, QAbstractItemView)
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
        summary = QLabel('Projeler, yerel iş ve yayın kontrolleri aynı çalışma alanından yönetilir.')
        summary.setWordWrap(True)
        outer.addWidget(summary)
        tabs = QTabWidget(self)
        self.tabs = tabs
        tabs.setObjectName('recoveryTabs')
        outer.addWidget(tabs, 1)

        project_tab = QWidget()
        project_layout = QVBoxLayout(project_tab)
        project_layout.addWidget(QLabel('Projelerim · Henüz eklenmeyen projeler otomatik listelenmez.'))
        self.project_filter = QLineEdit()
        self.project_filter.setPlaceholderText('Projelerimde ara...')
        self.project_filter.textChanged.connect(self._filter_projects)
        project_layout.addWidget(self.project_filter)
        self.projects = QListWidget()
        self.projects.setMinimumHeight(150)
        project_layout.addWidget(self.projects, 1)
        project_actions = QGridLayout()
        project_actions.setSpacing(8)
        for i, (title, handler) in enumerate([('GitHub hesabımdan ekle', self.add_from_github), ('Yerel proje ekle', self.add_local), ('Depo adresiyle ekle', self.add), ('Hazır kaynak ekle', self.add_known_source), ('Düzenle', self.edit),
                ('Kaldır', self.remove), ('Paket hazırla', self.package_selected), ('Derleme tarifi', self.recipe)]):
            button = QPushButton(title)
            button.setMinimumHeight(38)
            button.clicked.connect(handler)
            project_actions.addWidget(button, i // 3, i % 3)
        project_layout.addLayout(project_actions)
        project_layout.addStretch(1)
        tabs.addTab(project_tab, 'Projeler')

        job_tab = QWidget()
        job_layout = QVBoxLayout(job_tab)
        job_layout.addWidget(QLabel('Seçilen uygulamanın yönetilen iş klasörü'))
        self.job = QLineEdit()
        self.job.setPlaceholderText('İş klasörü seçin veya otomatik bulun')
        job_layout.addWidget(self.job)
        self.job_status = QLabel('İş seçilmedi')
        self.job_status.setWordWrap(True)
        job_layout.addWidget(self.job_status)
        self.job.textChanged.connect(self.refresh_job_status)
        job_actions = QHBoxLayout()
        for title, handler in [('Mevcut işi seç', self.choose), ('Uygulama / sürüm işini bul', self.discover_job)]:
            button = QPushButton(title)
            button.setMinimumHeight(38)
            button.clicked.connect(handler)
            job_actions.addWidget(button)
        job_layout.addLayout(job_actions)
        job_layout.addWidget(QLabel('İşlem aşamalarını aşağıdaki sekmeden başlatabilirsiniz.'))
        job_layout.addStretch(1)
        tabs.addTab(job_tab, 'İş klasörü')

        actions_tab = QWidget()
        actions_outer = QVBoxLayout(actions_tab)
        actions_scroll = QScrollArea()
        actions_scroll.setWidgetResizable(True)
        actions_scroll.setFrameShape(QScrollArea.NoFrame)
        actions_content = QWidget()
        actions_layout = QVBoxLayout(actions_content)
        actions_layout.setSpacing(12)
        actions_scroll.setWidget(actions_content)
        actions_outer.addWidget(actions_scroll)
        stages = [
            ('01 · Hazırlık ve test', [
                ('GitHub kaynaklarını al', 'source'), ('Test / derleme tariflerini denetle', 'audit'),
                ('Hazır imzalı paketi doğrula', 'import-package'),
                ('Yerel testleri çalıştır', 'test'), ('Paketi derle ve doğrula', 'build')]),
            ('02 · İmza ve yayın hazırlığı', [
                ('Paketi imzala', 'sign'), ('Yayın planını incele', 'plan'),
                ('Yayın öncesi eksikleri incele', 'readiness'), ('Yayın dosyalarını hazırla', 'stage')]),
            ('03 · Metadata ve GitHub', [
                ('Güncelleme kayıtlarını incele', 'metadata'), ('Metadata şema geçişini incele', 'migration-review'),
                ('GitHub taslak yayınını hazırla', 'draft'), ('Taslak dosyalarını doğrula', 'verify-draft')]),
            ('04 · Yayın ve Windows doğrulama', [
                ('Son yayını yap', 'publish'), ('Windows kurulum test planı', self.test_plan),
                ('Windows test sonuçlarını incele', self.test_results), ('Kurulum kaydını incele', self.observe),
                ('Güncelleyici güven anahtarlarını incele', self.trust_scan)]),
        ]
        self.action_buttons = {}
        for group_title, actions in stages:
            group = QGroupBox(group_title)
            grid = QGridLayout(group)
            grid.setSpacing(9)
            for i, (title, action) in enumerate(actions):
                button = QPushButton(title)
                button.setMinimumHeight(42)
                button.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
                button.setToolTip(title)
                if isinstance(action, str):
                    button.clicked.connect(lambda checked=False, a=action: self.run(a))
                    self.action_buttons[action] = button
                else:
                    button.clicked.connect(action)
                grid.addWidget(button, i // 2, i % 2)
            actions_layout.addWidget(group)
        actions_layout.addStretch(1)
        note = QLabel('Gerçek Windows kurulum/yükseltme testleri Windows ortamında doğrulanır. '
                      'Taslak hazırlığı yayın değildir; son yayın için ayrıca açık onay ve kanıt gerekir.')
        note.setWordWrap(True)
        actions_layout.addWidget(note)
        tabs.addTab(actions_tab, 'İşlem adımları')
        self.actions_tab = actions_tab
        self.refresh()

    def apply_execution_mode(self, mode):
        """Local managed build/publish actions never appear in the Actions path."""
        local = mode != 'actions'
        index = self.tabs.indexOf(self.actions_tab)
        if index >= 0:
            if not local and self.tabs.currentIndex() == index:
                self.tabs.setCurrentIndex(0)
            self.tabs.setTabVisible(index, local)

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
             'logo': str(self.root / 'assets' / 'package-pilotage-logo.png') if slug == SELF_APP else None,
             'known_source': True}
            for category, entries in CATEGORIES.items() for name, slug in entries.items() if slug in active
        ] + load(self.registry)
        self.projects.clear()
        for p in self.items:
            kind = p.get('kind', 'windows')
            icon = make_app_icon(p['name'], p['id'], kind=kind, logo_path=p.get('logo'))
            item = QListWidgetItem(icon, f"{p['name']} · {p['kind']} · {p['repository']}")
            self.projects.addItem(item)
        self._filter_projects(self.project_filter.text())
        if hasattr(self.host, 'log'):
            selected = self.host.app_choice.currentText()
            version = self.host.version.text()
            self.host._load_project_choices()
            self.host._changed_category(self.host.category_choice.currentText())
            index = self.host.app_choice.findText(selected)
            if index >= 0:
                self.host.app_choice.setCurrentIndex(index)
                self.host.version.setText(version)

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
            self.job_status.setText(f"{data['owner']['app']} {data['owner']['version']} · doğrulanmış aşama: {len(completed)}/{len(order)} · sıradaki: {labels.get(next_step, next_step)}{package_label}")
        except (ValueError, OSError) as exc:
            self.job_status.setText(str(exc))

    def run(self, action):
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
                approval, ok = QInputDialog.getText(self, 'Son yayın onayı', 'Dosyaları ve hedefi kontrol ettikten sonra şu onayı aynen girin:\n' + required)
                if not ok or approval != required:
                    return
                command += ['--approval', approval]
                for option, title in [('--test-evidence', 'Bağımsız Windows test kanıtı JSON'),
                                      ('--test-signature', 'Test kanıtı imzası'),
                                      ('--trusted-test-key', 'Bağımsız test doğrulayıcısının güvenilir açık anahtarı')]:
                    filename, _ = QFileDialog.getOpenFileName(self, title)
                    if not filename:
                        return
                    command += [option, filename]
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
