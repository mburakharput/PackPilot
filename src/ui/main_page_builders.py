"""Large Qt page builders extracted from main.py.

This mixin only constructs existing UI; it does not authorize or start jobs.
"""
from pathlib import Path
from PySide6.QtCore import Qt, QSize
from PySide6.QtWidgets import (QWidget, QVBoxLayout, QHBoxLayout, QGridLayout, QFormLayout, QStackedLayout,
    QLabel, QComboBox, QLineEdit, QPushButton, QScrollArea, QSizePolicy, QFrame, QTabWidget,
    QStyle, QListView, QPlainTextEdit, QGroupBox)
from catalog import CATEGORIES
from source_path_display import SOURCE_PLACEHOLDER
from source_drop_widgets import AutomaticSourceDropField, AutomaticSourceDropPage
from signing_key_directory import key_directory as configured_signing_directory

ROOT = Path(__file__).resolve().parents[2]
SIGNING_SETTINGS = Path.home() / '.paketleme-merkezi-signing.json'

class MainPageBuildersMixin:
    def _build_automatic_home(self):
        page = QScrollArea(self.stage_stack)
        page.setObjectName('automaticHomeScroll')
        page.setWidgetResizable(True)
        page.setFrameShape(QFrame.NoFrame)
        page.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        content = AutomaticSourceDropPage()
        content.sourceDropped.connect(self._accept_automatic_local_source)
        content.setObjectName('automaticHomePage')
        layout = QVBoxLayout(content)
        layout.setContentsMargins(12, 8, 12, 10)
        layout.setSpacing(9)
        self.automatic_home_layout = layout
        heading = QLabel('Kaynaktan yayına otomatik hazırlık')
        heading.setObjectName('pageTitle')
        layout.addWidget(heading)
        explanation = QLabel('Yerel dosya, klasör veya GitHub deposu seçin.')
        explanation.setWordWrap(True)
        explanation.setObjectName('subtitle')
        self.automatic_explanation = explanation
        layout.addWidget(explanation)
        source_heading = QLabel('Kaynak seçimi')
        source_heading.setObjectName('automaticSectionHeading')
        self.automatic_source_heading = source_heading
        layout.addWidget(source_heading)
        source_row = QGridLayout()
        source_row.setHorizontalSpacing(7)
        source_row.setVerticalSpacing(6)
        source_label = QLabel('Kaynak')
        self.automatic_source_label = source_label
        source_row.addWidget(source_label, 0, 0)
        self.automatic_github_source_button = QPushButton('GitHub')
        self.automatic_github_source_button.setObjectName('workflowModeButton')
        self.automatic_github_source_button.setCheckable(True)
        self.automatic_github_source_button.setFixedHeight(44)
        self.automatic_github_source_button.clicked.connect(lambda: self._set_source_mode('github'))
        source_row.addWidget(self.automatic_github_source_button, 0, 1)
        self.automatic_local_source_button = QPushButton('Yerel kaynak')
        self.automatic_local_source_button.setObjectName('workflowModeButton')
        self.automatic_local_source_button.setIcon(
            self.style().standardIcon(QStyle.SP_ComputerIcon))
        self.automatic_local_source_button.setCheckable(True)
        self.automatic_local_source_button.setFixedHeight(44)
        self.automatic_local_source_button.clicked.connect(lambda: self._set_source_mode('computer'))
        source_row.addWidget(self.automatic_local_source_button, 0, 2)
        self.automatic_source_browse = QPushButton('Kaynak dosyası seç…')
        self.automatic_source_browse.setObjectName('secondaryButton')
        self.automatic_source_browse.setProperty('skipButtonStandardization', True)
        self.automatic_source_browse.setFixedHeight(44)
        self.automatic_source_browse.setIcon(
            self.style().standardIcon(QStyle.SP_DialogOpenButton))
        self.automatic_source_browse.clicked.connect(self._choose_unified_local_source)
        self.automatic_source_browse.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self.automatic_local_picker = QWidget(content)
        picker_layout = QHBoxLayout(self.automatic_local_picker)
        picker_layout.setContentsMargins(0, 0, 0, 0)
        picker_layout.setSpacing(7)
        self.automatic_source_path = AutomaticSourceDropField()
        self.automatic_source_path.setReadOnly(True)
        self.automatic_source_path.setFixedHeight(44)
        self.automatic_source_path.setAcceptDrops(True)
        self.automatic_source_path.sourceDropped.connect(self._accept_automatic_local_source)
        self.automatic_source_path.sourcePickerRequested.connect(self._choose_unified_local_source)
        self.automatic_source_path.setPlaceholderText(SOURCE_PLACEHOLDER)
        self.automatic_source_path.setToolTip(
            'Kaynak klasörünüz korunur; işlem yalıtılmış bir kopyada yürütülür.')
        self.automatic_source_path.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        picker_layout.addWidget(self.automatic_source_path, 1)
        self.automatic_source_clear_button = QPushButton('Kaldır')
        self.automatic_source_clear_button.setObjectName('automaticSourceClearButton')
        self.automatic_source_clear_button.setProperty('skipButtonStandardization', True)
        self.automatic_source_clear_button.setSizePolicy(QSizePolicy.Fixed, QSizePolicy.Fixed)
        self.automatic_source_clear_button.setMinimumWidth(0)
        self.automatic_source_clear_button.setFixedSize(92, 44)
        self.automatic_source_clear_button.setStyleSheet('min-width: 0px; padding: 0px 10px;')
        self.automatic_source_clear_button.setToolTip('Seçili yerel kaynak dosyasını veya klasörünü kaldır')
        self.automatic_source_clear_button.setVisible(False)
        self.automatic_source_clear_button.clicked.connect(self._clear_local_source)
        self.automatic_source_path.textChanged.connect(
            lambda txt: self.automatic_source_clear_button.setVisible(bool(txt.strip())))
        picker_layout.addWidget(self.automatic_source_clear_button)
        picker_layout.addWidget(self.automatic_source_browse)
        source_row.addWidget(self.automatic_local_picker, 1, 0, 1, 3)
        # One visible selector. Its menu offers files/archives and folders.
        # The source field is also a drag-and-drop target.
        source_row.setColumnStretch(1, 1)
        source_row.setColumnStretch(2, 1)
        self.automatic_source_grid = source_row
        layout.addLayout(source_row)

        # Same transient component selection as Expert/Release: no independent
        # state or saved packaging preference lives in Automatic Mode.
        self.automatic_component_choice = QComboBox(content)
        self.automatic_component_choice.setObjectName('automaticSourceComponentChoice')
        self.automatic_component_choice.setAccessibleName('Uygulama bileşeni')
        self.automatic_component_choice.setMinimumHeight(40)
        self.automatic_component_choice.setToolTip(
            'Birden çok uygulama bulunduğunda yalnızca paketlenecek bileşeni seçin.')
        self.automatic_component_choice.currentIndexChanged.connect(self._select_source_component)
        self.automatic_component_choice.hide()
        layout.addWidget(self.automatic_component_choice)
        self.automatic_logo_choice = QComboBox(content)
        self.automatic_logo_choice.setAccessibleName('Uygulama simgesi')
        self.automatic_logo_choice.setMinimumHeight(40)
        self.automatic_logo_choice.setToolTip('Yalnızca birden fazla uygun logo bulunduğunda seçim gerekir.')
        self.automatic_logo_choice.currentIndexChanged.connect(self._select_source_logo)
        self.automatic_logo_choice.hide()
        layout.addWidget(self.automatic_logo_choice)


        # GitHub browsing is conditional. Local packages are derived from their
        # selected source, not from an unrelated catalog record.
        self.automatic_github_details = QWidget(content)
        github_details_layout = QVBoxLayout(self.automatic_github_details)
        github_details_layout.setContentsMargins(0, 0, 0, 0)
        github_details_layout.setSpacing(8)
        layout.addWidget(self.automatic_github_details)
        # Automatic Mode owns the visible category/application selectors. Home
        # has no global selection bar; Expert Mode retains its own source form.
        automatic_selection = QGridLayout()
        automatic_selection.setHorizontalSpacing(12)
        automatic_selection.setVerticalSpacing(12)
        automatic_selection.setColumnStretch(0, 1)
        automatic_selection.setColumnStretch(1, 1)
        automatic_category_label = QLabel('Kategori')
        automatic_category_label.setObjectName('automaticCategoryLabel')
        self.automatic_category_choice = QComboBox()
        self.automatic_category_choice.setObjectName('automaticCategoryChoice')
        self.automatic_category_choice.addItems(CATEGORIES)
        self.automatic_category_choice.setFixedSize(520, 44)
        self.automatic_category_choice.setSizePolicy(QSizePolicy.Fixed, QSizePolicy.Fixed)
        self.automatic_category_choice.setCurrentIndex(self.category_choice.currentIndex())
        self.automatic_category_choice.currentIndexChanged.connect(self.category_choice.setCurrentIndex)
        self.category_choice.currentIndexChanged.connect(self.automatic_category_choice.setCurrentIndex)
        automatic_selection.addWidget(automatic_category_label, 0, 0)
        automatic_selection.addWidget(self.automatic_category_choice, 1, 0)
        automatic_app_label = QLabel('Uygulama')
        automatic_app_label.setObjectName('automaticApplicationLabel')
        self.automatic_app_selection = QComboBox()
        self.automatic_app_selection.setObjectName('automaticApplicationChoice')
        self.automatic_app_selection.setModel(self.app_choice.model())
        self.automatic_app_selection.setCurrentIndex(self.app_choice.currentIndex())
        self.automatic_app_selection.setFixedSize(520, 44)
        self.automatic_app_selection.setSizePolicy(QSizePolicy.Fixed, QSizePolicy.Fixed)
        self.automatic_app_selection.currentIndexChanged.connect(self.app_choice.setCurrentIndex)
        self.app_choice.currentIndexChanged.connect(self.automatic_app_selection.setCurrentIndex)
        automatic_selection.addWidget(automatic_app_label, 0, 1)
        automatic_selection.addWidget(self.automatic_app_selection, 1, 1)
        self.automatic_category_label = automatic_category_label
        self.automatic_app_label = automatic_app_label
        self.automatic_selection_grid = automatic_selection
        github_details_layout.addLayout(automatic_selection)
        self.automatic_home_status = QLabel('')
        self.automatic_home_status.setObjectName('subtitle')
        self.automatic_home_status.setWordWrap(True)
        identity = QHBoxLayout()
        self.automatic_app_icon = QLabel()
        self.automatic_app_icon.setFixedSize(34, 34)
        identity.addWidget(self.automatic_app_icon)
        self.automatic_app_name = QLabel('')
        self.automatic_app_name.setObjectName('automaticAppName')
        self.automatic_app_name.setWordWrap(True)
        app_details = QVBoxLayout()
        app_details.setSpacing(2)
        app_details.addWidget(self.automatic_app_name)
        app_details.addWidget(self.automatic_home_status)
        identity.addLayout(app_details, 1)
        version_row = QHBoxLayout()
        version_label = QLabel('Hedef sürüm')
        version_row.addWidget(version_label)
        self.automatic_version_input = QLineEdit(self.version.text())
        self.automatic_version_input.setPlaceholderText('Örn. 1.2.3')
        self.automatic_version_input.setMinimumWidth(120)
        self.automatic_version_input.setMaximumWidth(240)
        self.automatic_version_input.setFixedHeight(44)
        self.automatic_version_input.setAccessibleName('Yeni paket sürümü')
        version_label.setBuddy(self.automatic_version_input)
        self.automatic_version_input.textChanged.connect(self._automatic_version_changed)
        self.automatic_version_input.textEdited.connect(self._remember_automatic_target)
        self.version.textChanged.connect(self._sync_automatic_version)
        self.version.textChanged.connect(lambda _value: self._refresh_automatic_home())
        version_row.addWidget(self.automatic_version_input)
        suggest = QPushButton('Sürüm öner')
        suggest.setObjectName('secondaryButton')
        suggest.setProperty('skipButtonStandardization', True)
        self.automatic_suggest_version_button = suggest
        suggest.setToolTip('Seçili uygulamanın son kararlı yayınına göre sürüm öner')
        suggest.clicked.connect(self._suggest_version)
        suggest.setFixedHeight(44)
        version_row.addWidget(suggest)
        version_row.addStretch(1)
        automatic_identity_card = QFrame()
        automatic_identity_card.setObjectName('expertSourceIdentityCard')
        identity_outer = QVBoxLayout(automatic_identity_card)
        identity_outer.setContentsMargins(14, 10, 14, 10)
        identity_outer.setSpacing(8)
        self.automatic_identity_layout = identity_outer
        identity_outer.addLayout(identity)
        self.automatic_intelligence_summary = QLabel('Kaynak tanıma: geçerli önizleme yok.')
        self.automatic_intelligence_summary.setObjectName('automaticIntelligenceSummary')
        self.automatic_intelligence_summary.setTextFormat(Qt.PlainText)
        self.automatic_intelligence_summary.setWordWrap(True)
        identity_outer.addWidget(self.automatic_intelligence_summary)
        github_details_layout.addWidget(automatic_identity_card)

        # The target version belongs to the job, so keep it accessible in both
        # GitHub and local modes even when the catalog selectors are hidden.
        self.automatic_target_version_row = QWidget(content)
        target_version_layout = QVBoxLayout(self.automatic_target_version_row)
        target_version_layout.setContentsMargins(0, 0, 0, 0)
        target_version_layout.addLayout(version_row)

        self.automatic_package_correction = QFrame(content)
        self.automatic_package_correction.setObjectName('automaticPackageCorrection')
        correction_layout = QVBoxLayout(self.automatic_package_correction)
        self.automatic_package_issue = QLabel()
        self.automatic_package_issue.setTextFormat(Qt.PlainText)
        self.automatic_package_issue.setWordWrap(True)
        correction_layout.addWidget(self.automatic_package_issue)
        self.automatic_package_identity_form = QFormLayout()
        self.automatic_package_identity_form.setRowWrapPolicy(QFormLayout.WrapLongRows)
        self.automatic_package_identity_form.setFieldGrowthPolicy(QFormLayout.AllNonFixedFieldsGrow)
        correction_layout.addLayout(self.automatic_package_identity_form)
        self.automatic_package_identity_inputs = {}
        for key, label in (('name', 'Uygulama adı'), ('publisher', 'Yayıncı')):
            field = QLineEdit()
            field.setAccessibleName(label)
            field.setMaxLength(256)
            self.automatic_package_identity_inputs[key] = field
            self.automatic_package_identity_form.addRow(label, field)
        self.automatic_package_output = QLineEdit()
        self.automatic_package_output.setMinimumWidth(0)
        self.automatic_package_output.setAccessibleName('Çıktı klasörü')
        self.automatic_package_identity_form.addRow('Çıktı klasörü', self.automatic_package_output)
        self.automatic_package_output_browse = QPushButton('Klasör seç…')
        self.automatic_package_output_browse.clicked.connect(self._choose_automatic_package_output)
        correction_layout.addWidget(self.automatic_package_output_browse, 0, Qt.AlignLeft)
        self.automatic_package_continue = QPushButton('Devam et')
        self.automatic_package_continue.setObjectName('automaticPackageContinue')
        self.automatic_package_continue.clicked.connect(self._continue_automatic_package_correction)
        correction_layout.addWidget(self.automatic_package_continue, 0, Qt.AlignLeft)
        self.automatic_package_correction.hide()
        target_version_layout.addWidget(self.automatic_package_correction)

        self.automatic_local_profile_card = QFrame(content)
        self.automatic_local_profile_card.setObjectName('automaticLocalProfileCard')
        local_profile_layout = QVBoxLayout(self.automatic_local_profile_card)
        local_profile_layout.setContentsMargins(14, 10, 14, 10)
        local_profile_layout.setSpacing(6)
        title = QLabel('Kaynak bilgileri')
        title.setObjectName('automaticSectionHeading')
        local_profile_layout.addWidget(title)
        self.automatic_local_profile_status = QLabel('Kaynak seçilmedi')
        self.automatic_local_profile_status.setObjectName('subtitle')
        self.automatic_local_profile_status.setWordWrap(True)
        local_profile_layout.addWidget(self.automatic_local_profile_status)
        self.automatic_local_release_target = QLabel()
        self.automatic_local_release_target.setObjectName('subtitle')
        self.automatic_local_release_target.setTextFormat(Qt.PlainText)
        self.automatic_local_release_target.setWordWrap(True)
        local_profile_layout.addWidget(self.automatic_local_release_target)
        self.automatic_local_source_location = QLabel('')
        self.automatic_local_source_location.setTextFormat(Qt.PlainText)
        self.automatic_local_source_location.setTextInteractionFlags(Qt.TextSelectableByMouse)
        self.automatic_local_source_location.setWordWrap(True)
        self.automatic_local_source_location.setObjectName('automaticLocalSourceLocation')
        # Compact two-column summary; technical metadata is optional disclosure.
        self.automatic_local_profile_values = {}
        summary_grid = QGridLayout()
        summary_grid.setContentsMargins(0, 4, 0, 0)
        summary_grid.setHorizontalSpacing(16)
        summary_grid.setVerticalSpacing(7)
        summary_keys = (('name', 'Uygulama'), ('technology', 'Teknoloji'),
                        ('version', 'Kaynak sürümü'), ('publisher', 'Yayıncı'))
        detailed_keys = (('entry', 'Başlangıç dosyası'), ('recipe', 'Derleme tarifi'),
                         ('test_recipe', 'Test tarifi'), ('app_id', 'Uygulama kimliği'),
                         ('url', 'Proje adresi'), ('icon', 'Simge kaynağı'))
        for index, (key, caption) in enumerate(summary_keys):
            fact = QWidget(self.automatic_local_profile_card)
            fact_layout = QVBoxLayout(fact)
            fact_layout.setContentsMargins(0, 0, 0, 0)
            fact_layout.setSpacing(2)
            title = QLabel(caption)
            title.setObjectName('automaticLocalFactTitle')
            value = QLabel('—')
            value.setObjectName('automaticLocalProfile' + key.title().replace('_', ''))
            value.setTextFormat(Qt.PlainText)
            value.setTextInteractionFlags(Qt.TextSelectableByMouse)
            value.setWordWrap(False)
            value.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
            fact_layout.addWidget(title)
            fact_layout.addWidget(value)
            summary_grid.addWidget(fact, index // 2, index % 2)
            self.automatic_local_profile_values[key] = value
        summary_grid.setColumnStretch(0, 1)
        summary_grid.setColumnStretch(1, 1)
        local_profile_layout.addLayout(summary_grid)
        self.automatic_local_details_toggle = QPushButton('Teknik ayrıntıları göster  ▾')
        self.automatic_local_details_toggle.setObjectName('secondaryButton')
        self.automatic_local_details_toggle.setProperty('buttonRole', 'compact')
        self.automatic_local_details_toggle.setProperty('skipButtonStandardization', True)
        self.automatic_local_details_toggle.setCheckable(True)
        self.automatic_local_details_toggle.setFixedSize(220, 36)
        self.automatic_local_details_toggle.setSizePolicy(QSizePolicy.Fixed, QSizePolicy.Fixed)
        local_profile_layout.addWidget(self.automatic_local_details_toggle, 0, Qt.AlignLeft)
        self.automatic_local_details_panel = QWidget(self.automatic_local_profile_card)
        details_grid = QGridLayout(self.automatic_local_details_panel)
        details_grid.setContentsMargins(0, 4, 0, 0)
        details_grid.setHorizontalSpacing(16)
        details_grid.setVerticalSpacing(8)
        details_grid.addWidget(self.automatic_local_source_location, 0, 0, 1, 2)
        for index, (key, caption) in enumerate(detailed_keys):
            fact = QWidget(self.automatic_local_details_panel)
            fact_layout = QVBoxLayout(fact)
            fact_layout.setContentsMargins(0, 0, 0, 0)
            fact_layout.setSpacing(2)
            title = QLabel(caption)
            title.setObjectName('automaticLocalFactTitle')
            value = QLabel('—')
            value.setObjectName('automaticLocalProfile' + key.title().replace('_', ''))
            value.setTextFormat(Qt.PlainText)
            value.setTextInteractionFlags(Qt.TextSelectableByMouse)
            value.setWordWrap(True)
            fact_layout.addWidget(title)
            fact_layout.addWidget(value)
            details_grid.addWidget(fact, 1 + index // 2, index % 2)
            self.automatic_local_profile_values[key] = value
        details_grid.setColumnStretch(0, 1)
        details_grid.setColumnStretch(1, 1)
        self.automatic_local_details_panel.hide()
        self.automatic_local_details_toggle.toggled.connect(
            lambda expanded: (
                self.automatic_local_details_panel.setVisible(expanded),
                self.automatic_local_details_toggle.setText(
                    'Teknik ayrıntıları gizle  ▴' if expanded else 'Teknik ayrıntıları göster  ▾')))
        local_profile_layout.addWidget(self.automatic_local_details_panel)
        layout.addWidget(self.automatic_local_profile_card)

        # The same per-application delivery preference is read by Expert mode.
        from delivery_mode_policy import LABELS, mode_description, saved_mode, store_mode
        mode_row = QHBoxLayout()
        mode_label = QLabel('Üretim yöntemi')
        self.automatic_delivery_mode = QComboBox(content)
        self.automatic_delivery_mode.setObjectName('automaticDeliveryMode')
        for label, key in LABELS:
            self.automatic_delivery_mode.addItem(label, key)
        self.automatic_delivery_mode.setFixedHeight(44)
        self.automatic_delivery_mode.setMaximumWidth(520)
        self.automatic_delivery_mode.setToolTip('İstenen yöntem uygun değilse işlem durdurulur; başka çıktı sessizce üretilmez.')
        self.automatic_delivery_mode.setCurrentIndex(max(0, self.automatic_delivery_mode.findData(saved_mode(self.config))))
        self.automatic_delivery_mode_hint = QLabel(mode_description(self.automatic_delivery_mode.currentData() or 'auto'), content)
        self.automatic_delivery_mode_hint.setObjectName('automaticDeliveryModeHint')
        self.automatic_delivery_mode_hint.setWordWrap(True)
        self.automatic_portable_preview = QLabel(content)
        self.automatic_portable_preview.setObjectName('automaticPortablePreview')
        self.automatic_portable_preview.setWordWrap(True)
        self.automatic_portable_preview.setTextFormat(Qt.PlainText)
        self.automatic_portable_preview.hide()

        def refresh_automatic_delivery_preview():
            selected_code = self.automatic_delivery_mode.currentData() or 'auto'
            self.automatic_delivery_mode_hint.setText(mode_description(selected_code))
            self.automatic_delivery_mode_hint.setVisible(selected_code != 'auto')
            if selected_code != 'portable_exe':
                self.automatic_portable_preview.hide()
                return
            from portable_exe_support import describe_portable_preview
            detected = getattr(self, '_expert_source_detected_profile', {}) or {}
            context = self._expert_profile_context() if callable(getattr(self, '_expert_profile_context', None)) else ('', '', '')
            from output_paths import configured_output_root
            out_dir = str(configured_output_root() or '')
            info = describe_portable_preview(
                technology=detected.get('technology', 'Belirlenmedi'),
                recipe=detected.get('recipe') or detected.get('_discovered_build_plan') or '',
                app_name=detected.get('name', ''),
                version=(self.automatic_version_input.text().strip() if hasattr(self, 'automatic_version_input') else '') or detected.get('version', ''),
                output_dir=out_dir,
                source_path=context[2] if len(context) >= 3 and context[1] == 'computer' else '',
                test_plan=detected.get('_discovered_test_plan') or '',
            )
            self.automatic_portable_preview.setText(
                f"Algılanan teknoloji: {info['technology']}\n"
                f"Derleme hedefi: {info['build_target']}\n"
                f"EXE adı: {info['exe_name']}\n"
                f"Çıktı türü: {info['output_type']}\n"
                f"Gerekli bağımlılıklar: {info['dependencies']}\n"
                f"Hedef klasör: {info['output_dir']}\n"
                f"Uygulanacak testler: {info['tests']}"
            )
            self.automatic_portable_preview.show()

        self._refresh_automatic_delivery_preview = refresh_automatic_delivery_preview

        def update_delivery_mode(_index):
            from package_customization_panel import _app_id
            app = _app_id(self)
            store_mode(self.config, self.automatic_delivery_mode.currentData(), app or None)
            self._save_config()
            refresh_automatic_delivery_preview()
        self.automatic_delivery_mode.currentIndexChanged.connect(update_delivery_mode)
        mode_row.addWidget(mode_label)
        mode_row.addWidget(self.automatic_delivery_mode, 1)
        layout.addLayout(mode_row)
        layout.addWidget(self.automatic_delivery_mode_hint)
        layout.addWidget(self.automatic_portable_preview)
        refresh_automatic_delivery_preview()
        self.automatic_action_grid = QWidget()
        self.automatic_action_grid.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        actions = QGridLayout(self.automatic_action_grid)
        actions.setAlignment(Qt.AlignLeft | Qt.AlignTop)
        self.automatic_action_layout = actions
        actions.setHorizontalSpacing(10)
        actions.setVerticalSpacing(8)
        cards = (
            ('Kurulum dosyası oluştur', 'Kaynağı denetle, test et ve Windows kurulum paketini hazırla.',
             self._automatic_build, QStyle.SP_DialogSaveButton),
            ('Yeni sürüm hazırla', 'Doğrulanmış paketten GitHub taslağı hazırlama aşamasına geç.',
             self._automatic_prepare_publish, QStyle.SP_ArrowUp),
            ('Hazır paketi kontrol et', 'Var olan imza ve güncelleme kanıtını doğrula; yeniden derleme yapma.',
             self._automatic_import_package, QStyle.SP_DialogApplyButton),
            ('Önceki işlemler', 'İş geçmişini ve doğrulanmış kanıtları görüntüle.',
             self._automatic_history, QStyle.SP_BrowserReload),
        )
        self.automatic_action_cards = {}
        for index, (title, hint, handler, icon) in enumerate(cards):
            button = QPushButton(title)
            button.setObjectName('automaticActionCard')
            button.setIcon(self.style().standardIcon(icon))
            button.setIconSize(QSize(22, 22))
            button.setMinimumHeight(72)
            button.setMinimumWidth(320)
            if title == 'Yeni sürüm hazırla':
                button.setObjectName('automaticPrimaryAction')
                button.setProperty('skipButtonStandardization', True)
                button.setFixedHeight(44)
                button.setMinimumWidth(180)
            button.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Fixed)
            button.setToolTip(title + '\n' + hint)
            button.setProperty('cardTitle', {
                'Kurulum dosyası oluştur': 'Paket hazırla',
                'Yeni sürüm hazırla': 'Hazırla ve yayımla',
                'Hazır paketi kontrol et': 'Paketi kontrol et',
                'Önceki işlemler': 'Geçmişi gör',
            }[title])
            button.setProperty('cardHint', hint)
            button.clicked.connect(handler)
            actions.addWidget(button, index // 2, index % 2)
            self.automatic_action_cards[title] = button
            button.setVisible(title == 'Yeni sürüm hazırla')
        actions.setColumnStretch(0, 0)
        actions.setColumnStretch(1, 0)
        # Optional review is selected BEFORE starting work; no artificial delay.
        from PySide6.QtWidgets import QCheckBox
        self.automatic_audit_choice = QCheckBox('Denetim Modu · tamamlanan aşamaları sonradan incele', content)
        self.automatic_audit_choice.setObjectName('automaticAuditChoice')
        self.automatic_audit_choice.setToolTip('İşlemler gerçek hızında çalışır. Gerçek aşama olayları kaydedilir; sonra tek tek incelenebilir.')
        layout.addWidget(self.automatic_audit_choice)
        self.automatic_audit_review_button = QPushButton('Aşamaları incele')
        self.automatic_audit_review_button.setObjectName('automaticAuditReview')
        self.automatic_audit_review_button.setProperty('skipButtonStandardization', True)
        self.automatic_audit_review_button.setFixedHeight(36)
        self.automatic_audit_review_button.setEnabled(False)
        self.automatic_audit_review_button.setToolTip('Bu çalıştırmada kaydedilen gerçek aşama olaylarını gösterir.')
        self.automatic_audit_review_button.clicked.connect(self._show_automatic_audit)
        self.automatic_job_layout = QGridLayout()
        self.automatic_job_layout.setContentsMargins(0, 0, 0, 0)
        self.automatic_job_layout.setSpacing(8)
        self.automatic_job_layout.addWidget(self.automatic_target_version_row, 0, 0)
        self.automatic_job_layout.addWidget(self.automatic_action_grid, 1, 0)
        layout.addLayout(self.automatic_job_layout)
        layout.addWidget(self.automatic_audit_review_button, 0, Qt.AlignLeft)
        self.automatic_resume_release = QPushButton('Yayına devam et')
        self.automatic_resume_release.setObjectName('secondaryButton')
        self.automatic_resume_release.clicked.connect(self._resume_pending_release)
        self.automatic_resume_release.hide()
        layout.addWidget(self.automatic_resume_release, 0, Qt.AlignLeft)
        self.automatic_resume_build = QPushButton('Paketlemeye devam et')
        self.automatic_resume_build.setObjectName('secondaryButton')
        self.automatic_resume_build.clicked.connect(self._resume_automatic_build)
        self.automatic_resume_build.hide()
        layout.addWidget(self.automatic_resume_build, 0, Qt.AlignLeft)

        self.automatic_progress_panel = QFrame(self)
        self.automatic_progress_panel.setObjectName('automaticProgressPanel')
        self.automatic_progress_panel.setMaximumHeight(40)
        progress_layout = QVBoxLayout(self.automatic_progress_panel)
        progress_layout.setContentsMargins(8, 4, 8, 4)
        progress_layout.setSpacing(1)
        # The journal heading already labels this area; avoid a second title.

        self.automatic_progress_rows = {}
        self._automatic_progress_states = {}
        for key, title in (
            ('source', 'Kaynaklar hazırlanıyor'),
            ('app', 'Uygulama kontrol ediliyor'),
            ('tests', 'Testler çalıştırılıyor'),
            ('setup', 'Kurulum dosyası oluşturuluyor'),
            ('security', 'Güvenlik kontrolü yapılıyor'),
            ('files', 'Dosyalar doğrulanıyor'),
            ('result', 'Sonuç hazırlanıyor'),
            ('cleanup', 'Geçici dosyalar temizleniyor'),
        ):
            row = QLabel()
            row.setObjectName('automaticProgressRow')
            row.setWordWrap(True)
            row.setMaximumHeight(21)
            row.setVisible(False)
            progress_layout.addWidget(row)
            self.automatic_progress_rows[key] = (title, row)
            self._automatic_progress_states[key] = 'Bekliyor'
        self.automatic_progress_panel.setVisible(False)
        layout.addStretch(1)
        page.setWidget(content)
        return page


    def _reflow_workflow_steps(self):
        if not hasattr(self, 'stage_panels') or len(self.stage_panels) < 7:
            return
        if not hasattr(self, 'workflow_toolbar'):
            while self.sidebar_layout.count():
                item = self.sidebar_layout.takeAt(0)
                if item.widget():
                    item.widget().hide()
                if item.layout():
                    item.layout().deleteLater()
            self.workflow_toolbar = QWidget()
            row = QHBoxLayout(self.workflow_toolbar)
            row.setContentsMargins(0, 0, 0, 0)
            row.setSpacing(8)
            self.workflow_toolbar_labels = []
            self.workflow_source_choice = QComboBox()
            self.workflow_source_choice.addItem('GitHub', 'github')
            self.workflow_source_choice.addItem('Yerel kaynak', 'computer')
            self.workflow_source_choice.activated.connect(lambda _: self._set_source_mode(self.workflow_source_choice.currentData()))
            self.workflow_execution_choice = QComboBox()
            self.workflow_execution_choice.addItem('Bu bilgisayar', 'local')
            self.workflow_execution_choice.addItem('GitHub Actions', 'actions')
            self.workflow_execution_choice.activated.connect(lambda _: self._set_execution_mode(self.workflow_execution_choice.currentData()))
            self.workflow_stage_choice = QComboBox()
            self.workflow_stage_choice.activated.connect(lambda _: self._select_stage(self.workflow_stage_choice.currentData()))
            for title, combo in (('Kaynak', self.workflow_source_choice), ('Çalıştırma', self.workflow_execution_choice), ('Aşama', self.workflow_stage_choice)):
                label = QLabel(title)
                row.addWidget(label)
                self.workflow_toolbar_labels.append(label)
                combo.setAccessibleName(title)
                combo.setToolTip(title)
                combo.setMinimumWidth(0)
                combo.setMinimumContentsLength(4)
                combo.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
                combo.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
                row.addWidget(combo, 2 if title == 'Aşama' else 1)
            # An application-scoped, editable project profile belongs solely to
            # stage 2. Suggestions are never treated as build/test evidence.
            # The actual editable profile is the *only* configuration form.
            # Do not reintroduce separate read-only Uygulama/Kaynak/Sürüm
            # summary fields above these controls.
            config_section = self._expert_stage_sections[0]
            profile_card = QWidget()
            profile_card.setObjectName('expertProjectProfile')
            # Compact two-column configuration: preserve the 44 px editor
            # height, but use available width instead of the old 520 px row.
            profile_form = QGridLayout(profile_card)
            profile_form.setContentsMargins(0, 0, 0, 0)
            profile_form.setHorizontalSpacing(12)
            profile_form.setVerticalSpacing(9)
            profile_form.setColumnStretch(0, 1)
            profile_form.setColumnStretch(1, 1)
            profile_note = QLabel('Algılanan bilgiler öneridir; eksik olanları düzenleyebilirsiniz. Doğrulama test veya derleme kanıtı değildir.')
            profile_note.setWordWrap(True)
            profile_note.setObjectName('expertProfileHelp')
            advanced_profile_card = QWidget()
            advanced_profile_card.setObjectName('expertProjectAdvancedProfile')
            advanced_profile_form = QGridLayout(advanced_profile_card)
            advanced_profile_form.setContentsMargins(0, 0, 0, 0)
            advanced_profile_form.setHorizontalSpacing(12)
            advanced_profile_form.setVerticalSpacing(9)
            advanced_profile_form.setColumnStretch(0, 1)
            advanced_profile_form.setColumnStretch(1, 1)
            self.expert_profile_inputs = {}
            for key, label in (
                    ('name', 'Uygulama adı'), ('technology', 'Proje teknolojisi'),
                    ('entry', 'Giriş dosyası'), ('recipe', 'Derleme tarifi'),
                    ('version', 'Kaynak sürümü'), ('publisher', 'Yayıncı'),
                    ('icon', 'Uygulama simgesi'), ('app_id', 'Uygulama kimliği'),
                    ('url', 'Proje adresi')):
                field = QLineEdit()
                field.setObjectName('expertProfile_' + key)
                field.setPlaceholderText('Kaynak hazırlanırken belirlenecek' if key == 'technology' else 'Belirlenmedi · gerekirse doldurun')
                field.setReadOnly(key in ('technology', 'version'))
                if key not in ('technology', 'version'):
                    field.textEdited.connect(lambda value, name=key: self._edit_expert_profile(name, value))
                caption = QLabel(label)
                caption.setObjectName('expertSourceFieldLabel')
                field.setFixedHeight(44)
                field.setMinimumWidth(0)
                field.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
                # Preserve the original bound editor. A label sits above each
                # field and both columns share the width of the form container.
                field_group = QWidget()
                group_layout = QVBoxLayout(field_group)
                group_layout.setContentsMargins(0, 0, 0, 0)
                group_layout.setSpacing(4)
                group_layout.addWidget(caption)
                group_layout.addWidget(field)
                main_keys = ('name', 'technology', 'entry', 'recipe', 'version')
                if key in main_keys:
                    position = main_keys.index(key)
                    form = profile_form
                else:
                    position = ('publisher', 'icon', 'app_id', 'url').index(key)
                    form = advanced_profile_form
                form.addWidget(field_group, position // 2, position % 2)
                self.expert_profile_inputs[key] = field
            config_section['field_layout'].addWidget(profile_card)
            # Source-inspection failures must not silently look like missing
            # project metadata. Keep the warning local to the editable form.
            self.expert_profile_inspection_warning = QLabel('')
            self.expert_profile_inspection_warning.setObjectName('expertProfileInspectionWarning')
            self.expert_profile_inspection_warning.setWordWrap(True)
            self.expert_profile_inspection_warning.setStyleSheet('color: #f0b95a;')
            self.expert_profile_inspection_warning.hide()
            config_section['field_layout'].addWidget(self.expert_profile_inspection_warning)
            self.expert_configuration_result = QLabel('')
            self.expert_configuration_result.setObjectName('expertConfigInlineSuccess')
            self.expert_configuration_result.setWordWrap(True)
            self.expert_configuration_result.setStyleSheet('color: #219a67;')
            self.expert_configuration_result.hide()
            config_section['field_layout'].addWidget(self.expert_configuration_result)
            # Optional identity fields belong immediately below the Version row,
            # not inside the unrelated Advanced tools drawer. Reuse the original
            # bound QLineEdit objects: editing and source-derived updates are intact.
            # Use the empty right-hand cell beside Source version rather than
            # adding another full-width row beneath the compact editor grid.
            # Keep the actual details panel below the whole main form.
            extra_toggle = QPushButton('Ek Bilgiler  ▾')
            extra_toggle.setObjectName('expertProfileExtraToggle')
            extra_toggle.setProperty('navigationOnly', True)
            extra_toggle.setProperty('buttonRole', 'compact')
            extra_toggle.setCheckable(True)
            extra_toggle.setFixedHeight(44)
            extra_toggle.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
            extra_toggle.setToolTip('Yayıncı, uygulama simgesi, uygulama kimliği ve proje adresi')
            extra_toggle_cell = QWidget()
            extra_toggle_cell.setObjectName('expertProfileExtraToggleCell')
            extra_toggle_cell_layout = QVBoxLayout(extra_toggle_cell)
            extra_toggle_cell_layout.setContentsMargins(0, 0, 0, 0)
            extra_toggle_cell_layout.setSpacing(4)
            extra_toggle_cell_layout.addWidget(QLabel('Diğer bilgiler'))
            extra_toggle_cell_layout.addWidget(extra_toggle)
            profile_form.addWidget(extra_toggle_cell, 2, 1)
            extra_details = QWidget()
            extra_details.setObjectName('expertProfileExtraDetails')
            extra_details_row = QHBoxLayout(extra_details)
            extra_details_row.setContentsMargins(0, 0, 0, 0)
            extra_details_row.setSpacing(0)
            advanced_profile_card.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Preferred)
            extra_details_row.addWidget(advanced_profile_card, 1)
            extra_details.setVisible(False)
            config_section['field_layout'].addWidget(extra_details)
            def toggle_extra(checked):
                extra_details.setVisible(checked)
                extra_toggle.setText('Ek Bilgiler  ▴' if checked else 'Ek Bilgiler  ▾')
            extra_toggle.toggled.connect(toggle_extra)
            self.expert_profile_extra_toggle = extra_toggle
            self.expert_profile_extra_details = extra_details
            # Preserve the existing advanced action handlers without repeating
            # the same identity fields in the Advanced tools drawer.
            config_section['advanced'].insertWidget(0, config_section['details_widget'])
            config_section['advanced'].insertWidget(0, profile_note)
            source_details = self._expert_stage_sections[1]['details']
            # Source management uses the same selection/validation path as
            # Automatic Mode. Legacy workflow widgets remain available to the
            # handlers but no longer form a second visible source selector.
            source_details.insertWidget(0, self.workflow_toolbar)
            source_details.insertWidget(1, self.local_source_row)
            self.workflow_toolbar.hide()
            self.local_source_row.hide()
            expert_source = AutomaticSourceDropPage()
            expert_source.setObjectName('expertSourceSelectionPanel')
            expert_source.sourceDropped.connect(self._accept_automatic_local_source)
            expert_source_layout = QGridLayout(expert_source)
            expert_source_layout.setContentsMargins(0, 2, 0, 2)
            expert_source_layout.setHorizontalSpacing(16)
            expert_source_layout.setVerticalSpacing(12)
            # The approved reference has one aligned label column and a
            # bounded control column; leftover desktop width remains empty.
            # Do not let input widgets stretch across an ultrawide window.
            expert_source_layout.setColumnMinimumWidth(0, 240)
            source_control_width = 520  # Application and source fields: 520 × 44.
            source_mode_width = 480  # Source-type buttons keep their earlier 236 + 8 + 236 layout.
            expert_source_layout.setColumnStretch(1, 0)
            expert_source_layout.setColumnStretch(2, 1)

            category_caption = QLabel('Kategori')
            category_caption.setObjectName('expertSourceFieldLabel')
            self.category_choice.setObjectName('expertSourceCategoryChoice')
            self.category_choice.setFixedSize(source_control_width, 44)
            self.category_choice.setSizePolicy(QSizePolicy.Fixed, QSizePolicy.Fixed)
            self.category_choice.setToolTip('Windows uygulamaları veya Chrome / Edge eklentileri')
            expert_source_layout.addWidget(category_caption, 1, 0)
            expert_source_layout.addWidget(self.category_choice, 1, 1)
            self.expert_category_caption = category_caption

            app_caption = QLabel('Katalog kaydı (isteğe bağlı)')
            app_caption.setObjectName('expertSourceFieldLabel')
            self.expert_app_selection = QComboBox()
            self.expert_app_selection.setObjectName('expertSourceApplicationChoice')
            self.expert_app_selection.setContextMenuPolicy(Qt.CustomContextMenu)
            self.expert_app_selection.customContextMenuRequested.connect(self._expert_repository_menu)
            self.expert_app_selection.setToolTip('GitHub uygulamasını seçin. Depo adresini elle girmek için sağ tıklayın.')
            self.expert_app_selection.setModel(self.app_choice.model())
            self.expert_app_selection.setCurrentIndex(self.app_choice.currentIndex())
            self.expert_app_selection.currentIndexChanged.connect(self.app_choice.setCurrentIndex)
            self.app_choice.currentIndexChanged.connect(self.expert_app_selection.setCurrentIndex)
            self.expert_app_selection.setFixedHeight(44)
            self.expert_app_selection.setFixedWidth(source_control_width)
            self.expert_app_selection.setSizePolicy(QSizePolicy.Fixed, QSizePolicy.Fixed)
            # Keep the combo within a 520 x 44 frame: stylesheet updates and
            # grid stretch must not shorten its visible control height.
            app_choice_frame = QWidget()
            app_choice_frame.setObjectName('expertSourceApplicationFrame')
            app_choice_frame.setFixedSize(source_control_width, 44)
            app_choice_frame_layout = QHBoxLayout(app_choice_frame)
            app_choice_frame_layout.setContentsMargins(0, 0, 0, 0)
            app_choice_frame_layout.setSpacing(0)
            app_choice_frame_layout.addWidget(self.expert_app_selection)
            expert_source_layout.addWidget(app_caption, 2, 0)
            expert_source_layout.addWidget(app_choice_frame, 2, 1)
            self.expert_app_caption = app_caption
            self.expert_app_choice_frame = app_choice_frame

            source_caption = QLabel('Kaynak türü')
            source_caption.setObjectName('expertSourceFieldLabel')
            choice_group = QWidget()
            choice_row = QHBoxLayout(choice_group)
            choice_row.setContentsMargins(0, 0, 0, 0)
            choice_row.setSpacing(8)
            self.expert_github_source_button = QPushButton('GitHub')
            self.expert_github_source_button.setObjectName('workflowModeButton')
            self.expert_github_source_button.setCheckable(True)
            self.expert_github_source_button.setFixedSize((source_mode_width - 8) // 2, 44)
            self.expert_github_source_button.clicked.connect(lambda: self._set_source_mode('github'))
            choice_row.addWidget(self.expert_github_source_button)
            self.expert_local_source_button = QPushButton('Yerel kaynak')
            self.expert_local_source_button.setObjectName('workflowModeButton')
            self.expert_local_source_button.setCheckable(True)
            self.expert_local_source_button.setFixedSize((source_mode_width - 8) // 2, 44)
            self.expert_local_source_button.setIcon(self.style().standardIcon(QStyle.SP_ComputerIcon))
            self.expert_local_source_button.clicked.connect(lambda: self._set_source_mode('computer'))
            choice_row.addWidget(self.expert_local_source_button)
            choice_row.addStretch(1)
            expert_source_layout.addWidget(source_caption, 0, 0)
            choice_group.setFixedWidth(source_mode_width)
            choice_group.setFixedHeight(44)
            expert_source_layout.addWidget(choice_group, 0, 1)

            source_area_label = QLabel('Kaynak alanı')
            source_area_label.setObjectName('expertSourceFieldLabel')
            source_area = QWidget()
            source_area_layout = QStackedLayout(source_area)
            source_area_layout.setContentsMargins(0, 0, 0, 0)
            source_area_layout.setStackingMode(QStackedLayout.StackOne)
            self.expert_source_repository = QLineEdit()
            self.expert_source_repository.setObjectName('expertSourceRepository')
            self.expert_source_repository.setClearButtonEnabled(True)
            self.expert_source_repository.editingFinished.connect(self._accept_expert_repository)
            self.expert_source_repository.setFixedHeight(44)
            self.expert_source_repository.setFixedWidth(source_control_width)
            self.expert_source_repository.setPlaceholderText('https://github.com/sahip/depo veya sahip/depo')
            self.expert_source_repository.setText(self.source.text())
            source_area_layout.addWidget(self.expert_source_repository)
            # GitHub and local sources use the exact same full-width frame.
            # Clicking anywhere on the local field opens the unified file/folder
            # picker; dropping an entry updates the very same field.
            local_source_widget = QWidget()
            local_source_row = QHBoxLayout(local_source_widget)
            local_source_row.setContentsMargins(0, 0, 0, 0)
            local_source_row.setSpacing(6)
            self.expert_source_path = AutomaticSourceDropField()
            self.expert_source_path.setObjectName('expertSourceDropField')
            self.expert_source_path.setReadOnly(True)
            self.expert_source_path.setFixedHeight(44)
            self.expert_source_path.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
            self.expert_source_path.setAcceptDrops(True)
            self.expert_source_path.setPlaceholderText(SOURCE_PLACEHOLDER)
            self.expert_source_path.setCursor(Qt.PointingHandCursor)
            self.expert_source_path.setToolTip('Dosya, ZIP/RAR/7z veya klasör seçmek için tıklayın ya da buraya sürükleyin')
            self.expert_source_path.sourcePickerRequested.connect(
                lambda: self._choose_unified_local_source(independent=True))
            self.expert_source_path.sourceDropped.connect(self._accept_expert_local_source)
            local_source_row.addWidget(self.expert_source_path, 1)
            self.expert_source_clear_button = QPushButton('Kaldır')
            self.expert_source_clear_button.setObjectName('expertSourceClearButton')
            self.expert_source_clear_button.setProperty('skipButtonStandardization', True)
            self.expert_source_clear_button.setSizePolicy(QSizePolicy.Fixed, QSizePolicy.Fixed)
            self.expert_source_clear_button.setMinimumWidth(0)
            self.expert_source_clear_button.setFixedSize(92, 44)
            self.expert_source_clear_button.setStyleSheet('min-width: 0px; padding: 0px 10px;')
            self.expert_source_clear_button.setToolTip('Seçili yerel kaynak dosyasını veya klasörünü kaldır')
            self.expert_source_clear_button.setVisible(False)
            self.expert_source_clear_button.clicked.connect(self._clear_local_source)
            self.expert_source_path.textChanged.connect(
                lambda txt: self.expert_source_clear_button.setVisible(bool(txt.strip())))
            local_source_row.addWidget(self.expert_source_clear_button)
            local_source_widget.setFixedSize(source_control_width, 44)
            self.expert_source_local_group = local_source_widget
            source_area_layout.addWidget(local_source_widget)
            self.expert_source_area_stack = source_area_layout
            source_area.setFixedWidth(source_control_width)
            source_area.setFixedHeight(44)
            expert_source_layout.addWidget(source_area_label, 2, 0)
            self.expert_source_area_label = source_area_label
            self.expert_source_area = source_area
            expert_source_layout.addWidget(source_area, 2, 1)
            self.expert_component_choice = QComboBox()
            self.expert_component_choice.setAccessibleName('Uygulama bileşeni')
            self.expert_component_choice.setMinimumHeight(40)
            self.expert_component_choice.currentIndexChanged.connect(self._select_source_component)
            self.expert_component_choice.hide()
            expert_source_layout.addWidget(self.expert_component_choice, 4, 1)
            self.expert_logo_choice = QComboBox()
            self.expert_logo_choice.setAccessibleName('Uygulama simgesi')
            self.expert_logo_choice.setMinimumHeight(40)
            self.expert_logo_choice.currentIndexChanged.connect(self._select_source_logo)
            self.expert_logo_choice.hide()
            expert_source_layout.addWidget(self.expert_logo_choice, 5, 1)
            self.expert_source_panel = expert_source
            source_details.insertWidget(0, expert_source)
        self.workflow_header.hide()
        for button in (self.github_source_button, self.local_source_button, self.local_mode_button, self.actions_mode_button):
            button.hide()
        for button, _ in self.stage_panels[:7]:
            button.hide()
        labels = self._workflow_stage_labels(self.category_choice.currentText() == 'Tarayıcı Eklentileri')
        if self.source_mode == 'computer' and 1 in labels:
            labels[1] = 'Yerel kaynak ve sürüm'
        combo = self.workflow_stage_choice
        combo.blockSignals(True)
        combo.clear()
        for number, (index, title) in enumerate(labels.items(), 1):
            combo.addItem(f'{number}/{len(labels)} · {title}', index)
        combo.setCurrentIndex(combo.findData(self.stage_stack.currentIndex()))
        combo.blockSignals(False)
        for combo, value in ((self.workflow_source_choice, self.source_mode), (self.workflow_execution_choice, self.execution_mode)):
            combo.blockSignals(True)
            combo.setCurrentIndex(combo.findData(value))
            combo.blockSignals(False)
        self.workflow_source_choice.model().item(0).setEnabled(self.github_source_button.isEnabled())
        self.workflow_execution_choice.model().item(1).setEnabled(self.source_mode != 'computer' and self.actions_mode_button.isEnabled())
        self.workflow_execution_choice.setVisible(self.category_choice.currentText() != 'Tarayıcı Eklentileri')
        # The expert stage is already selected by the shared horizontal tabs.
        self.workflow_stage_choice.hide()
        for label in self.workflow_toolbar_labels:
            label.setVisible(label.text() != 'Aşama' and self.workflow_toolbar.width() >= 700
                             and (label.text() != 'Çalıştırma' or self.workflow_execution_choice.isVisible()))
        self.nav_scroll.setFixedHeight(44)
        self._fit_workflow_height()


    def _build_settings_page(self, setup_row):
        """Ayarları tek sayfa içinde, bağımsız kategorilerle ve sabit kayıt alanıyla sun."""
        page = QWidget()
        page.setObjectName('settingsPage')
        outer = QVBoxLayout(page)
        outer.setContentsMargins(10, 8, 10, 8)
        outer.setSpacing(8)
        tabs = QTabWidget()
        self.settings_tabs = tabs
        tabs.tabBar().setDrawBase(False)
        tabs.setObjectName('settingsTabs')
        tabs.setDocumentMode(True)
        self.settings_tabs = tabs
        outer.addWidget(tabs, 1)
        tabs.setMinimumHeight(180)

        appearance_page = QWidget()
        appearance_layout = QVBoxLayout(appearance_page)
        appearance_layout.setContentsMargins(12, 14, 12, 12)
        appearance_layout.setSpacing(12)
        appearance_title = QLabel('Temel ayarlar')
        appearance_title.setObjectName('releaseChooserHeading')
        appearance_layout.addWidget(appearance_title)
        appearance_description = QLabel('Görünüm, başlangıç, işlem günlüğü ve pencere tercihleri.')
        appearance_description.setObjectName('releaseChooserSubtitle')
        appearance_description.setWordWrap(True)
        appearance_layout.addWidget(appearance_description)
        preferences = QFormLayout()
        preferences.setRowWrapPolicy(QFormLayout.WrapAllRows)
        preferences.setFieldGrowthPolicy(QFormLayout.AllNonFixedFieldsGrow)
        preferences.setVerticalSpacing(7)
        preferences.setHorizontalSpacing(10)
        self.settings_theme = QComboBox()
        self.settings_theme.addItems(['Koyu tema', 'Açık tema'])
        self.settings_theme.setCurrentIndex(self.theme.currentIndex())
        preferences.addRow('Varsayılan görünüm', self.settings_theme)
        self.settings_mode = QComboBox()
        self.settings_mode.addItem('Yerel işlem', 'local')
        self.settings_mode.addItem('GitHub Actions', 'actions')
        self.settings_mode.setCurrentIndex(1 if self.config.get('default_execution_mode') == 'actions' else 0)
        self.settings_mode.setToolTip('Uzman Modu için varsayılan çalışma yöntemi; Otomatik Modun yayın güvenliğini değiştirmez.')
        preferences.addRow('Varsayılan çalışma yöntemi', self.settings_mode)
        self.settings_start_category = QComboBox()
        self.settings_start_category.addItem('Uygulamalar', 'applications')
        self.settings_start_category.addItem('Eklentiler', 'extensions')
        self.settings_start_category.setCurrentIndex(1 if self.config.get('default_start_category') == 'extensions' else 0)
        self.settings_start_category.setToolTip('Otomatik Modun ilk açılışındaki kategori; Uzman Modu Windows kaynağıyla başlar.')
        preferences.addRow('Otomatik Mod başlangıç kategorisi', self.settings_start_category)
        self.settings_journal_visibility = QComboBox()
        self.settings_journal_visibility.addItem('Gizli (varsayılan)', False)
        self.settings_journal_visibility.addItem('Açık', True)
        self.settings_journal_visibility.setCurrentIndex(1 if self.config.get('journal_start_visible') is True else 0)
        self.settings_journal_visibility.setToolTip(
            'Uygulama açıldığında günlüğün görünürlüğü. Yeni bir işlem başlayınca günlük otomatik açılır.')
        preferences.addRow('Günlüğün başlangıç görünümü', self.settings_journal_visibility)
        self.settings_window_layout = QComboBox()
        self.settings_window_layout.addItem('Kompakt pencere (900 × 640)', 'compact')
        self.settings_window_layout.addItem('Geniş pencere (1280 × 850)', 'wide')
        self.settings_window_layout.setCurrentIndex(0 if self.config.get('window_layout', 'wide') == 'compact' else 1)
        preferences.addRow('Pencere düzeni', self.settings_window_layout)
        for combo in (self.settings_theme, self.settings_mode, self.settings_start_category, self.settings_journal_visibility, self.settings_window_layout):
            combo.setMinimumHeight(44)
            combo.setMinimumWidth(160)
            combo.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
            combo.setView(QListView(combo))
        appearance_layout.addLayout(preferences)
        appearance_note = QLabel('Tercihler yalnızca bu bilgisayarda saklanır. Günlük kayıtları görünürlük ayarından etkilenmez.')
        appearance_note.setObjectName('releaseChooserSubtitle')
        appearance_note.setWordWrap(True)
        appearance_layout.addWidget(appearance_note)
        appearance_layout.addStretch(1)
        appearance_scroll = QScrollArea()
        appearance_scroll.setWidgetResizable(True)
        appearance_scroll.setFrameShape(QFrame.NoFrame)
        appearance_scroll.setWidget(appearance_page)
        tabs.addTab(appearance_scroll, 'Görünüm')

        from package_global_defaults_panel import install as install_package_defaults
        install_package_defaults(self, tabs)

        publisher_page = QScrollArea()
        publisher_page.setWidgetResizable(True)
        publisher_page.setFrameShape(QFrame.NoFrame)
        publisher_page.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        publisher_body = QWidget()
        publisher_layout = QVBoxLayout(publisher_body)
        publisher_layout.setContentsMargins(12, 10, 12, 12)
        publisher_layout.setSpacing(8)

        # Compact sections share consistent spacing; existing save handlers
        # remain independent (publisher, repository, output target, signing keys).
        def profile_heading(title, description=None):
            if publisher_layout.count():
                separator = QFrame()
                separator.setFrameShape(QFrame.HLine)
                separator.setObjectName('developerProfileSeparator')
                publisher_layout.addWidget(separator)
            heading = QLabel(title)
            heading.setObjectName('releaseChooserHeading')
            publisher_layout.addWidget(heading)
            if description:
                detail = QLabel(description)
                detail.setObjectName('releaseChooserSubtitle')
                detail.setWordWrap(True)
                publisher_layout.addWidget(detail)
            return heading

        def _profile_card(title, description=''):
            card = QGroupBox(title)
            card_layout = QVBoxLayout(card)
            card_layout.setContentsMargins(12, 12, 12, 12)
            card_layout.setSpacing(8)
            if description:
                detail = QLabel(description)
                detail.setObjectName('releaseChooserSubtitle')
                detail.setWordWrap(True)
                card_layout.addWidget(detail)
            publisher_layout.addWidget(card)
            return card_layout

        def _fit_profile_button(button):
            button.setMinimumHeight(40)
            button.setMinimumWidth(0)
            button.setMaximumWidth(16777215)
            button.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
            button.setProperty('skipButtonStandardization', True)
            return button

        win_pub_card = _profile_card('Windows Yayıncısı')
        self.settings_publisher_name = QLineEdit()
        self.settings_publisher_name.setObjectName('settingsPublisherName')
        self.settings_publisher_name.setMaxLength(80)
        self.settings_publisher_name.setPlaceholderText('Yayıncı adı (örn. mburakharput)')
        self.settings_publisher_name.setToolTip('Yayıncı adını değiştirir; App ID ve imza anahtarları korunur.')
        win_pub_card.addWidget(self.settings_publisher_name)
        publisher_buttons = QHBoxLayout()
        publisher_buttons.setSpacing(8)
        repo_button = _fit_profile_button(QPushButton('Bu depo için kaydet'))
        owner_button = _fit_profile_button(QPushButton('Tüm depolarımda kullan'))
        repo_button.clicked.connect(lambda: self._save_settings_publisher(False))
        owner_button.clicked.connect(lambda: self._save_settings_publisher(True))
        publisher_buttons.addWidget(repo_button, 1)
        publisher_buttons.addWidget(owner_button, 1)
        win_pub_card.addLayout(publisher_buttons)

        gh_pub_card = _profile_card('GitHub Yayın Deposu', 'Ortak yayın hedefi · Depo kimliği korunur.')
        self.settings_release_repository = QComboBox()
        self.settings_release_repository.setObjectName('settingsReleaseRepository')
        self.settings_release_repository.addItem('Depoları yüklemek için listele', None)
        self.settings_release_repository.currentIndexChanged.connect(self._selected_release_repository_changed)
        gh_pub_card.addWidget(self.settings_release_repository)
        release_actions = QHBoxLayout()
        release_actions.setSpacing(8)
        self.settings_release_refresh = _fit_profile_button(QPushButton('Depoları listele'))
        self.settings_release_refresh.clicked.connect(self._refresh_settings_release_repositories)
        self.settings_release_save = _fit_profile_button(QPushButton('Depoyu kaydet'))
        self.settings_release_save.clicked.connect(self._save_settings_release_repository)
        release_actions.addWidget(self.settings_release_refresh, 1)
        release_actions.addWidget(self.settings_release_save, 1)
        gh_pub_card.addLayout(release_actions)
        self.settings_release_repository_id = QLabel('GitHub ID: Henüz seçilmedi')
        self.settings_release_repository_id.setObjectName('settingsReleaseRepositoryId')
        gh_pub_card.addWidget(self.settings_release_repository_id)
        self.settings_release_message = QLabel('Kayıtlı yayın deposu tüm modlarda kullanılır.')
        self.settings_release_message.setObjectName('releaseChooserSubtitle')
        self.settings_release_message.setWordWrap(True)
        gh_pub_card.addWidget(self.settings_release_message)

        out_card = _profile_card('Derleme Çıktıları', 'Otomatik, Uzman ve Yayın Merkezi için ortak hedef.')
        self.settings_build_output = QLineEdit()
        self.settings_build_output.setObjectName('settingsBuildOutputDirectory')
        self.settings_build_output.setReadOnly(True)
        self.settings_build_output.setToolTip('Değişiklik yalnızca sonraki derlemeler için geçerlidir.')
        out_card.addWidget(self.settings_build_output)
        output_actions = QHBoxLayout()
        output_actions.setSpacing(8)
        self.settings_build_output_browse = _fit_profile_button(QPushButton('Klasör seç'))
        self.settings_build_output_browse.setObjectName('settingsBuildOutputBrowse')
        self.settings_build_output_browse.clicked.connect(self._choose_settings_build_output)
        self.settings_build_output_new = _fit_profile_button(QPushButton('Yeni oluştur'))
        self.settings_build_output_new.clicked.connect(self._create_settings_build_output)
        self.settings_build_output_save = _fit_profile_button(QPushButton('Hedefi kaydet'))
        self.settings_build_output_save.clicked.connect(self._save_settings_build_output)
        output_actions.addWidget(self.settings_build_output_browse, 1)
        output_actions.addWidget(self.settings_build_output_new, 1)
        output_actions.addWidget(self.settings_build_output_save, 1)
        out_card.addLayout(output_actions)
        self.settings_build_output_status = QLabel('Kaydedilen hedef sonraki derlemelerde kullanılır.')
        self.settings_build_output_status.setObjectName('releaseChooserSubtitle')
        self.settings_build_output_status.setWordWrap(True)
        out_card.addWidget(self.settings_build_output_status)

        keys_card = _profile_card('Ed25519 İmza Anahtarları', 'Anahtarlar doğrulanarak güvenle taşınır.')
        signing_folder_row = QHBoxLayout()
        signing_folder_row.setSpacing(8)
        self.settings_key_directory = QLineEdit(str(configured_signing_directory(SIGNING_SETTINGS)))
        self.settings_key_directory.setReadOnly(True)
        self.settings_key_directory.setObjectName('settingsKeyDirectory')
        self.settings_key_directory.setToolTip('Özel anahtarlar için yerel, eşitlenmeyen bir dizin tercih edin.')
        signing_folder_row.addWidget(self.settings_key_directory, 1)
        choose_keys_folder = QPushButton('Değiştir')
        choose_keys_folder.setObjectName('secondaryButton')
        choose_keys_folder.clicked.connect(self._choose_signing_directory)
        choose_keys_folder.setMinimumHeight(40)
        choose_keys_folder.setMinimumWidth(104)
        choose_keys_folder.setSizePolicy(QSizePolicy.Fixed, QSizePolicy.Fixed)
        choose_keys_folder.setProperty('skipButtonStandardization', True)
        signing_folder_row.addWidget(choose_keys_folder)
        keys_card.addLayout(signing_folder_row)
        trust_records_btn = QPushButton('Güven kayıtları ve anahtar rotasyonu…')
        trust_records_btn.setObjectName('openTrustRecordsButton')
        trust_records_btn.setProperty('skipButtonStandardization', True)
        trust_records_btn.setMinimumHeight(38)
        def _open_trust_records():
            from trust_records_dialog import TrustRecordsDialog
            dialog = TrustRecordsDialog(
                self,
                root=ROOT,
                config=self.config,
                signing_settings=SIGNING_SETTINGS,
                projects=getattr(self, 'project_meta', {}),
            )
            dialog.exec()
        trust_records_btn.clicked.connect(_open_trust_records)
        keys_card.addWidget(trust_records_btn)
        publisher_layout.addStretch(1)
        publisher_page.setWidget(publisher_body)
        tabs.addTab(publisher_page, 'Geliştirici Profili')

        tools_root = QWidget()
        tools_root_layout = QVBoxLayout(tools_root)
        tools_root_layout.setContentsMargins(12, 12, 12, 12)
        tools_root_layout.setSpacing(10)

        header_box = QVBoxLayout()
        header_box.setSpacing(3)
        tools_title = QLabel('Gerekli araçlar')
        tools_title.setObjectName('releaseChooserHeading')
        header_box.addWidget(tools_title)
        tools_intro = QLabel('Python, Git, Inno Setup ve mühendislik araçlarını ayrı sekmelerden yönetin.')
        tools_intro.setObjectName('releaseChooserSubtitle')
        tools_intro.setWordWrap(True)
        header_box.addWidget(tools_intro)
        tools_root_layout.addLayout(header_box)

        tools_subtabs = QTabWidget()
        tools_subtabs.setObjectName('toolsSubTabs')
        self.tools_subtabs = tools_subtabs

        # Tab 1: Araç Kontrolü & Kurulum
        basic_scroll = QScrollArea()
        basic_scroll.setWidgetResizable(True)
        basic_scroll.setFrameShape(QFrame.NoFrame)
        basic_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        basic_body = QWidget()
        basic_layout = QVBoxLayout(basic_body)
        basic_layout.setContentsMargins(6, 10, 6, 8)
        basic_layout.setSpacing(12)

        python_group = QGroupBox('Derleme Python Ortamı')
        python_row = QHBoxLayout(python_group)
        python_row.setContentsMargins(12, 10, 12, 10)
        python_row.setSpacing(10)
        python_button = QPushButton('Derleme Python’unu seç…')
        python_button.clicked.connect(self._choose_build_python)
        python_button.setSizePolicy(QSizePolicy.Fixed, QSizePolicy.Fixed)
        self.build_python_label = QLabel(self.config.get('build_python') or 'Python otomatik seçilecek.')
        self.build_python_label.setWordWrap(True)
        python_row.addWidget(self.build_python_label, 1)
        python_row.addWidget(python_button)
        basic_layout.addWidget(python_group)

        check_group = QGroupBox('Araç Kontrolü ve Kurulum')
        check_layout = QVBoxLayout(check_group)
        check_layout.setContentsMargins(12, 10, 12, 10)
        check_layout.setSpacing(10)
        check_layout.addWidget(self.tools_button)
        check_layout.addLayout(setup_row)
        self.tools_report = QPlainTextEdit()
        self.tools_report.setReadOnly(True)
        self.tools_report.setMinimumHeight(180)
        self.tools_report.setPlaceholderText('Araç durumunu görmek için kontrolü başlatın. Sonuçlar burada görünür.')
        check_layout.addWidget(self.tools_report, 1)
        basic_layout.addWidget(check_group, 1)

        basic_scroll.setWidget(basic_body)
        tools_subtabs.addTab(basic_scroll, 'Araç Kontrolü ve Kurulum')

        # Tab 2: Mühendislik Merkezi
        eng_scroll = QScrollArea()
        eng_scroll.setWidgetResizable(True)
        eng_scroll.setFrameShape(QFrame.NoFrame)
        eng_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        eng_body = QWidget()
        eng_body.setMinimumWidth(0)
        eng_layout = QVBoxLayout(eng_body)
        eng_layout.setContentsMargins(4, 8, 8, 8)
        eng_layout.setSpacing(8)
        from packpilot_core.ui.engineering_center_panel import install_engineering_center
        install_engineering_center(
            self,
            eng_layout,
            root_dir=ROOT,
            cache_dir=Path.home() / '.package-pilotage' / 'build-cache',
        )
        eng_layout.addStretch(1)
        eng_scroll.setWidget(eng_body)
        tools_subtabs.addTab(eng_scroll, 'Mühendislik Merkezi')

        tools_root_layout.addWidget(tools_subtabs, 1)
        self.tools_tab = tools_root
        tabs.addTab(tools_root, 'Gerekli Araçlar')
        github_settings = QWidget()
        github_layout = QVBoxLayout(github_settings)
        github_layout.setContentsMargins(12, 14, 12, 12)
        github_layout.setSpacing(10)
        github_title = QLabel('GitHub bağlantısı')
        github_title.setObjectName('releaseChooserHeading')
        github_layout.addWidget(github_title)
        github_hint = QLabel('Hesabını bir kez bağladıktan sonra erişebildiğin kaynak depolarını ve Public yayın depolarını seçebilirsin.')
        github_hint.setWordWrap(True)
        github_layout.addWidget(github_hint)
        github_layout.addLayout(self.github_account_row)
        github_layout.addStretch(1)
        tabs.addTab(github_settings, 'GitHub')

        # The update checker is independent from display preferences. Keep the
        # established signed-update checks; merely give them their own page.
        updates_body = QWidget()
        updates_layout = QVBoxLayout(updates_body)
        updates_layout.setContentsMargins(12, 14, 12, 12)
        updates_layout.setSpacing(10)
        update_title = QLabel('Güncelleme')
        update_title.setObjectName('releaseChooserHeading')
        updates_layout.addWidget(update_title)
        update_hint = QLabel('Yeni sürümleri denetle. İndirme ve doğrulama mevcut güven zinciri üzerinden yürür.')
        update_hint.setObjectName('releaseChooserSubtitle')
        update_hint.setWordWrap(True)
        updates_layout.addWidget(update_hint)
        from app_update_panel import AppUpdatePanel
        self.app_update_panel = AppUpdatePanel(ROOT, updates_body)
        self.app_update_panel.status_changed.connect(self._sidebar_update_status_changed)
        self._sidebar_update_status_changed(self.app_update_panel.status.text())
        updates_layout.addWidget(self.app_update_panel)
        updates_layout.addStretch(1)
        tabs.addTab(updates_body, 'Güncelleme')
        tabs.tabBar().hide()  # One shared horizontal strip controls all sections.

        # Kaydet alt çubukta sabit: araçlar sayfası kaydırılsa bile görünür.
        footer = QHBoxLayout()
        local_note = QLabel('Tercihler yalnızca bu bilgisayarda saklanır.')
        local_note.setObjectName('settingsFooterNote')
        local_note.setWordWrap(True)
        footer.addWidget(local_note)
        footer.addStretch(1)
        self.settings_back_button = QPushButton('← Ana Sayfaya dön')
        self.settings_back_button.setObjectName('secondaryButton')
        self.settings_back_button.setToolTip('Kaydedilmemiş değişiklikler varsa çıkmadan önce uyarır.')
        self.settings_back_button.clicked.connect(self._close_settings)
        footer.addWidget(self.settings_back_button)
        self.settings_back_button.hide()  # The shared header checks unsaved settings.
        save = QPushButton('Ayarları kaydet')
        save.setObjectName('settingsSaveButton')
        save.setMinimumHeight(44)
        save.setMinimumWidth(160)
        save.clicked.connect(self._save_settings)
        footer.addWidget(save)
        outer.addLayout(footer)
        self.settings_page = page
        self.stage_stack.addWidget(page)
        self.stage_titles.append('Ayarlar')
        self.stage_hints.append('Temel ayarlar, geliştirici profili, araçlar, GitHub ve güncelleme.')
        self.stage_panels.append((self.settings_button, page))


