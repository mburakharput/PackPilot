"""Build primary navigation, source/mode sidebar and central work surface.

Construction only: all callbacks and permission gates stay on MainWindow.
The order of widget creation and signal connections matches the original
MainWindow.__init__ implementation.
"""
from pathlib import Path
from PySide6.QtCore import Qt, QSize
from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import (QFrame, QHBoxLayout, QVBoxLayout, QLabel, QLineEdit,
    QMenu, QPushButton, QScrollArea, QSizePolicy, QStackedWidget, QStyle, QWidget)
from navigation_structure import NAVIGATION_GROUPS

ROOT = Path(__file__).resolve().parents[2]


def initialize_navigation_workspace(self, layout, heading_row):
        workspace = QHBoxLayout()
        workspace.setSpacing(10)
        self.primary_navigation = QFrame()
        self.primary_navigation.setObjectName('primaryNavigation')
        # Full labels require a readable width; compact windows use a popup menu.
        self.primary_navigation.setFixedWidth(216)
        primary_nav_layout = QVBoxLayout(self.primary_navigation)
        primary_nav_layout.setContentsMargins(8, 12, 8, 10)
        primary_nav_layout.setSpacing(6)
        primary_heading = QLabel('MENÜ')
        primary_heading.setObjectName('sectionEyebrow')
        primary_nav_layout.addWidget(primary_heading)
        self.primary_nav_buttons = {}
        # On smaller windows the exact same destinations stay reachable via
        # a full-label popup, rather than shrinking or truncating the buttons.
        self.compact_navigation_button = QPushButton('☰ Menü')
        self.compact_navigation_button.setObjectName('compactNavigationButton')
        self.compact_navigation_button.setToolTip('Ana menüyü aç; tüm bölüm adları tam gösterilir')
        self.compact_navigation_button.setAccessibleName('Ana menüyü aç')
        self.compact_navigation_button.setMinimumHeight(36)
        self.compact_navigation_button.setVisible(False)
        self.compact_navigation_menu = QMenu(self.compact_navigation_button)
        self.compact_navigation_button.setMenu(self.compact_navigation_menu)
        heading_row.insertWidget(1, self.compact_navigation_button)
        self.compact_nav_actions = {}
        # Six permanent main entries. All sub-destinations live in the SAME
        # horizontal tab strip above the work area (never in the left sidebar).
        self.nested_nav_buttons = {}
        self.nested_nav_frames = {}
        self.compact_submenus = {}
        primary_handlers = {
            'home': self._open_dashboard,
            'automatic': lambda: self._set_usage_mode('automatic'),
            'manual': lambda: self._open_expert_section('expert-source'),
            'test-center': lambda: self._navigation_activate_route('tests-home'),
            'release-center': self._open_release_center,
            'history': self._open_history_page,
            'settings': self._open_settings,
        }
        self._primary_handlers = primary_handlers
        self._navigation_history = []
        self._navigation_current = None
        self._navigation_restoring = False
        self._navigation_requested_route = None
        self._section_last_route = {}
        for key, label, _children in NAVIGATION_GROUPS:
            nav_button = QPushButton(label)
            nav_button.setObjectName('primaryNavigationButton')
            nav_button.setCheckable(True)
            nav_button.setMinimumHeight(35)
            nav_button.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
            nav_button.clicked.connect(lambda checked=False, k=key: self._navigation_activate_primary(k))
            primary_nav_layout.addWidget(nav_button)
            self.primary_nav_buttons[key] = nav_button
            action = self.compact_navigation_menu.addAction(label)
            action.setCheckable(True)
            action.triggered.connect(lambda checked=False, k=key: self._navigation_activate_primary(k))
            self.compact_nav_actions[key] = action
        primary_nav_layout.addStretch(1)
        # Persistent update entry belongs to the bottom of the main navigation,
        # not a duplicate settings page. Reuse the signed-update panel.
        self.sidebar_update_frame = QFrame(self.primary_navigation)
        self.sidebar_update_frame.setObjectName('sidebarUpdateFrame')
        update_layout = QVBoxLayout(self.sidebar_update_frame)
        update_layout.setContentsMargins(10, 10, 10, 10)
        update_layout.setSpacing(7)
        self.sidebar_update_frame.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Maximum)
        update_header = QHBoxLayout()
        update_header.setContentsMargins(0, 0, 0, 0)
        update_header.setSpacing(5)
        # Brand mark is deliberately small: the footer stays compact at 800x600.
        self.sidebar_brand_icon = QLabel(self.sidebar_update_frame)
        self.sidebar_brand_icon.setObjectName('sidebarBrandIcon')
        self.sidebar_brand_icon.setFixedSize(26, 26)
        self.sidebar_brand_icon.setAlignment(Qt.AlignCenter)
        brand_image = ROOT / 'assets' / 'packpilot-logo.png'
        if brand_image.is_file():
            self.sidebar_brand_icon.setPixmap(QPixmap(str(brand_image)).scaled(
                23, 23, Qt.KeepAspectRatio, Qt.SmoothTransformation))
        update_header.addWidget(self.sidebar_brand_icon)
        brand_text = QVBoxLayout()
        brand_text.setContentsMargins(0, 0, 0, 0)
        brand_text.setSpacing(0)
        self.sidebar_brand_name = QLabel('PackPilot')
        self.sidebar_brand_name.setObjectName('sidebarBrandName')
        self.sidebar_brand_name.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Preferred)
        brand_text.addWidget(self.sidebar_brand_name)
        self.sidebar_version_label = QLabel('Sürüm ' + self._installed_version())
        self.sidebar_version_label.setObjectName('sidebarVersionLabel')
        self.sidebar_version_label.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        brand_text.addWidget(self.sidebar_version_label)
        update_header.addLayout(brand_text, 1)
        # A compact, accessible icon button replaces the full-width control.
        self.sidebar_update_button = QPushButton('')
        self.sidebar_update_button.setObjectName('sidebarUpdateButton')
        self.sidebar_update_button.setFixedSize(30, 30)
        self.sidebar_update_button.setIconSize(QSize(18, 18))
        self.sidebar_update_button.setCursor(Qt.PointingHandCursor)
        self.sidebar_update_button.setToolTip('Güncellemeleri güvenli biçimde denetle')
        self.sidebar_update_button.setAccessibleName('Güncellemeleri denetle')
        self.sidebar_update_button.clicked.connect(self._check_updates_from_sidebar)
        update_header.addWidget(self.sidebar_update_button)
        update_layout.addLayout(update_header)
        # Keep a concise result visible in the footer, not hidden in Settings.
        self.sidebar_update_status = QLabel('Güncelleme durumu kontrol ediliyor…')
        self.sidebar_update_status.setObjectName('sidebarUpdateStatus')
        self.sidebar_update_status.setWordWrap(True)
        self.sidebar_update_status.setMinimumHeight(18)
        self.sidebar_update_status.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        self.sidebar_update_status.setToolTip('Güncelleme durumunu kontrol etmek için yenileye tıklayın')
        update_layout.addWidget(self.sidebar_update_status)
        self.sidebar_update_action = QPushButton('Güncellemeyi indir')
        self.sidebar_update_action.setObjectName('sidebarUpdateAction')
        self.sidebar_update_action.setAccessibleName('Doğrulanmış güncellemeyi indir veya kur')
        self.sidebar_update_action.setMinimumHeight(36)
        self.sidebar_update_action.setMaximumHeight(36)
        self.sidebar_update_action.setMinimumWidth(0)
        self.sidebar_update_action.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Fixed)
        self.sidebar_update_action.clicked.connect(self._sidebar_update_next_step)
        self.sidebar_update_action.hide()
        update_layout.addWidget(self.sidebar_update_action)
        self.sidebar_update_indicator = self.sidebar_update_button
        primary_nav_layout.addWidget(self.sidebar_update_frame)
        workspace.addWidget(self.primary_navigation, 0)
        sidebar = QFrame()
        self.sidebar = sidebar
        sidebar.setObjectName('sidebar')
        sidebar.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        sidebar_outer = QVBoxLayout(sidebar)
        sidebar_outer.setContentsMargins(10, 6, 10, 6)
        sidebar_outer.setSpacing(8)
        sidebar_header = QWidget()
        self.workflow_header = sidebar_header
        sidebar_header_layout = QHBoxLayout(sidebar_header)
        sidebar_header_layout.setContentsMargins(2, 0, 2, 0)
        sidebar_header_layout.setSpacing(6)
        # Keep workflow mode visible while navigation steps scroll independently.
        nav_widget = QWidget()
        nav_widget.setObjectName('sidebarNavigation')
        self.sidebar_layout = QVBoxLayout(nav_widget)
        self.sidebar_layout.setContentsMargins(2, 2, 2, 2)
        self.sidebar_layout.setSpacing(6)
        self.nav_scroll = QScrollArea()
        self.nav_scroll.setObjectName('sidebarScroll')
        self.nav_scroll.setFrameShape(QFrame.NoFrame)
        self.nav_scroll.setWidgetResizable(True)
        self.nav_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.nav_scroll.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.nav_scroll.setFixedHeight(62)
        self.nav_scroll.setWidget(nav_widget)
        sidebar_outer.addWidget(sidebar_header)
        sidebar_outer.addWidget(self.nav_scroll, 1)
        # Management is a secondary destination, not a permanent toolbar row.
        sidebar_footer = QHBoxLayout()
        sidebar_footer.setContentsMargins(2, 4, 2, 0)
        sidebar_footer.addWidget(self.recovery_button, 1)
        sidebar_outer.addLayout(sidebar_footer)
        sidebar_title = QLabel('İŞ AKIŞI')
        sidebar_title.setObjectName('sectionEyebrow')
        sidebar_title.setSizePolicy(QSizePolicy.Fixed, QSizePolicy.Preferred)
        sidebar_header_layout.addWidget(sidebar_title)
        self.source_label = QLabel('PROJE KAYNAĞI')
        self.source_label.setObjectName('sectionEyebrow')
        sidebar_header_layout.addWidget(self.source_label)
        source_select = QHBoxLayout()
        self.workflow_source_layout = source_select
        source_select.setSpacing(7)
        self.github_source_button = QPushButton('GitHub')
        self.github_source_button.setIconSize(QSize(17, 17))
        self.local_source_button = QPushButton('Yerel kaynak')
        self.local_source_button.setIconSize(QSize(17, 17))
        self.local_source_button.setIcon(self.style().standardIcon(QStyle.SP_ComputerIcon))
        for choice in (self.github_source_button, self.local_source_button):
            choice.setObjectName('workflowModeButton')
            choice.setCheckable(True)
            choice.setMinimumWidth(0)
            source_select.addWidget(choice)
        self.github_source_button.clicked.connect(lambda: self._set_source_mode('github'))
        self.local_source_button.clicked.connect(lambda: self._set_source_mode('computer'))
        sidebar_header_layout.addLayout(source_select)
        self.local_source_row = QWidget()
        local_source_layout = QHBoxLayout(self.local_source_row)
        local_source_layout.setContentsMargins(0, 0, 0, 0)
        local_source_layout.setSpacing(5)
        self.local_source_path = QLineEdit()
        self.local_source_path.setPlaceholderText('Seçilen dosyadan belirlenen proje kökü')
        self.local_source_path.setReadOnly(True)
        self.local_source_path.setToolTip('Kaynak klasörü üzerinde işlem yapılmaz; yalıtılmış çalışma kopyası kullanılır.')
        self.local_source_browse = QPushButton('Proje dosyasını seç…')
        self.local_source_browse.setObjectName('secondaryButton')
        self.local_source_browse.clicked.connect(self._choose_local_source)
        local_source_layout.addWidget(self.local_source_path, 1)
        local_source_layout.addWidget(self.local_source_browse)
        sidebar_outer.insertWidget(1, self.local_source_row)
        self.execution_label = QLabel('İŞLEMLER NEREDE ÇALIŞSIN?')
        self.execution_label.setObjectName('sectionEyebrow')
        sidebar_header_layout.addWidget(self.execution_label)
        self.mode_summary = QLabel('Windows paketlemede önce çalışma yolunu seçin.')
        self.mode_summary.setObjectName('subtitle')
        self.mode_summary.setWordWrap(True)
        sidebar_header_layout.addWidget(self.mode_summary)
        self.mode_switch = QFrame()
        self.mode_switch.setObjectName('modeSwitch')
        mode_layout = QHBoxLayout(self.mode_switch)
        self.workflow_mode_layout = mode_layout
        mode_layout.setContentsMargins(0, 0, 0, 0)
        mode_layout.setSpacing(8)
        self.local_mode_button = QPushButton('Yerel derleme')
        self.local_mode_button.setObjectName('workflowModeButton')
        self.local_mode_button.setCheckable(True)
        self.local_mode_button.clicked.connect(lambda: self._set_execution_mode('local'))
        self.actions_mode_button = QPushButton('GitHub Actions')
        self.actions_mode_button.setObjectName('workflowModeButton')
        self.actions_mode_button.setCheckable(True)
        self.actions_mode_button.clicked.connect(lambda: self._set_execution_mode('actions'))
        mode_layout.addWidget(self.local_mode_button)
        mode_layout.addWidget(self.actions_mode_button)
        self.local_mode_button.setMinimumWidth(0)
        self.actions_mode_button.setMinimumWidth(0)
        self.local_mode_button.setToolTip('Derleme ve test bu bilgisayarda çalışır.')
        self.actions_mode_button.setToolTip('Derleme ve test GitHub Actions üzerinde çalışır.')
        sidebar_header_layout.addWidget(self.mode_switch)
        content_frame = QFrame()
        self.work_surface = content_frame
        content_frame.setObjectName('workSurface')
        content_layout = QVBoxLayout(content_frame)
        content_layout.setContentsMargins(14, 12, 14, 12)
        content_layout.setSpacing(12)
        # Shared page navigation: identical header, back/home controls and
        # horizontal secondary tabs in EVERY primary section.
        self.section_navigation = QFrame()
        self.section_navigation.setObjectName('sectionNavigation')
        section_layout = QVBoxLayout(self.section_navigation)
        section_layout.setContentsMargins(0, 0, 0, 2)
        section_layout.setSpacing(7)
        header_row = QHBoxLayout()
        header_row.setSpacing(8)
        # Match the icon used by the selected primary navigation item.
        # Reusing a separate label avoids prefixing titles with emoji/text.
        self.section_heading_icon = QLabel()
        self.section_heading_icon.setObjectName('sectionHeadingIcon')
        self.section_heading_icon.setFixedSize(26, 26)
        self.section_heading_icon.setAlignment(Qt.AlignCenter)
        header_row.addWidget(self.section_heading_icon, 0, Qt.AlignVCenter)
        self.section_heading = QLabel('Ana Sayfa')
        self.section_heading.setObjectName('pageTitle')
        header_row.addWidget(self.section_heading, 1)
        self.section_back_button = QPushButton('Geri')
        self.section_back_button.setIcon(self.style().standardIcon(QStyle.SP_ArrowBack))
        self.section_back_button.setObjectName('secondaryButton')
        self.section_back_button.setToolTip('Önce ziyaret edilen sayfaya dön')
        self.section_back_button.clicked.connect(self._navigation_go_back)
        header_row.addWidget(self.section_back_button)
        self.section_home_button = QPushButton('Ana Sayfa')
        self.section_home_button.setIcon(self.style().standardIcon(QStyle.SP_DirHomeIcon))
        self.section_home_button.setObjectName('secondaryButton')
        self.section_home_button.clicked.connect(self._navigation_go_home)
        header_row.addWidget(self.section_home_button)
        # The dashboard is already home: show useful compact tools instead of
        # circular Back/Home navigation. Other pages keep the original buttons.
        self.section_refresh_button = QPushButton('')
        self.section_refresh_button.setObjectName('dashboardHeaderRefresh')
        self.section_refresh_button.setAccessibleName('Ana Sayfa verilerini yenile')
        self.section_refresh_button.setToolTip('Ana Sayfa verilerini yenile')
        self.section_refresh_button.setFixedSize(44, 44)
        self.section_refresh_button.setSizePolicy(QSizePolicy.Fixed, QSizePolicy.Fixed)
        self.section_refresh_button.clicked.connect(lambda checked=False: self.dashboard_page.refresh())
        header_row.addWidget(self.section_refresh_button, 0, Qt.AlignRight | Qt.AlignVCenter)
        self.section_settings_button = QPushButton('')
        self.section_settings_button.setObjectName('dashboardHeaderSettings')
        self.section_settings_button.setAccessibleName('Ayarlar ekranını aç')
        self.section_settings_button.setToolTip('Ayarlar')
        self.section_settings_button.setFixedSize(44, 44)
        self.section_settings_button.setSizePolicy(QSizePolicy.Fixed, QSizePolicy.Fixed)
        self.section_settings_button.clicked.connect(self._open_settings)
        # The permanent top toolbar already exposes Settings; do not duplicate it.
        self.section_settings_button.hide()
        section_layout.addLayout(header_row)
        self.section_tabs_scroll = QScrollArea()
        self.section_tabs_scroll.setObjectName('sectionTabsScroll')
        self.section_tabs_scroll.setWidgetResizable(True)
        self.section_tabs_scroll.setFrameShape(QFrame.NoFrame)
        self.section_tabs_scroll.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.section_tabs_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAsNeeded)
        self.section_tabs_scroll.setFixedHeight(49)
        self.section_tabs_body = QWidget()
        self.section_tabs_row = QHBoxLayout(self.section_tabs_body)
        self.section_tabs_row.setContentsMargins(0, 1, 0, 1)
        self.section_tabs_row.setSpacing(6)
        self.section_tabs_scroll.setWidget(self.section_tabs_body)
        section_layout.addWidget(self.section_tabs_scroll)
        content_layout.addWidget(self.section_navigation)
        content_layout.addWidget(sidebar)
        self.current_stage_title = QLabel('Hazırlık ve gerekli araçlar')
        self.current_stage_title.setObjectName('pageTitle')
        content_layout.addWidget(self.current_stage_title)
        self.current_stage_hint = QLabel('Bu aşamayla ilgili işlemler aşağıda listelenir.')
        self.current_stage_hint.setObjectName('subtitle')
        content_layout.addWidget(self.current_stage_hint)
        # Each stage owns its scroll area. A stacked widget INSIDE a scroll area
        # can collapse its pages' geometry and hide all action buttons on Windows.
        self.expert_actions_panel = QFrame()
        self.expert_actions_panel.setObjectName('expertActionsPanel')
        self.expert_actions_layout = QVBoxLayout(self.expert_actions_panel)
        self.expert_actions_layout.setContentsMargins(4, 5, 4, 7)
        self.expert_actions_layout.setSpacing(7)
        content_layout.addWidget(self.expert_actions_panel)
        self.expert_actions_panel.hide()
        self.stage_stack = QStackedWidget()
        self.stage_stack.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Ignored)
        content_layout.addWidget(self.stage_stack, 1)
        workspace.addWidget(content_frame, 7)
        layout.addLayout(workspace, 1)
