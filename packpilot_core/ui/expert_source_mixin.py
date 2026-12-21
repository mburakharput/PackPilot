"""Expert Mode stage flow, source selection, recipe, profile, and workspace controls for MainWindow."""
from catalog import APPLICATIONS
from pathlib import Path
from PySide6.QtWidgets import QDialog
from PySide6.QtWidgets import QDialogButtonBox
from PySide6.QtWidgets import QFileDialog
from PySide6.QtWidgets import QFrame
from PySide6.QtWidgets import QGridLayout
from PySide6.QtWidgets import QHBoxLayout
from PySide6.QtWidgets import QInputDialog
from PySide6.QtWidgets import QLabel
from PySide6.QtWidgets import QLineEdit
from PySide6.QtWidgets import QMessageBox
from PySide6.QtWidgets import QPushButton
from PySide6.QtWidgets import QScrollArea
from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QVBoxLayout
from PySide6.QtWidgets import QWidget
from PySide6.QtCore import Qt
ROOT = Path(__file__).resolve().parents[2]
from responsive_layout_rules import expert_card_columns
import json
import os
import sys

def _main_mod():
    import main as _m
    return _m



class ExpertSourceMixin:
    def _dashboard_prepare_source(self, source):
        if self.thread is not None:
            return
        self._project_package_source_pending = source or None
        self._open_generic_package()

    def _remember_packaging_source(self, command):
        option = '--source' if '--source' in command else '--github' if '--github' in command else None
        if option is None:
            return
        source = str(command[command.index(option) + 1])
        name = str(command[command.index('--name') + 1]) if '--name' in command else source
        previous = self.config.get('recent_package_sources', [])
        self.config['recent_package_sources'] = ([{'source':source, 'name':name}]
            + [item for item in previous if item.get('source') != source])[:6]
        self._save_config()

    def _record_source_pr_selection(self, title='Kaynak dosyasını seç ve doğrula'):
        """Show a completed user-selected source in the shared journal.

        Selection is a local validation event, not repository verification or PR
        submission. Later operations replace this one-step view with their own
        real worker-stage journal; the Release Center timeline retains history.
        """
        if self.thread is not None or getattr(self, '_release_read_worker', None) is not None:
            return False
        self._journal_cleanup_generation += 1
        self._journal_open = True
        self._journal_report_open = self._journal_report_ready = False
        self.log_detail_visible = False
        self.operation_kind = 'github_source_pr'
        self.operation_description = title
        self._workflow_stage_plan = (title,)
        self.operation_log_lines = ['[1] ' + title, 'Kaynak dosyası seçildi ve yolu doğrulandı.']
        self._source_inspection_journal_active = False
        self._release_verified_completion = None
        self._automatic_release_journal_waiting = None
        self._refresh_stage_journal(0)
        self._update_compact_journal()
        return True

    def _install_expert_actions(self):
        """Place managed-job operations under the seven modern expert stages.

        Keep the existing recovery CLI, validation and confirmation handlers;
        no separate action engine or legacy actions page is exposed.
        """
        from expert_action_catalog import EXPERT_ACTIONS
        self.expert_action_pages = {}
        for route, actions in EXPERT_ACTIONS.items():
            page = QWidget(self.expert_actions_panel)
            layout = QVBoxLayout(page)
            layout.setContentsMargins(0, 0, 0, 0)
            layout.setSpacing(6)
            if route == 'expert-source':
                job_row = QHBoxLayout()
                job_label = QLabel('Yönetilen iş klasörü')
                job_row.addWidget(job_label)
                self.expert_job_path = QLineEdit()
                self.expert_job_path.setPlaceholderText('İş seç veya uygulamanın son işini bul')
                self.expert_job_path.setToolTip('Yönetilen iş seçimi doğrulanmadan yayın işlemleri yürütülmez.')
                self.expert_job_path.setText(self.recovery_panel.job.text())
                self.expert_job_path.textChanged.connect(self.recovery_panel.job.setText)
                self.recovery_panel.job.textChanged.connect(self.expert_job_path.setText)
                job_row.addWidget(self.expert_job_path, 1)
                for title, handler in (
                    ('İş Seç', self.recovery_panel.choose),
                    ('İşi Bul', self.recovery_panel.discover_job),
                ):
                    button = QPushButton(title)
                    button.setObjectName('secondaryButton')
                    button.clicked.connect(handler)
                    job_row.addWidget(button)
                layout.addLayout(job_row)
                layout.addWidget(self.recovery_panel.job_status)
            grid = QGridLayout()
            grid.setSpacing(8)
            action_buttons = []
            for index, (label, action) in enumerate(actions):
                button = QPushButton(label)
                button.setObjectName('secondaryButton')
                button.setMinimumHeight(35)
                button.setToolTip(label)
                if action in ('test', 'build', 'sign'):
                    # The stage's primary Sign action signs the verified local build.
                    # The legacy recovery CLI needs a separately selected managed
                    # job and must never be bound to this main CTA.
                    button.clicked.connect(lambda checked=False, key=action: self._run_expert_action(key))
                elif isinstance(action, str):
                    button.clicked.connect(lambda checked=False, key=action: self.recovery_panel.run(key))
                else:
                    # Explicit vetted callbacks: no dynamic eval or attribute lookup.
                    callbacks = {
                        'windows-test-center': self._open_windows_test_center,
                        'windows-test-plan': self.recovery_panel.test_plan,
                        'windows-test-results': self.recovery_panel.test_results,
                        'windows-observe': self.recovery_panel.observe,
                        'trust-scan': self.recovery_panel.trust_scan,
                        'local-package-review': self._open_local_package_review,
                        'local-extension-verify': self._verify_local_extension,
                        'project-settings': lambda: self._navigation_activate_route('publish-projects'),
                        'recipe': self.recovery_panel.recipe,
                        'cleanup': self._cleanup_local_candidate,
                        'github-actions': lambda: self._set_execution_mode('actions'),
                        'local-build-mode': lambda: self._set_execution_mode('local'),
                        'package-source': self._open_generic_package,
                    }
                    button.clicked.connect(callbacks[action[1]])
                grid.addWidget(button, index // 2, index % 2)
                action_buttons.append(button)
                button.setProperty('expertAction', action if isinstance(action, str) else action[1])
            self._responsive_grids.append((grid, action_buttons))
            layout.addLayout(grid)
            self.expert_actions_layout.addWidget(page)
            page.hide()
            self.expert_action_pages[route] = page

    def _show_expert_actions(self, route):
        for name, widget in self.expert_action_pages.items():
            widget.setVisible(name == route)
        self.expert_actions_panel.hide()  # Stage-owned tools scroll with their page.

    def _open_expert_overview(self):
        """A real seven-card chooser, replacing rather than overlaying stage pages."""
        if not hasattr(self, 'expert_overview_page'):
            from expert_stage_layout import STAGES
            page = QWidget()
            page.setObjectName('expertStageChooser')
            outer = QVBoxLayout(page)
            outer.setContentsMargins(16, 12, 16, 12)
            outer.setSpacing(12)
            scroll = QScrollArea()
            scroll.setObjectName('expertChooserScroll')
            scroll.setWidgetResizable(True)
            scroll.setFrameShape(QFrame.NoFrame)
            scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
            panel = QWidget()
            panel.setObjectName('expertChooserBody')
            # Grid owns only its actual rows; spare height stays below the cards.
            chooser_column = QVBoxLayout(panel)
            chooser_column.setContentsMargins(0, 4, 6, 4)
            chooser_column.setSpacing(0)
            grid = QGridLayout()
            grid.setContentsMargins(0, 0, 0, 0)
            grid.setHorizontalSpacing(12)
            grid.setVerticalSpacing(12)
            chooser_column.addLayout(grid)
            chooser_column.addStretch(1)
            self.expert_stage_cards = []
            from expert_chooser_card import ExpertChooserCard
            for _idx, route, name, _description in STAGES:
                card = ExpertChooserCard(route, name, dark=self.theme.currentIndex() == 0, featured=False)
                card.clicked.connect(lambda checked=False, r=route: self._navigation_activate_route(r))
                grid.addWidget(card, len(self.expert_stage_cards), 0)
                self.expert_stage_cards.append(card)
            scroll.setWidget(panel)
            outer.addWidget(scroll, 1)
            self.expert_stage_grid = grid
            self.expert_overview_page = page
            self.stage_stack.addWidget(page)
        if self.thread is None:
            self.usage_mode = 'manual'
        else:
            self._busy_view_mode = 'manual'
        self.manual_mode_button.setChecked(True)
        self.automatic_mode_button.setChecked(False)
        self.stage_stack.setCurrentWidget(self.expert_overview_page)
        self.work_surface.show()
        self.result_panel.hide()
        self.sidebar.hide()
        self.current_stage_title.hide()
        self.current_stage_hint.hide()
        self._mark_primary_navigation('manual')
        self.section_navigation.show()  # restore overview's shared title
        self.section_tabs_scroll.hide()
        self._reflow_expert_stage_cards()
        self._refresh_button_presentation()
        self._enable_navigation_controls()

    def _open_expert_section(self, route):
        """Show one modern expert stage with its corresponding real handlers."""
        indexes = {
            'expert-source': 1,
            'expert-config': 0,
            'expert-customize': 7,
            'expert-test': 2,
            'expert-build': 3,
            'expert-package': 4,
            'expert-sign': 5,
            'expert-release': 6,
        }
        if route not in indexes:
            raise ValueError('Bilinmeyen uzman aşaması: ' + str(route))
        self._set_usage_mode('manual', persist=False)
        self._select_stage(indexes[route])
        self.current_stage_title.hide()  # Shared header and tab name already identify the stage.
        self.current_stage_hint.hide()
        self._show_expert_actions(route)
        self._refresh_expert_profile()
        if route == 'expert-customize' and hasattr(self, 'package_customization_refresh'):
            self.package_customization_refresh()
        # The diagnostics drawer starts closed on each expert stage, just like
        # the accepted Source screen. Never close an active operation's log.
        if self.thread is None and not getattr(self, '_operation_controls_locked', False):
            self.log_detail_visible = False
        # Source selection is now stage-owned; no duplicate legacy toolbar.
        self.workflow_toolbar.hide()
        self.local_source_row.hide()
        # Stage owns its icon, heading, subtitle and single return control.
        # Never hide the stage heading: the old common header caused the folder
        # to float alone above the content and created duplicate back buttons.
        for heading in self.stage_panels[indexes[route]][1].findChildren(QLabel):
            if heading.objectName() == 'pageTitle':
                heading.show()
        self._reflow_action_buttons()
        QTimer.singleShot(0, self, self._reflow_action_buttons)
        QTimer.singleShot(0, self, self._reflow_automatic_cards)
        self._mark_primary_navigation('manual', route=route)
        # One task at a time: the overview owns the seven stage selectors;
        # a selected stage owns the entire work area without another tab bar.
        self.section_tabs_scroll.hide()
        self.section_navigation.hide()  # expert page has its own complete heading
        # Visiting an Expert page is navigation, not a new operation.
        # Keep the last operation's evidence available through the reveal
        # button, but never fill the journal with unexecuted "Bekliyor" rows.
        if self.thread is None and not getattr(self, '_operation_controls_locked', False):
            self._journal_open = False
            self._update_compact_journal()

    def saved_profile_ids(self):
        """Compatibility accessor: legacy defaults do not create applications."""
        from project_registry import load
        return {p['id'] for p in load(_main_mod().registry_path()) if p['enabled']}

    def set_saved_profile(self, app, enabled):
        """Only persisted user records can be enabled; no static app activation."""
        from project_registry import load, save_project
        path = _main_mod().registry_path()
        record = next((p for p in load(path) if p['id'] == app), None)
        if record is None:
            return
        save_project(path, {**record, 'enabled': enabled}, replace=True)

    def _accept_expert_repository(self):
        if self.thread is not None or self.source_mode != 'github':
            return
        from generic_exe import repository
        from release_center_profiles import validate_repository
        field = self.expert_source_repository
        raw = field.text().strip()
        previous = self._expert_profile_context()[2]
        if raw == previous:
            return
        try:
            selected = validate_repository(repository(raw)) if raw else ''
        except ValueError as exc:
            field.setText(previous)
            QMessageBox.warning(self, 'GitHub kaynağı', str(exc))
            return
        self._expert_direct_repository = selected
        if self.selected_application_id():
            self.app_choice.setCurrentIndex(0)
        self._update_category_workflow()

    def _accept_expert_local_source(self, selected):
        return self._accept_automatic_local_source(selected, independent=True)

    def _clear_local_source(self):
        """Clear the currently selected local source file/archive/folder cleanly."""
        if self.thread is not None:
            return False
        app = APPLICATIONS.get(self.app_choice.currentText()) if hasattr(self, 'app_choice') else None
        for key in (app, None):
            if hasattr(self, '_local_source_folders'):
                self._local_source_folders.pop(key, None)
            if hasattr(self, '_local_source_entries'):
                self._local_source_entries.pop(key, None)
        self._local_source_receipt = None
        self._expert_source_detected_profile = {}
        self._expert_profile_key = None
        self._source_logo_selection = None
        self._source_intelligence_current = None
        self._source_intelligence_context = None
        self._source_component_required = False
        self._expert_source_pending = False
        self._expert_source_error = False
        for field_name in ('expert_source_path', 'automatic_source_path'):
            field = getattr(self, field_name, None)
            if field is not None:
                field.clear()
        for combo_name in ('expert_component_choice', 'automatic_component_choice', 'expert_logo_choice'):
            combo = getattr(self, combo_name, None)
            if combo is not None:
                combo.blockSignals(True)
                combo.clear()
                combo.hide()
                combo.blockSignals(False)
        if hasattr(self, '_set_source_mode'):
            self._set_source_mode('computer')
        if hasattr(self, '_expert_stage_sections'):
            from expert_stage_layout import refresh_source_identity
            refresh_source_identity(self)
        return True

    def _expert_execution_ready(self):
        if self.thread is not None:
            return False
        if getattr(self, '_source_component_required', False):
            chooser = (getattr(self, 'automatic_component_choice', None)
                       if getattr(self, 'usage_mode', '') == 'automatic'
                       else getattr(self, 'expert_component_choice', None))
            if chooser is not None and chooser.isVisible():
                chooser.setFocus()
            QMessageBox.warning(self, 'Uygulama seçimi gerekli',
                                'Depoda birden fazla bağımsız Windows uygulaması bulundu. '
                                'Aynı ekrandaki uygulama bileşeni listesinden hedefi seçin. '
                                'Tarayıcı eklentileri bu listeye dahil edilmez.')
            # An ambiguous *application* needs a choice, not a mode change.
            # In particular, Automatic Mode must never navigate to Expert.
            return False
        context = self._expert_profile_context()
        if (not context[2] or context != self._expert_profile_key
                or getattr(self, '_expert_source_pending', False)
                or getattr(self, '_expert_source_error', False)
                or (context[1] == 'github' and not getattr(self, '_expert_source_commit', ''))):
            QMessageBox.warning(self, 'Kaynak gerekli',
                                'Kaynak Yönetimi aşamasında seçilen kaynağın kontrolünü tamamlayın.')
            return False
        return True

    def _run_expert_action(self, action):
        context = self._expert_profile_context()
        if action == 'sign':
            # Stage 7 operates on the current verified build, not the old
            # recovery_panel managed-job folder (which can be empty).
            return self._sign_package('current')
        if action not in ('test', 'build'):
            return self.recovery_panel.run(action)
        # Tests and local builds must start without awaiting a GitHub release
        # listing (previously up to 60 seconds). Draft/tag collisions are
        # checked by the publication workflow before remote mutation.
        if action == 'build':
            return self._start_expert_stage_package()
        if not self._expert_execution_ready():
            return
        # Selecting the source performs read-only discovery. Pressing the Test
        # action is the user's execution request; do not ask for a second approval.
        # generic_exe performs fresh source-copy, hash, and recipe checks.
        if context[1] == 'github':
            source = ['--github', context[2], '--expected-commit', self._expert_source_commit]
        else:
            source = ['--source', context[2]]
        component = self.selected_source_component()
        if component is not None:
            source.extend(['--component', component])
        self._expert_test_context = (context, self._expert_source_commit)
        self._expert_last_test = None
        automatic = getattr(self, '_automatic_stages', None)
        preflight = ['--preflight-build'] if automatic and automatic['phase'] == 'test' else []
        if preflight and automatic.get('reuse_test'):
            preflight.append('--reuse-test-evidence')
        self._launch([sys.executable, str(ROOT / 'src' / 'packaging' / 'generic_exe.py'), *source, '--test-only', '--authorized', *preflight],
                     'Proje testlerini çalıştır', workflow_stages=['Kaynağı hazırla', 'Testleri çalıştır'])

    def _check_expert_source(self):
        if self.thread is not None:
            return
        context = self._expert_profile_context()
        if not context[2]:
            QMessageBox.warning(self, 'Kaynak gerekli', 'Yerel klasör, ZIP veya GitHub deposu seçin.')
            return
        self._expert_source_check_requested = context
        self._refresh_expert_profile(force=True)

    def _validate_expert_configuration(self):
        """Validate the visible stage-2 profile, without running or packaging source.

        The inspection worker supplies suggestions only. This action checks
        the current user-visible values; it is not test/build/sign evidence.
        """
        self._expert_configuration_checked_context = None
        self._expert_configuration_checked_values = None
        if hasattr(self, 'expert_configuration_result'):
            self.expert_configuration_result.hide()
        if self.thread is not None:
            QMessageBox.information(self, 'Proje Yapılandırması',
                                    'Devam eden işlem tamamlandığında yeniden deneyin.')
            return False
        context = self._expert_profile_context()
        values = {key: field.text().strip()
                  for key, field in self.expert_profile_inputs.items()}
        from expert_project_profile import validation_problems
        local_exists = (Path(context[2]).expanduser().exists()
                        if context[2] and context[1] == 'computer' else True)
        from source_package_adapter import supported_customization_adapter
        detected = getattr(self, '_expert_source_detected_profile', {})
        adapter = supported_customization_adapter(detected)
        problems = validation_problems(context, values, local_exists=local_exists,
                                      payload_recipe=adapter == 'inno-payload',
                                      source_version_locked=detected.get('_version_editable') is False)
        if getattr(self, '_source_component_required', False):
            problems.append('Kaynak Yönetimi bölümünden uygulama bileşenini seçin.')
        if problems:
            from expert_stage_layout import refresh_context
            refresh_context(self)
            QMessageBox.warning(self, 'Yapılandırmayı doğrula',
                                'Yapılandırma henüz hazır değil:\n\n' +
                                '\n'.join('• ' + message for message in problems))
            return False
        self._expert_configuration_checked_values = dict(values)
        self._expert_configuration_checked_context = context
        if hasattr(self, 'expert_configuration_result'):
            self.expert_configuration_result.setText(
                '✓ Proje yapılandırması doğrulandı. Bu işlem test veya derleme kanıtı değildir.')
            self.expert_configuration_result.show()
        from expert_stage_layout import refresh_context
        refresh_context(self)
        return True

    def _edit_expert_profile(self, key, value):
        if self._expert_profile_busy or key in ('technology', 'version'):
            return
        self._expert_configuration_checked_context = None
        self._expert_configuration_checked_values = None
        if hasattr(self, 'expert_configuration_result'):
            self.expert_configuration_result.hide()
        context = self._expert_profile_context()
        if not context[2]:
            return
        self._expert_profile_edits.setdefault(context, {})[key] = value
        # Keep edited packaging values separate from read-only source facts.
        self._expert_detected_profile[key] = value
        from expert_stage_layout import refresh_context
        refresh_context(self)

    def _set_source_mode(self, mode):
        if self.thread is not None:
            return
        if mode not in ('github', 'computer'):
            raise ValueError('Bilinmeyen kaynak türü')
        self.source_mode = mode
        if mode == 'computer' and self.execution_mode == 'actions':
            self.execution_mode = 'local'
        self._update_category_workflow()
        self._refresh_button_presentation()

    def _choose_unified_local_source(self, checked=False, *, independent=False):
        """Choose a file/archive OR a directory in a single, non-native dialog.

        The standard Qt file selector normally treats a directory double-click
        as navigation. The extra 'Bu klasörü seç' action selects the CURRENT
        browsed folder without opening a second picker or drop-down menu.
        """
        if self.thread is not None:
            return
        app = APPLICATIONS.get(self.app_choice.currentText())
        recent = (self._local_source_entries.get(app) or
                  self._local_source_folders.get(app, ''))
        directory = Path(recent).expanduser() if recent else Path.home()
        if not directory.is_dir():
            directory = directory.parent
        if not directory.is_dir():
            directory = Path.home()

        dialog = QFileDialog(self, 'Kaynak dosyası, arşivi veya klasörü seç', str(directory))
        dialog.setOption(QFileDialog.DontUseNativeDialog, True)
        dialog.setFileMode(QFileDialog.ExistingFile)
        dialog.setNameFilters([
            'Kaynak dosyaları ve arşivler (*.zip *.rar *.7z *.tar *.gz *.tgz *.bz2 *.xz *.py *.json *.js *.mjs *.cjs *.ts *.tsx *.cs *.csproj *.vcxproj *.sln *.slnx *.slnf *.xml *.gradle *.kts *.java *.html *.cpp *.c *.h *.toml)',
            'Tüm dosyalar (*)',
        ])
        chosen_folder = []
        folder_button = QPushButton('Bu klasörü seç')
        folder_button.setToolTip('Şu anda görüntülenen klasörü kaynak olarak seç')
        buttons = dialog.findChild(QDialogButtonBox)
        if buttons is not None:
            buttons.addButton(folder_button, QDialogButtonBox.ActionRole)
        def choose_folder():
            # QFileDialog.directory() is the current *parent* directory, not
            # necessarily the selected child. Prefer the selected directory.
            selected_paths = [Path(candidate).expanduser() for candidate in dialog.selectedFiles()]
            folders = [candidate for candidate in selected_paths if candidate.is_dir()]
            chosen_folder.append(str(folders[0]) if folders else dialog.directory().absolutePath())
            dialog.done(QDialog.Accepted)
        folder_button.clicked.connect(choose_folder)
        if dialog.exec() != QDialog.Accepted:
            return
        selected = chosen_folder[0] if chosen_folder else next(iter(dialog.selectedFiles()), '')
        if selected:
            self._accept_automatic_local_source(selected, independent=independent)

    def _choose_local_source(self):
        if self.thread is not None:
            return
        selected, _ = QFileDialog.getOpenFileName(
            self, 'Kaynak dosyası veya arşivi seç', str(Path.home()),
            'Kaynak dosyaları ve arşivler (*.zip *.rar *.7z *.tar *.gz *.tgz *.bz2 *.xz *.py *.json *.js *.mjs *.cjs *.ts *.tsx *.cs *.csproj *.vcxproj *.sln *.slnx *.slnf *.xml *.gradle *.kts *.java *.html *.cpp *.c *.h *.toml);;Tüm dosyalar (*)')
        if selected:
            self._accept_automatic_local_source(selected)

    def _local_source_argument(self, app):
        if self.source_mode != 'computer':
            return []
        selected = self._local_source_entries.get(app) or self._local_source_folders.get(app)
        if not selected:
            QMessageBox.warning(self, 'Yerel kaynak gerekli', 'Önce Kaynak dosyası seç düğmesiyle bir kaynak seçin.')
            return None
        try:
            from draft_source_selection import describe, choose
            description = describe(selected)
            explicit = None
            if not description['entrypoint'] and len(description['candidates']) > 1:
                explicit, accepted = QInputDialog.getItem(self, 'Başlangıç dosyası',
                    'Paketlenecek uygulamanın başlangıç dosyasını seçin:',
                    description['candidates'], 0, False)
                if not accepted:
                    return None
            entrypoint = choose(description, explicit)
        except (OSError, ValueError) as exc:
            QMessageBox.warning(self, 'Yerel kaynak', str(exc))
            return None
        return ['--local-source', description['source'], '--local-entrypoint', entrypoint]

    @staticmethod
    def _source_section_title(title):
        label = QLabel(title)
        label.setObjectName('sectionEyebrow')
        return label

    def _reflow_expert_stage_cards(self):
        """Two-column chooser on roomy screens; one column on narrow screens."""
        cards = getattr(self, 'expert_stage_cards', None)
        grid = getattr(self, 'expert_stage_grid', None)
        if not cards or grid is None:
            return
        columns = expert_card_columns(self.stage_stack.width())
        if getattr(self, '_expert_card_columns', None) == columns:
            return
        self._expert_card_columns = columns
        for card in cards:
            grid.removeWidget(card)
        for index, card in enumerate(cards):
            grid.addWidget(card, index // columns, index % columns)
        for column in range(2):
            grid.setColumnStretch(column, 1 if column < columns else 0)

    def _source_destination(self, app):
        """Internal per-project workspace; no user-supplied folder or path required."""
        base = Path(os.environ.get('LOCALAPPDATA', str(Path.home() / '.cache')))
        return str(base / 'PaketlemeMerkezi' / 'workspace' / app)

    def _check_registered_source(self):
        return self._check_expert_source()

    def _save_independent_test_profile(self, path):
        self.config['windows_test_runner_profile'] = path
        self._save_config()

    def _approve_source_recipe(self, line):
        import re

        response = getattr(self, '_input_response_file', None)
        if self.thread is None or response is None:
            return
        try:
            plan = json.loads(line.split('=', 1)[1])
            fields = [plan[key] for key in ('script', 'installer', 'artifact')]
            if (not re.fullmatch(r'[a-f0-9]{64}', plan['token']) or
                    any(not isinstance(value, str) or len(value) > 300 or
                        any(ord(char) < 32 for char in value) for value in fields)):
                raise ValueError('Derleme planı geçersiz.')
            box = QMessageBox(self)
            box.setIcon(QMessageBox.Question)
            box.setWindowTitle('Windows derleme planı')
            box.setTextFormat(Qt.PlainText)
            box.setText('Bu kaynağın Windows derleme betiği bilgisayarında çalıştırılsın mı?')
            box.setInformativeText(
                'Betik · ' + fields[0] + '\nKurulum tarifi · ' + fields[1] +
                '\nBeklenen çıktı · ' + fields[2] + '\n\nBu işlem yerel Setup üretir.')
            approve = box.addButton('Onayla ve derle', QMessageBox.AcceptRole)
            reject = box.addButton('Vazgeç', QMessageBox.RejectRole)
            box.setDefaultButton(reject)
            box.exec()
            accepted = box.clickedButton() is approve
            from recovery_storage import write
            write(response, {'recipe_approval': plan['token'] if accepted else None})
        except (OSError, ValueError, KeyError, TypeError) as exc:
            self._append_detailed_log(str(exc))
            if self.worker is not None:
                self.worker.request_cancel()
