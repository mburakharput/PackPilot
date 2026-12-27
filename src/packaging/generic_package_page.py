"""Generic packaging source/metadata page builder.

Kept separate from the launch, signing and release authorization paths.
UI callbacks continue to call the existing MainWindow methods.
"""
from pathlib import Path
from zipfile import BadZipFile
from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import (QWidget, QHBoxLayout, QFormLayout, QLabel,
    QComboBox, QLineEdit, QPushButton, QFileDialog, QScrollArea, QCheckBox,
    QDialogButtonBox, QMenu)
from catalog import APPLICATIONS
from github_sync import REPOSITORIES
from source_drop_widgets import ProjectSourceField


class GenericPackagePageMixin:
    def _open_generic_package(self, checked=False, *, automatic=False, initial_format=None, release_source=False, release_version=None):
        from generic_exe import preview_project_type, suggest_package_name

        previous = self.stage_stack.currentWidget()
        previous_title = self.current_stage_title.text()
        previous_hint = self.current_stage_hint.text()
        previous_nav = next((key for key, button in self.primary_nav_buttons.items()
                             if key != 'package' and button.isChecked()), self.usage_mode)
        page = QScrollArea(self.stage_stack)
        page.setWidgetResizable(True)
        panel = QWidget()
        page.setWidget(panel)
        form = QFormLayout(panel)
        execution = QLabel('Kaynak yerelden veya GitHub’dan alınır. Derleme ve tanımlı testler bu bilgisayarda çalışır.')
        execution.setWordWrap(True)
        form.addRow(execution)
        source = ProjectSourceField()
        source.setProperty('managedAutomatic', bool(automatic or release_source))
        source.setAcceptDrops(True)
        source.setPlaceholderText('Proje dosyası, arşiv veya klasör bırakın')
        source.setToolTip('Dosyayı veya klasörü buraya bırakın ya da GitHub depo adresi girin.')
        source.setMinimumWidth(140)
        selected = APPLICATIONS.get(self.app_choice.currentText())
        preset = getattr(self, '_project_package_source_pending', None)
        self._project_package_source_pending = None
        initial_source = self._expert_profile_context()[2]
        if selected and self.source_mode == 'github':
            initial_source = REPOSITORIES.get(selected, '') or initial_source
        source.setText(preset or initial_source)
        row = QHBoxLayout()
        row.addWidget(source)
        pick = QPushButton('Kaynak seç…')
        pick.setObjectName('packageSourcePick')
        pick.setToolTip('Klasör, kaynak dosyası veya ZIP/RAR/7z arşivi seçin.')
        pick_menu = QMenu(pick)
        pick_file = pick_menu.addAction('Kaynak dosyası / ZIP / RAR / 7z seç…')
        pick_folder = pick_menu.addAction('Kaynak klasörü seç…')
        pick_file.triggered.connect(lambda: source.setText(
            QFileDialog.getOpenFileName(self, 'Kaynak dosyası veya arşivi seç', '',
                'Kaynak ve arşiv (*.zip *.rar *.7z *.tar *.gz *.py *.js *.json);;Tüm dosyalar (*)')[0]
            or source.text()))
        pick_folder.triggered.connect(lambda: source.setText(
            QFileDialog.getExistingDirectory(self, 'Kaynak klasörünü seç', source.text() if Path(source.text()).is_dir() else '')
            or source.text()))
        pick.setMenu(pick_menu)
        row.addWidget(pick)
        form.addRow('Kaynak', row)
        project_type = QLabel('Kaynak seçilmedi')
        project_type.setObjectName('packageDetectedTechnology')
        project_type.setTextFormat(Qt.PlainText)
        project_type.setWordWrap(True)
        form.addRow('Proje türü', project_type)
        entry = QLineEdit()
        entry.setPlaceholderText('Örn. src/main.py')
        form.addRow('Python başlangıç dosyası (isteğe bağlı)', entry)
        entry_label=form.labelForField(entry)
        recipe_choice = QComboBox()
        recipe_choice.addItem('Otomatik seçim', '')
        recipe_choice.setToolTip('Birden fazla .NET projesinde derlenecek projeyi seçin.')
        form.addRow('Derleme tarifi / .NET projesi', recipe_choice)
        selection_note = QLabel('')
        selection_note.setWordWrap(True)
        form.addRow('Tarif durumu', selection_note)
        selection_label=form.labelForField(selection_note)
        expected_output = QLabel('Kaynak seçildiğinde belirlenecek')
        expected_output.setWordWrap(True)
        form.addRow('Derleme yöntemi ve beklenen çıktı', expected_output)
        readiness = QLabel('Kaynak seçildiğinde araç ve test hazırlığı denetlenecek.')
        readiness.setWordWrap(True)
        readiness.setObjectName('packageReadinessSummary')
        form.addRow('İşlem öncesi hazırlık', readiness)
        name = QLineEdit(selected or 'Uygulamam')
        form.addRow('Uygulama adı', name)
        last_suggestion = name.text()

        def suggest():
            nonlocal last_suggestion
            if name.text() not in ('', last_suggestion):
                return
            proposed = suggest_package_name(source.text().strip())
            if proposed:
                from package_form_display import display_name
                proposed = display_name(proposed)
                last_suggestion = proposed
                name.setText(proposed)

        def inspect_source():
            readiness.setText('Kaynak hazırlığı yeniden denetleniyor; henüz test başarısı yok.')
            source_metadata=fill_project_fields()
            source.setProperty('windowsSuite', bool(source_metadata.get('composite')))
            from source_candidates import discover_candidates
            raw = source.text().strip()
            recipe_choice.clear()
            recipe_choice.addItem('Otomatik seçim', '')
            selection_note.setText('')
            expected_output.setText('Kaynak seçildiğinde belirlenecek')
            entry.setPlaceholderText('Örn. src/main.py')
            if not raw:
                project_type.setText('Kaynak seçilmedi')
                return
            try:
                if not Path(raw).expanduser().exists():
                    from generic_exe import repository
                    repository(raw)
                    project_type.setText('GitHub kaynağı indirildiğinde belirlenecek')
                    return
                if source.property('windowsSuite'):
                    project_type.setText(source_metadata['technology'])
                    expected_output.setText('Windows Setup · kaynakta tanımlanan Windows tarifi')
                    refresh_readiness(source_profile=source_metadata)
                    return
                if Path(raw).is_dir() and package_format.currentData() in ('setup', 'auto'):
                    from source_windows_recipe import discover
                    from project_roots import resolve_project_root
                    plan = discover(resolve_project_root(Path(raw).resolve()))
                    if plan:
                        readiness.setText('Windows tarifi bulundu: ' + plan['script'] +
                                          '\nBeklenen Setup: ' + plan['artifact'])
                        expected_output.setText('Windows Setup · kaynak tarifi')
                        project_type.setText('Windows · Inno Setup')
                        return
                options = discover_candidates(raw)
                for project in [*options['dotnet_projects'], *options.get('rust_recipes', [])]:
                    recipe_choice.addItem(project, project)
                if len(options['python_entries']) > 1:
                    selection_note.setText('Birden fazla Python giriş dosyası: ' +
                                           ', '.join(options['python_entries']) +
                                           ' — paketleme öncesi giriş dosyasını açıkça seçin.')
                    entry.setPlaceholderText('Zorunlu: ' + ', '.join(options['python_entries']))
                elif len(options['python_entries']) == 1 and not entry.text().strip():
                    entry.setText(options['python_entries'][0])
                    selection_note.setText('Python başlangıç dosyası otomatik seçildi.')
                if len(options['dotnet_projects']) > 1:
                    selection_note.setText('Birden fazla .NET projesi bulundu. Derlenecek projeyi seçmeden devam edilemez.')
                if len(options.get('rust_recipes', [])) > 1:
                    selection_note.setText('Birden fazla Cargo hedefi var. Derlenecek hedefi seçin.')
                kind = preview_project_type(raw)
                show_python = kind in ('python', 'unknown', 'multiple')
                entry.setVisible(show_python)
                if entry_label is not None:
                    entry_label.setVisible(show_python)
                windowed.setVisible(show_python)
                if not show_python:
                    windowed.setChecked(False)
                allow_tools.setVisible(kind == 'electron')
                if Path(raw).is_dir():
                    refresh_readiness()
                    from generic_build_plan import plan_candidate
                    preview = plan_candidate(raw, Path.home() / 'Package-Pilotage-Preview-Output')
                    if preview['engine'] and not preview['issues']:
                        labels = {'electron-installer-candidate':'Windows Setup', 'web-build-candidate':'Web dağıtımı',
                                  'dotnet-publish-directory-candidate':'Windows uygulaması', 'cpp-build-directory-candidate':'Windows uygulaması',
                                  'java-package-candidate':'Java uygulaması', 'rust-windows-payload-candidate':'Windows EXE + ZIP / Setup', 'rust-library-archive-candidate':'DLL arşivi', 'rust-wasm-archive-candidate':'Ham WASM arşivi', 'rust-web-archive-candidate':'Rust web ZIP', 'rust-wheel-archive-candidate':'Python wheel ZIP', 'rust-node-archive-candidate':'Node modülü ZIP', 'rust-tauri-bundle-archive-candidate':'Tauri NSIS/MSI ZIP', 'rust-leptos-server-archive-candidate':'Leptos sunucu + site ZIP'}
                        expected_output.setText(f"{preview['engine']} · {labels.get(preview['output_kind'], 'Windows EXE')}")
                    elif preview['selection_required']:
                        expected_output.setText('Birden fazla tarif var · seçim zorunlu')
                    elif preview['issues']:
                        expected_output.setText('Hazırlık gerekli · ' + ' '.join(preview['issues']))
                    else:
                        expected_output.setText('Derleme tarifi ayrıca doğrulanacak')
                else:
                    readiness.setText('Kaynak çalışma kopyasına alınınca araç ve test tarifi doğrulanacak. '
                                      'Henüz test, imza veya yayın kanıtı yok.')
                    expected_output.setText('Arşiv/GitHub çalışma kopyasında doğrulanacak')
                    if kind == 'electron':
                        from package_form_metadata import preview_fields
                        engine = preview_fields(raw).get('engine', 'Electron')
                        expected_output.setText(engine + ' · Windows Setup · tarif ve bağımlılıklar çalışma kopyasında doğrulanacak')
                project_type.setText({
                    'python': 'Python', 'electron': 'Electron', 'node': 'Node.js',
                    'web': 'Web uygulaması', 'dotnet': '.NET', 'cpp': 'C / C++',
                    'java': 'Java', 'rust': 'Rust / Cargo', 'browser-extension': 'Tarayıcı eklentisi',
                    'multiple': 'Birden fazla teknoloji algılandı',
                }.get(kind, 'Proje türü belirlenemedi'))
                if source_metadata.get('engine'):
                    project_type.setText(source_metadata['engine'])
            except (OSError, ValueError, RuntimeError, BadZipFile):
                project_type.setText('Kaynak okunamadı veya proje türü belirlenemedi')
                readiness.setText('Hazırlık kontrolü tamamlanamadı; kaynak ve tarifi kontrol edin.')
            suggest()

        def refresh_readiness(*, source_profile=None):
            raw = source.text().strip()
            if not raw or not Path(raw).is_dir():
                readiness.setText('Kaynak çalışma kopyasına alınınca hazırlık doğrulanacak; testler henüz çalışmadı.')
                return
            try:
                from preparation_status import inspect as inspect_preparation, text as preparation_text
                if source_profile is None and source.property('windowsSuite'):
                    from package_form_metadata import preview_fields
                    source_profile = preview_fields(raw)
                readiness.setText(preparation_text(inspect_preparation(raw,
                    recipe=recipe_choice.currentData() or None,
                    package_format=package_format.currentData() or 'auto', source_profile=source_profile)))
            except (OSError, ValueError, RuntimeError):
                readiness.setText('Hazırlık kontrolü tamamlanamadı; kaynak ve tarifi kontrol edin.')

        inspect_timer = QTimer(panel)
        inspect_timer.setSingleShot(True)
        inspect_timer.setInterval(200)
        inspect_timer.timeout.connect(inspect_source)
        def source_changed():
            entry.clear()
            inspect_timer.start()

        source.textChanged.connect(source_changed)
        package_format = QComboBox()
        for label, value in (('Otomatik seçim', 'auto'),
                             ('Windows kurulum dosyası (Setup.exe)', 'setup'),
                             ('Taşınabilir paket', 'portable')):
            package_format.addItem(label, value)
        if initial_format in ('auto', 'setup', 'portable'):
            package_format.setCurrentIndex(package_format.findData(initial_format))
        package_format.setObjectName('packageOutputFormat')
        recipe_choice.currentIndexChanged.connect(refresh_readiness)
        package_format.currentIndexChanged.connect(refresh_readiness)
        form.addRow('Çıktı biçimi', package_format)
        version = QLineEdit(self.version.text().strip() if automatic else '')
        version.setPlaceholderText('Proje sürümü · örn. 1.0.0')
        form.addRow('Sürüm', version)
        publisher = QLineEdit(self.publisher_name.text().strip())
        publisher.setPlaceholderText('Dosya özelliklerinde ve kurulumda görünen ad')
        form.addRow('Yayıncı adı', publisher)
        project_url = QLineEdit()
        project_url.setObjectName('packageProjectUrl')
        project_url.setPlaceholderText('GitHub veya pilotage-package.json adresi otomatik kullanılır')
        form.addRow('Proje web adresi (HTTPS)', project_url)
        persistent_id = QLineEdit()
        persistent_id.setObjectName('packageAppId')
        persistent_id.setPlaceholderText('Yükseltmede eski AppId; yeni projede URL üzerinden kalıcı üretilir')
        form.addRow('Kalıcı uygulama kimliği', persistent_id)
        license_path = QLineEdit()
        license_path.setObjectName('packageLicenseFile')
        license_path.setPlaceholderText('İsteğe bağlı; proje ayarındaki license_file da kullanılabilir')
        license_row = QHBoxLayout()
        license_row.addWidget(license_path)
        license_pick = QPushButton('Lisans seç…')
        license_pick.clicked.connect(lambda: license_path.setText(
            QFileDialog.getOpenFileName(self, 'Kurulum lisansını seç', '',
                                        'Lisans metni (*.txt *.rtf)')[0] or license_path.text()))
        license_row.addWidget(license_pick)
        form.addRow('Kurulum lisansı', license_row)
        icon_path = QLineEdit()
        icon_path.setPlaceholderText('Proje simgesini otomatik bul')
        icon_row = QHBoxLayout()
        icon_row.addWidget(icon_path)
        icon_pick = QPushButton('Simge seç…')
        icon_pick.clicked.connect(lambda: icon_path.setText(
            QFileDialog.getOpenFileName(self, 'Uygulama simgesini seç', '', 'Uygulama simgesi (*.ico *.png *.svg)')[0]
            or icon_path.text()))
        icon_row.addWidget(icon_pick)
        form.addRow('Uygulama simgesi', icon_row)
        windowed = QCheckBox('Konsol penceresini gizle (Python)')
        form.addRow(windowed)
        allow_tools = QCheckBox('Gerekli derleme araçlarını yalnız geçici çalışma alanına indir')
        allow_tools.setObjectName('packageAllowTemporaryTools')
        allow_tools.setToolTip('Beyan edilen Electron/electron-builder ve CI test araçları için. Genel araç kurulumu veya yayın yapmaz.')
        allow_tools.setChecked(self.config.get('allow_temporary_build_tools', False))
        form.addRow(allow_tools)
        from output_paths import DEFAULT_OUTPUT_FOLDER, desktop_path, startup_output_root
        desktop = desktop_path()
        destination = startup_output_root() or ((desktop if desktop.is_dir() else Path.home()) / DEFAULT_OUTPUT_FOLDER)
        output = QLineEdit(str(destination))
        output.setProperty('automaticOutputFolder', str(destination))
        output_row = QHBoxLayout()
        output_row.addWidget(output)
        output_pick = QPushButton('Değiştir…')
        if startup_output_root() is not None:
            output.setReadOnly(True)
            output_pick.setEnabled(False)
            output_pick.setToolTip('Çıktı hedefini Ayarlar → Geliştirici Profili bölümünde değiştirin')
        output_pick.clicked.connect(lambda: output.setText(
            QFileDialog.getExistingDirectory(self, 'Paket klasörünü seç', output.text()) or output.text()))
        output_row.addWidget(output_pick)
        form.addRow('Kaydedilecek klasör', output_row)
        # Refresh only values supplied by the previous source; preserve user edits.
        metadata_fields = {'version': version, 'publisher': publisher, 'url': project_url,
                           'app_id': persistent_id, 'license_file': license_path, 'icon': icon_path}
        suggested_values = {key: field.text() for key, field in metadata_fields.items()}
        def fill_project_fields():
            from package_form_metadata import preview_fields
            values = preview_fields(source.text().strip())
            for key, field in metadata_fields.items():
                # The user's target version is authoritative in Automatic Mode.
                # Source version is only a suggestion and must not replace it.
                if key == 'version' and automatic and self.version.text().strip():
                    continue
                if field.text() in ('', suggested_values[key]):
                    field.setText(values.get(key, ''))
                    suggested_values[key] = field.text()
            return values
        from package_form_layout import simplify
        summary_refresh, advanced_toggle = simplify(
            panel, form, source=source, project_type=project_type, name=name, version=version,
            publisher=publisher, icon_path=icon_path,
            advanced_fields=[entry, recipe_choice, selection_note, expected_output, publisher,
                             project_url, persistent_id, license_row, icon_row, windowed, allow_tools])
        def refresh_source_view():
            inspect_source()
            summary_refresh()
            selection_note.setVisible(bool(selection_note.text()))
            selection_label.setVisible(bool(selection_note.text()))
            if recipe_choice.count()>2 or 'Zorunlu:' in entry.placeholderText():
                advanced_toggle.setChecked(True)
        inspect_timer.timeout.disconnect(inspect_source)
        inspect_timer.timeout.connect(refresh_source_view)
        refresh_source_view()
        if release_source and release_version and not source.property('windowsSuite'):
            version.setText(release_version)
        # Stage 2 is the only editable source of user corrections. Seed the
        # existing packaging form with that app+source-specific context; never
        # skip its validation and evidence gates.
        from expert_project_profile import context_key
        profile_key = context_key(selected, self.source_mode, source.text().strip())
        corrected = self._expert_profile_edits.get(profile_key, {})
        for key, field in (('name', name), ('entry', entry), ('recipe', None),
                           ('version', version), ('publisher', publisher),
                           ('icon', icon_path), ('app_id', persistent_id), ('url', project_url)):
            if key not in corrected:
                continue
            # Stage 2 may still contain a source-version suggestion. The
            # explicitly chosen Automatic Mode target version takes precedence.
            if key == 'version' and automatic and self.version.text().strip():
                continue
            if key == 'recipe':
                match = recipe_choice.findData(corrected[key])
                if match >= 0:
                    recipe_choice.setCurrentIndex(match)
            elif field is not None:
                field.setText(corrected[key])
        notice = QLabel('Derleme ve proje testleri bu bilgisayarda çalışır.')
        notice.setWordWrap(True)
        form.addRow(notice)
        controls = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        controls.button(QDialogButtonBox.Ok).setText('Paketi hazırla')
        controls.button(QDialogButtonBox.Cancel).setText('Geri')
        controls.button(QDialogButtonBox.Cancel).setProperty('navigationOnly', True)
        controls.accepted.connect(lambda: self._start_generic_package(
            source, entry, name, output, windowed, package_format, version, publisher, icon_path, recipe_choice,
            project_url, persistent_id, license_path, allow_tools))
        def go_back():
            self.stage_stack.setCurrentWidget(previous)
            self._mark_primary_navigation(previous_nav)
            self.current_stage_title.setText(previous_title)
            self.current_stage_hint.setText(previous_hint)
            self.current_stage_title.setVisible(self.usage_mode != 'automatic')
            self.current_stage_hint.setVisible(self.usage_mode != 'automatic')
            for button, stage in self.stage_panels:
                button.setChecked(stage is previous)

        controls.rejected.connect(go_back)
        form.addRow(controls)
        from package_form_layout import standardize_form_controls
        standardize_form_controls(form)
        self._lock_page_during_job(page)
        if automatic and source.text().strip():
            from source_candidates import discover_candidates
            raw = source.text().strip()
            try:
                options = discover_candidates(raw) if Path(raw).exists() else None
            except (OSError, ValueError, BadZipFile):
                options = None
            metadata_ready = False
            if options is not None:
                try:
                    from archive_source import is_source_archive
                    from local_source_prepare import project_root_for_entry
                    from packaging_contract import identity
                    candidate = Path(raw)
                    if candidate.is_dir() or not is_source_archive(candidate):
                        candidate = candidate if candidate.is_dir() else project_root_for_entry(candidate)
                        identity(candidate, name.text(), version.text() or '0.0.0', publisher.text(),
                                 project_url=project_url.text(), app_id=persistent_id.text(),
                                 license_file=license_path.text() or None)
                        metadata_ready = True
                except (OSError, ValueError):
                    pass
            if options is not None and not options['selection_required'] and metadata_ready:
                old_form = getattr(self, '_automatic_generic_form', None)
                if old_form is not None:
                    old_form.deleteLater()
                self._automatic_generic_form = page
                self._start_generic_package(source, entry, name, output, windowed,
                                            package_format, version, publisher, icon_path, recipe_choice,
                                            project_url, persistent_id, license_path, allow_tools)
                return
        old_page = getattr(self, '_generic_package_page', None)
        if old_page is previous:
            previous, previous_title, previous_hint, previous_nav = self._generic_return_page
        self._generic_return_page = previous, previous_title, previous_hint, previous_nav
        if old_page is not None:
            self.stage_stack.removeWidget(old_page)
            old_page.setParent(None)
            old_page.deleteLater()
        self._generic_package_page = page
        self.stage_stack.addWidget(page)
        self.result_panel.hide()
        self.work_surface.show()
        self.stage_stack.show()
        self._update_workflow_visibility()
        self.stage_stack.setCurrentWidget(page)
        self._mark_primary_navigation('automatic' if automatic else 'release-center' if release_source else 'package')
        self._refresh_button_presentation()
        self.current_stage_title.setText('Otomatik paketleme · eksik bilgileri tamamla' if automatic else 'Projeden paket hazırla')
        self.current_stage_title.show()
        self.current_stage_hint.hide()
        for button, _ in self.stage_panels:
            button.setChecked(False)
