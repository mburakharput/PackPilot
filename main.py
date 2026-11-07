"""Paketleme Merkezi — non-publishing PySide6 desktop launcher."""
import json
import os
import subprocess
import sys
import time
from zipfile import BadZipFile
from pathlib import Path
from visual_identity import APP_NAME, TAGLINE, LOGO

from PySide6.QtCore import QObject, QThread, Signal, Slot, Qt, QSize, QTimer
from PySide6.QtGui import QPalette, QIcon, QKeySequence, QShortcut, QTextCursor, QTextCharFormat, QColor, QPixmap
from PySide6.QtWidgets import (QApplication, QMainWindow, QWidget, QVBoxLayout,
    QHBoxLayout, QLabel, QComboBox, QLineEdit, QPushButton, QFileDialog,
    QPlainTextEdit, QCheckBox, QMessageBox, QFrame, QGridLayout, QScrollArea, QSizePolicy, QStackedWidget, QListView, QInputDialog, QToolButton, QProgressBar, QDialog, QFormLayout, QDialogButtonBox, QTabWidget, QStyle, QMenu)

ROOT = Path(__file__).resolve().parent
OPERATION_STATE = (Path.home() / '.package-pilotage' / 'local-state'
                   if getattr(sys, 'frozen', False) else ROOT / 'local-state')
CONFIG_PATH = Path.home() / '.paketleme-merkezi.json'
from catalog import CATEGORIES, APPLICATIONS, SELF_APP, VERIFIED_BUILD
from operation_queue_dialog import OperationQueueDialog
from windows_test_center_dialog import WindowsTestCenterDialog
from output_paths import default_output, output_location
from github_sync import REPOSITORIES
from pr_tracking import recent_pr
from github_account import connection_status
from publisher_profiles import approved as approved_publisher, suggest as suggest_publisher, save as save_publisher, save_owner as save_owner_publisher, PublisherError
from github_device_login import begin_device_login, await_device_login, register_with_cli, DeviceLoginError
from app_badges import make_app_icon
import threading
import webbrowser
from build_recipes import KINDS
from tool_check import check_tools
from tool_install import PACKAGES, install_command
from signing_manager import inspect_key, enroll_key, key_status, generate_unique_key, SigningError
from signing_onboarding import provision_missing_key
from local_source_prepare import project_root_for_entry
SIGNING_SETTINGS = Path.home() / ".paketleme-merkezi-signing.json"


class PackageWorker(QObject):
    line = Signal(str)
    completed = Signal(int)

    def __init__(self, command):
        super().__init__()
        self.command = command
        self.cancel_requested = threading.Event()
        self.force_requested = threading.Event()
        self._process = None
        self.cancel_file = None
        self.extra_env = {}

    def request_cancel(self):
        """Cooperative request; never kill a running build automatically."""
        self.cancel_requested.set()
        if self.cancel_file is not None:
            self.cancel_file.parent.mkdir(parents=True, exist_ok=True)
            self.cancel_file.touch(exist_ok=True)
        # Read-only tools do not have a cooperative cancel-file protocol.
        if self.cancel_file is None:
            # Never block Qt's event loop while taskkill waits for descendants.
            threading.Thread(target=self.force_stop, daemon=True).start()

    def force_stop(self):
        """Explicitly approved termination of OUR child process tree only."""
        self.force_requested.set()
        self.cancel_requested.set()
        process = self._process
        if process is None or process.poll() is not None:
            return
        from process_tree import force_stop_owned_tree
        force_stop_owned_tree(process)

    @Slot()
    def run(self):
        try:
            if self.cancel_requested.is_set():
                self.completed.emit(130)
                return
            child_env = {**os.environ, **self.extra_env}
            # Child Python processes must emit UTF-8 even on Turkish Windows consoles.
            child_env['PYTHONIOENCODING'] = 'utf-8'
            child_env['PYTHONUTF8'] = '1'
            child_env['PYTHONUNBUFFERED'] = '1'
            from process_tree import popen_group_options
            options = popen_group_options()
            from frozen_cli import adapt_child_command
            child_command = adapt_child_command(self.command, frozen=getattr(sys, 'frozen', False),
                                                 executable=sys.executable, root=ROOT)
            process = subprocess.Popen(child_command, cwd=str(ROOT), env=child_env,
                stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                text=True, encoding='utf-8', errors='replace', bufsize=1, **options)
            self._process = process
            # A force request may have happened before Popen returned.
            if self.force_requested.is_set():
                self.force_stop()
            for message in process.stdout:
                self.line.emit(message.rstrip('\n'))
            result = process.wait()
            self.completed.emit(130 if self.cancel_requested.is_set() else result)
        except Exception as exc:
            self.line.emit(f'HATA: {exc}')
            self.completed.emit(1)


class GitHubLoginWorker(QObject):
    code_ready = Signal(str, str)
    finished = Signal(bool, str)

    def __init__(self, client_id):
        super().__init__()
        self.client_id = client_id
        self.cancel_event = threading.Event()

    @Slot()
    def run(self):
        try:
            session = begin_device_login(self.client_id)
            self.code_ready.emit(session['code'], session['uri'])
            token = await_device_login(session, cancelled=self.cancel_event.is_set)
            register_with_cli(token)
            self.finished.emit(True, 'GitHub bağlantısı tamamlandı.')
        except DeviceLoginError as exc:
            self.finished.emit(False, str(exc))
        except Exception:
            self.finished.emit(False, 'GitHub giriş işlemi tamamlanamadı.')


class ProjectSourceField(QLineEdit):
    @staticmethod
    def dropped_path(mime):
        urls = mime.urls()
        if len(urls) == 1 and urls[0].isLocalFile():
            path = Path(urls[0].toLocalFile())
            if path.is_dir() or path.is_file():
                return str(path)
        return None

    def dragEnterEvent(self, event):
        if self.dropped_path(event.mimeData()):
            event.acceptProposedAction()
        else:
            event.ignore()

    def dragMoveEvent(self, event):
        self.dragEnterEvent(event)

    def dropEvent(self, event):
        path = self.dropped_path(event.mimeData())
        if path:
            self.setText(path)
            event.acceptProposedAction()
        else:
            event.ignore()


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle(APP_NAME + ' — Çalışma Alanı')
        self.resize(1180, 790)
        self.setMinimumSize(680, 480)
        self._responsive_grids = []
        self._stage_tool_groups = {}
        self.thread = None
        self.worker = None
        self._release_session = {"app": None, "job": None, "trusted_key": None}
        self.config = self._load_config()
        self.resize(*( (1280, 850) if self.config.get('window_layout', 'wide') == 'wide' else (900, 640) ))
        self.usage_mode = self.config.get('usage_mode', 'automatic')
        if self.usage_mode not in ('automatic', 'manual'):
            self.usage_mode = 'automatic'
        self.execution_mode = self.config.get('default_execution_mode', 'local')
        if self.execution_mode not in ('local', 'actions'):
            self.execution_mode = 'local'
        self.source_mode = 'github'
        self._local_source_folders = {}
        self._local_source_entries = {}
        self._local_source_receipt = None
        self._load_project_choices()
        panel = QWidget()
        self.setCentralWidget(panel)
        layout = QVBoxLayout(panel)
        layout.setContentsMargins(14, 12, 14, 10)
        layout.setSpacing(9)
        heading_row = QHBoxLayout()
        brand_logo = QLabel()
        brand_logo.setFixedSize(54, 54)
        brand_logo.setPixmap(QPixmap(str(LOGO)).scaled(54, 54, Qt.KeepAspectRatio, Qt.SmoothTransformation))
        brand_logo.setAccessibleName(APP_NAME + ' logosu')
        heading_row.addWidget(brand_logo)
        heading_copy = QVBoxLayout()
        heading_copy.setSpacing(3)
        title = QLabel(APP_NAME)
        title.setObjectName('heading')
        heading_copy.addWidget(title)
        subtitle = QLabel(TAGLINE)
        subtitle.setObjectName('subtitle')
        heading_subrow = QHBoxLayout()
        heading_subrow.setSpacing(12)
        heading_subrow.addWidget(subtitle)
        heading_copy.addLayout(heading_subrow)
        heading_row.addLayout(heading_copy, 1)
        usage_mode_frame = QFrame()
        usage_mode_frame.setObjectName('usageModeSwitch')
        usage_mode_layout = QHBoxLayout(usage_mode_frame)
        usage_mode_layout.setContentsMargins(0, 0, 0, 0)
        usage_mode_layout.setSpacing(4)
        self.automatic_mode_button = QPushButton('Otomatik')
        self.manual_mode_button = QPushButton('Manuel')
        for button in (self.automatic_mode_button, self.manual_mode_button):
            button.setObjectName('workflowModeButton')
            button.setCheckable(True)
            button.setMinimumHeight(34)
            usage_mode_layout.addWidget(button)
        self.automatic_mode_button.clicked.connect(lambda: self._set_usage_mode('automatic'))
        self.manual_mode_button.clicked.connect(lambda: self._set_usage_mode('manual'))
        heading_row.addWidget(usage_mode_frame)
        self.github_logo = QLabel()
        self.github_logo.setFixedSize(21, 21)
        heading_row.addWidget(self.github_logo)
        self.github_status = QLabel('Kontrol edilmedi')
        self.github_status.setObjectName('subtitle')
        self.github_status.setToolTip('GitHub hesap bağlantısının son kontrol durumu.')
        heading_row.addWidget(self.github_status)
        self.github_status_button = QPushButton('Kontrol et')
        self.github_status_button.setObjectName('secondaryButton')
        self.github_status_button.setToolTip('GitHub bağlantı durumunu kontrol et')
        self.github_status_button.clicked.connect(self._github_check)
        heading_row.addWidget(self.github_status_button)
        self.settings_button = QPushButton('⚙ Ayarlar')
        self.settings_button.setObjectName('secondaryButton')
        self.settings_button.clicked.connect(self._open_settings)
        self.operation_queue_button = QPushButton('☷ İşlem Kuyruğu')
        self.operation_queue_button.setObjectName('secondaryButton')
        self.operation_queue_button.clicked.connect(self._open_operation_queue)
        heading_row.addWidget(self.operation_queue_button)
        self.windows_test_button = QPushButton('Windows Test Merkezi')
        self.windows_test_button.setObjectName('secondaryButton')
        self.windows_test_button.clicked.connect(self._open_windows_test_center)
        heading_row.addWidget(self.windows_test_button)
        heading_row.addWidget(self.settings_button)
        self.theme_toggle = QPushButton()
        self.theme_toggle.setObjectName('themeToggleButton')
        self.theme_toggle.setFixedSize(40, 36)
        self.theme_toggle.setToolTip('Görünümü değiştir: Koyu / Açık')
        self.theme_toggle.setAccessibleName('Açık veya koyu görünümü değiştir')
        self.theme_toggle.clicked.connect(self._toggle_theme)
        heading_row.addWidget(self.theme_toggle)
        # These controls remain as functional compatibility hooks, but the
        # permanent left menu is the single visible navigation surface.
        usage_mode_frame.hide()
        self.settings_button.hide()
        self.operation_queue_button.hide()
        self.windows_test_button.hide()
        layout.addLayout(heading_row)
        # Category and application stay side by side. Theme is a compact
        # icon beside Settings, not a third selector taking vertical space.
        top = QHBoxLayout()
        top.setSpacing(8)
        self.category_choice = QComboBox()
        self.category_choice.addItems(CATEGORIES)
        startup_category = ('Chrome / Edge Eklentileri' if self.config.get('default_start_category') == 'extensions' else 'Windows Uygulamaları')
        startup_index = self.category_choice.findText(startup_category)
        if startup_index >= 0:
            self.category_choice.setCurrentIndex(startup_index)
        self.category_choice.currentTextChanged.connect(self._changed_category)
        top.addWidget(QLabel('Kategori'))
        top.addWidget(self.category_choice, 1)
        self.app_choice = QComboBox()
        self.app_choice.currentTextChanged.connect(self._changed_app)
        self.app_choice_label = QLabel('Uygulama')
        top.addWidget(self.app_choice_label)
        top.addWidget(self.app_choice, 2)
        self.tools_check_button = QPushButton('Gerekli araçları kontrol et')
        self.tools_check_button.setToolTip('Python, Inno Setup ve diğer derleme araçlarını kontrol et.')
        self.tools_check_button.clicked.connect(self._check_tools)
        top.addWidget(self.tools_check_button)
        self.theme = QComboBox()
        self.theme.addItems(['Koyu tema', 'Açık tema'])
        self.theme.setCurrentIndex(1 if self.config.get('theme') == 'light' else 0)
        for combo in (self.category_choice, self.app_choice, self.theme):
            combo.setView(QListView(combo))
            combo.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
            combo.setMinimumContentsLength(12)
            combo.setMinimumWidth(0)
            combo.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self.app_choice.setToolTip('Seçili uygulamanın tam adını görmek için listeyi açın.')
        self.theme.currentIndexChanged.connect(self._apply_theme)
        layout.addLayout(top)
        # Compact status shares one row; stage navigation lives only in the sidebar.
        self.quick_status = QLabel('● Hazır')
        self.quick_status.setObjectName('quickOperationStatus')
        self.quick_status.setToolTip('Son yerel işlemin durumu')
        self.operation_phase = QLabel('Aşama: Henüz işlem başlatılmadı')
        self.operation_phase.setObjectName('operationPhase')
        self.operation_phase.setWordWrap(True)
        self.operation_phase.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Preferred)
        # Keep status beside the top subtitle, not on a separate full-width row.
        # Operation details live in the journal heading; no duplicate top labels.
        heading_subrow.addStretch(1)
        self.operation_progress = QProgressBar()
        self.operation_progress.setObjectName('operationProgress')
        self.operation_progress.setTextVisible(False)
        self.operation_progress.setRange(0, 1)
        self.operation_progress.setValue(0)
        self.operation_progress.setMaximumHeight(7)
        self.operation_progress.setVisible(False)
        # Progress is displayed next to the journal title.
        self.cancel_button = QPushButton('İşlemi durdur')
        self.cancel_button.setToolTip('Önce güvenli durdurmayı iste; takılırsa onaylı zorla sonlandır.')
        self.cancel_button.setVisible(False)
        self.cancel_button.setEnabled(False)
        self.cancel_button.clicked.connect(self._cancel_safe_operation)
        # Durdur düğmesi aşağıda, işlem günlüğü araçlarının yanına eklenir.
        # Summary stays visible without forcing the user to expand the log.
        self.result_panel = QFrame()
        self.result_panel.setObjectName('operationResultPanel')
        self.result_panel.setVisible(False)
        result_layout = QVBoxLayout(self.result_panel)
        result_layout.setContentsMargins(10, 8, 10, 8)
        result_layout.setSpacing(4)
        self.result_heading = QLabel('İşlem sonucu')
        self.result_heading.setObjectName('operationResultHeading')
        result_layout.addWidget(self.result_heading)
        self.result_description = QPlainTextEdit()
        self.result_description.setReadOnly(True)
        self.result_description.setMinimumHeight(150)
        self.result_description.setObjectName('operationResultDescription')
        result_layout.addWidget(self.result_description)
        self.result_folder_button = QPushButton('Paket klasörünü aç')
        self.result_folder_button.clicked.connect(lambda: self._open_output(self.operation_output_dir))
        result_layout.addWidget(self.result_folder_button)
        self.result_input_button = QPushButton('Yapılandırma dosyasını seç ve tekrar dene')
        self.result_input_button.clicked.connect(self._retry_with_project_input)
        self.result_input_button.hide()
        result_layout.addWidget(self.result_input_button)
        self.result_home_button = QPushButton('İşleme dön')
        self.result_home_button.setObjectName('secondaryButton')
        self.result_home_button.clicked.connect(self._return_from_result)
        self.result_home_button.setVisible(False)
        result_layout.addWidget(self.result_home_button)
        self.recovery_button = QPushButton('Projeler ve yerel işler')
        self.recovery_button.setObjectName('secondaryButton')
        self.recovery_button.clicked.connect(self._open_recovery)
        source_form = QVBoxLayout()
        github_account_row = QHBoxLayout()
        self.github_login_button = QPushButton('GitHub’a bağlan')
        self.github_login_button.setIconSize(QSize(20, 20))
        self.github_login_button.setToolTip('GitHub bağlantısı doğrulanmadı')
        self.github_login_button.clicked.connect(self._github_login)
        self.github_check_button = QPushButton('Bağlantıyı kontrol et')
        self.github_check_button.clicked.connect(self._github_check)
        github_account_row.addWidget(self.github_login_button)
        github_account_row.addWidget(self.github_check_button)
        github_account_row.addStretch(1)
        for button in (self.github_login_button, self.github_check_button):
            button.setMinimumWidth(0)
            button.setMaximumWidth(230)
        source_form.addWidget(QLabel('GitHub hesabı'))
        source_form.addLayout(github_account_row)
        source_form.setSpacing(8)
        source_form.addWidget(QLabel('GitHub kaynak deposu (otomatik)'))
        source_row = QHBoxLayout()
        self.source = QLineEdit()
        self.source.setPlaceholderText('Uygulama seçildiğinde GitHub deposu otomatik belirlenir')
        self.source.setReadOnly(True)
        source_row.addWidget(self.source)
        source_form.addLayout(source_row)
        # Keep repository identity visible; publisher overrides are infrequent.
        self.source_advanced_toggle = QPushButton('＋ Yayıncı profilini göster')
        self.source_advanced_toggle.setObjectName('sourceAdvancedToggle')
        self.source_advanced_toggle.setProperty('disclosureBase', 'Yayıncı profili')
        self.source_advanced_toggle.setProperty('disclosureShow', 'Yayıncı profilini göster')
        self.source_advanced_toggle.setProperty('disclosureHide', 'Yayıncı profilini gizle')
        self.source_advanced_toggle.setCheckable(True)
        self.source_advanced_panel = QWidget()
        self.source_advanced_panel.setObjectName('sourceAdvancedPanel')
        self.source_advanced_panel.setVisible(False)
        source_advanced_form = QVBoxLayout(self.source_advanced_panel)
        source_advanced_form.setContentsMargins(4, 8, 4, 8)
        source_advanced_form.setSpacing(8)
        self.source_advanced_toggle.toggled.connect(
            lambda checked: self._toggle_secondary_actions(
                checked, self.source_advanced_panel, self.source_advanced_toggle))
        source_advanced_form.addWidget(QLabel('Windows yayıncı profili (depo bazında, onaylı)'))
        publisher_row = QHBoxLayout()
        self.publisher_name = QLineEdit()
        self.publisher_name.setPlaceholderText('GitHub hesap sahibi önerilir; onaylamak için Kaydet')
        self.publisher_name.setMaxLength(80)
        publisher_row.addWidget(self.publisher_name, 1)
        self.publisher_save_button = QPushButton('Yayıncıyı Kaydet')
        self.publisher_save_button.clicked.connect(self._save_publisher_profile)
        publisher_row.addWidget(self.publisher_save_button)
        source_advanced_form.addLayout(publisher_row)
        self.publisher_owner_button = QPushButton('Geliştirici Profili: Tüm Depolarımda Kullan')
        self.publisher_owner_button.setToolTip('Bağlı GitHub hesabına ait depolar için varsayılan yayıncıyı bir kez onaylayıp kaydeder. Depo istisnaları korunur.')
        self.publisher_owner_button.clicked.connect(self._save_owner_publisher_profile)
        source_advanced_form.addWidget(self.publisher_owner_button)
        source_form.addWidget(QLabel('Beklenen sürüm (isteğe bağlı)'))
        self.version = QLineEdit()
        self.version.setPlaceholderText('Örn. 2.3.6')
        source_form.addWidget(self.version)
        self.suggest_version_button = QPushButton('Sürüm öner')
        self.suggest_version_button.clicked.connect(self._suggest_version)
        version_actions = QHBoxLayout()
        version_actions.addWidget(self.suggest_version_button)
        version_actions.addStretch(1)
        self.suggest_version_button.setMaximumWidth(275)
        source_form.addLayout(version_actions)
        self.package = QCheckBox('TEST paketini oluştur (yalnızca yerel dosya)')
        build_form = QVBoxLayout()
        self.package.setObjectName('packageOption')
        self.package.setMinimumHeight(34)
        self.package.setVisible(False)  # İşlem türü artık iki açık butonla seçilir.
        # Keep the daily build controls visible, while rarely changed paths and
        # signing options live in a collapsible settings section.
        self.build_advanced_toggle = QPushButton('＋ Gelişmiş ayarları göster')
        self.build_advanced_toggle.setObjectName('buildAdvancedToggle')
        self.build_advanced_toggle.setProperty('disclosureBase', 'Gelişmiş ayarlar')
        self.build_advanced_toggle.setProperty('disclosureShow', 'Gelişmiş ayarları göster')
        self.build_advanced_toggle.setProperty('disclosureHide', 'Gelişmiş ayarları gizle')
        self.build_advanced_toggle.setCheckable(True)
        self.build_advanced_toggle.setChecked(False)
        self.build_advanced_panel = QWidget()
        self.build_advanced_panel.setObjectName('buildAdvancedPanel')
        self.build_advanced_panel.setVisible(False)
        advanced_form = QVBoxLayout(self.build_advanced_panel)
        advanced_form.setContentsMargins(4, 8, 4, 8)
        advanced_form.setSpacing(10)
        self.build_advanced_toggle.toggled.connect(
            lambda checked: self._toggle_secondary_actions(
                checked, self.build_advanced_panel, self.build_advanced_toggle))
        build_form.addWidget(self.build_advanced_toggle)
        build_form.addWidget(self.build_advanced_panel)
        self.install_path_hint = QLabel('Windows Setup varsayılanı: C:\\Program Files\\<Uygulama Adı>  ·  Kullanıcı değiştirebilir.\nInno Setup konumu derlemeden önce doğrulanır (RunDows / ParaNoya).')
        self.install_path_hint.setWordWrap(True)
        self.install_path_hint.setObjectName('installPathHint')
        advanced_form.addWidget(self.install_path_hint)
        self.capability = QLabel()
        self.capability.setWordWrap(True)
        self.capability.setObjectName('buildCapabilityHint')
        advanced_form.addWidget(self.capability)
        advanced_form.addWidget(QLabel('Paket çıktı konumu'))
        output_row = QHBoxLayout()
        self.output_path = QLineEdit()
        self.output_path.setReadOnly(True)
        self.output_path.setToolTip('Test paketleri geçici GitHub çalışma alanından ayrı saklanır.')
        output_row.addWidget(self.output_path, 1)
        self.output_choose_button = QPushButton('Konumu Değiştir')
        self.output_choose_button.clicked.connect(self._choose_output)
        output_row.addWidget(self.output_choose_button)
        advanced_form.addLayout(output_row)
        self.output_open_button = QPushButton('Çıktı Klasörünü Aç')
        self.output_open_button.clicked.connect(self._open_output)
        advanced_form.addWidget(self.output_open_button)
        # Her paketleme aşaması başlık düğmesiyle açılır; alt işlemler altında görünür.
        self.stage_panels = []
        self.stage_titles = []
        self.stage_hints = []
        primary_buttons = []
        runner_buttons = []
        github_buttons = []
        self.go = QPushButton('Dosyaları kontrol et')
        self.go.clicked.connect(self._start)
        primary_buttons.append(self.go)
        self.sync_button = QPushButton('Dosyaları GitHub’dan al')
        self.sync_button.clicked.connect(self._sync)
        primary_buttons.append(self.sync_button)
        self.auto_sign = QCheckBox('Test paketini otomatik Ed25519 imzala (yalnızca eklentiler)')
        self.auto_sign.setObjectName('autoSignOption')
        self.auto_sign.setMinimumHeight(34)
        advanced_form.addWidget(self.auto_sign)
        self.playlist_review = QCheckBox('Playlist Studio: inceleme dalıyla Windows Setup TESTİ (yayın yok)')
        self.playlist_review.setObjectName('playlistReviewMode')
        self.playlist_review.setChecked(False)
        build_form.addWidget(self.playlist_review)
        self.source_check_button = QPushButton('Dosyaları al ve kontrol et')
        self.source_check_button.clicked.connect(lambda: self._automate(check_only=True))
        primary_buttons.append(self.source_check_button)
        self.automate = QPushButton('Test paketi hazırla')
        self.automate.clicked.connect(self._automatic_build)
        primary_buttons.append(self.automate)
        self.tools_button = QPushButton('Gerekli araçları kontrol et')
        self.tools_button.clicked.connect(self._check_tools)
        primary_buttons.append(self.tools_button)
        self.runner_button = QPushButton('GitHub çalıştırıcısının durumu')
        self.runner_button.clicked.connect(self._runner_status)
        runner_buttons.append(self.runner_button)
        self.runner_ready_button = QPushButton('Çalıştırıcı kurulumunu kontrol et')
        self.runner_ready_button.clicked.connect(self._runner_preflight)
        runner_buttons.append(self.runner_ready_button)
        self.runner_plan_button = QPushButton('Çalıştırıcı kurulum rehberi')
        self.runner_plan_button.clicked.connect(self._runner_setup_plan)
        runner_buttons.append(self.runner_plan_button)
        self.runner_bundle_button = QPushButton('Çalıştırıcı ZIP’ini doğrula…')
        self.runner_bundle_button.clicked.connect(self._runner_bundle_verify)
        runner_buttons.append(self.runner_bundle_button)
        self.runner_stage_button = QPushButton('Geçici kurulumu kontrol et…')
        self.runner_stage_button.clicked.connect(self._runner_stage_check)
        runner_buttons.append(self.runner_stage_button)
        self.runner_install_button = QPushButton('Çalıştırıcıyı kur…')
        self.runner_install_button.clicked.connect(self._runner_install_files)
        runner_buttons.append(self.runner_install_button)
        self.runner_registration_button = QPushButton('Çalıştırıcı kaydına hazır mı?')
        self.runner_registration_button.clicked.connect(self._runner_registration_readiness)
        runner_buttons.append(self.runner_registration_button)
        self.workflow_ready_button = QPushButton("GitHub İş Akışı Güvenlik Kontrolü")
        self.workflow_ready_button.clicked.connect(self._workflow_preflight)
        runner_buttons.append(self.workflow_ready_button)
        self.workflow_policy_button = QPushButton('GitHub iş akışı dosyasını kontrol et…')
        self.workflow_policy_button.clicked.connect(self._workflow_policy_check)
        runner_buttons.append(self.workflow_policy_button)
        self.live_preflight_button = QPushButton('GitHub kaynak ve çalıştırıcı kontrolü…')
        self.live_preflight_button.clicked.connect(self._live_dispatch_preflight)
        github_buttons.append(self.live_preflight_button)
        self.job_plan_button = QPushButton('GitHub Derleme Planını Hazırla')
        self.job_plan_button.clicked.connect(self._prepare_live_job_plan)
        github_buttons.append(self.job_plan_button)
        self.monitor_button = QPushButton('GitHub Derleme Durumunu İzle')
        self.monitor_button.clicked.connect(self._monitor_runs)
        github_buttons.append(self.monitor_button)
        self.artifact_check_button = QPushButton('Paket ZIP’ini güvenlik için kontrol et…')
        self.artifact_check_button.clicked.connect(self._verify_artifact_zip)
        github_buttons.append(self.artifact_check_button)
        self.artifact_select_button = QPushButton('GitHub Son Başarılı Paketi Bul')
        self.artifact_select_button.clicked.connect(self._select_latest_artifact)
        github_buttons.append(self.artifact_select_button)
        self.artifact_auto_button = QPushButton('Son Paketi Bul ve Geçici Doğrula')
        self.artifact_auto_button.clicked.connect(self._inspect_latest_artifact)
        github_buttons.append(self.artifact_auto_button)
        self.artifact_import_button = QPushButton('GitHub paketini içe aktar…')
        self.artifact_import_button.clicked.connect(self._import_actions_candidate)
        github_buttons.append(self.artifact_import_button)
        self.artifact_local_zip_button = QPushButton('İndirilmiş ZIP Dosyasını İçe Aktar…')
        self.artifact_local_zip_button.clicked.connect(self._import_actions_local_zip)
        github_buttons.append(self.artifact_local_zip_button)
        self.actions_setup_review_button = QPushButton('Doğrulanmış Paketi İncele…')
        self.actions_setup_review_button.clicked.connect(self._review_imported_actions_setup)
        github_buttons.append(self.actions_setup_review_button)
        self.review_link_button = QPushButton('Kanıtları Yayın Adayına Bağla…')
        self.review_link_button.setToolTip('İnceleme kanıtını yönetilen işe yalnızca inceleme kaydı olarak bağlar; test, imza veya yayın onayı oluşturmaz')
        self.review_link_button.clicked.connect(self._link_review_evidence)
        github_buttons.append(self.review_link_button)
        self.evidence_status_button = QPushButton('Yayın Adayı Kanıt Durumunu Kontrol Et…')
        self.evidence_status_button.setToolTip('Bağlı inceleme kanıtlarının bütünlüğünü ve eksik aşamaları gösterir; yayın onayı vermez')
        self.evidence_status_button.clicked.connect(self._inspect_review_evidence_status)
        github_buttons.append(self.evidence_status_button)
        self.evidence_next_button = QPushButton('Eksik Kanıtlar ve Sonraki Adım…')
        self.evidence_next_button.setToolTip('Uygulama veya eklentinin eksik kanıtlarını ve sıradaki güvenli işi listeler; imza/yayın başlatmaz')
        self.evidence_next_button.clicked.connect(self._inspect_evidence_next)
        github_buttons.append(self.evidence_next_button)
        self.evidence_go_button = QPushButton('Önerilen Güvenli İşlemi Başlat…')
        self.evidence_go_button.setToolTip('Eksik ilk aşamayı bulur ve ilgili mevcut işlem ekranını açar; imza/yayın iznini atlamaz')
        self.evidence_go_button.clicked.connect(self._dispatch_evidence_next)
        github_buttons.append(self.evidence_go_button)
        self.artifact_download_button = QPushButton('GitHub paketini indir ve doğrula…')
        self.artifact_download_button.clicked.connect(self._download_artifact_candidate)
        github_buttons.append(self.artifact_download_button)
        self.evidence_review_button = QPushButton('GitHub Derleme Kanıtını İncele…')
        self.evidence_review_button.clicked.connect(self._review_build_evidence)
        github_buttons.append(self.evidence_review_button)
        self.candidate_review_button = QPushButton('GitHub Paketi ve İş Kanıtını Birlikte Doğrula')
        self.candidate_review_button.clicked.connect(self._review_candidate)
        github_buttons.append(self.candidate_review_button)
        self.candidate_bridge_button = QPushButton('GitHub Kanıtını Yerel Paketle Eşleştir…')
        self.candidate_bridge_button.clicked.connect(self._bridge_local_candidate)
        github_buttons.append(self.candidate_bridge_button)
        setup_row = QHBoxLayout()
        self.install_choice = QComboBox()
        self.install_choice.setView(QListView(self.install_choice))
        for tool, (label, package_id) in PACKAGES.items():
            self.install_choice.addItem(f'{label} — {package_id}', tool)
        setup_row.addWidget(QLabel('Eksik araç kurulumu (onaylı)'))
        setup_row.addWidget(self.install_choice, 1)
        self.install_button = QPushButton('Seçilen Aracı Kur')
        self.install_button.clicked.connect(self._install_tool)
        setup_row.addWidget(self.install_button)
        signing_row = QVBoxLayout()
        self.signing_status = QLabel('İmza anahtarı tanıtılmadı')
        signing_row.addWidget(self.signing_status)
        self.signing_fingerprint = QLineEdit()
        self.signing_fingerprint.setObjectName('signingFingerprint')
        self.signing_fingerprint.setReadOnly(True)
        self.signing_fingerprint.setPlaceholderText('Kayıtlı anahtar yok')
        signing_row.addWidget(self.signing_fingerprint)
        signing_tools = QHBoxLayout()
        self.sign_copy_button = QPushButton('Parmak izini kopyala')
        self.sign_copy_button.clicked.connect(self._copy_signing_fingerprint)
        self.sign_verify_button = QPushButton('Kayıtlı anahtarı doğrula')
        self.sign_verify_button.clicked.connect(self._verify_registered_key)
        self.sign_export_button = QPushButton('Açık anahtarı dışa aktar')
        self.sign_export_button.clicked.connect(self._export_public_key)
        signing_tools.addWidget(self.sign_copy_button)
        signing_tools.addWidget(self.sign_verify_button)
        signing_tools.addWidget(self.sign_export_button)
        signing_row.addLayout(signing_tools)
        register = QPushButton('Anahtarı tanıt / değiştir…')
        self.sign_register_button = register
        register.setToolTip('Her uygulamanın anahtarı ayrıdır. Mevcut anahtarı silmeyin veya üzerine yazmayın. Anahtar değişikliği ayrıca onay ister.')
        register.clicked.connect(self._register_key)
        generate = QPushButton('Yeni Benzersiz Anahtar Oluştur…')
        generate.clicked.connect(self._generate_key)
        self.sign_button = QPushButton('Seçilen Paketi İmzala…')
        self.sign_button.clicked.connect(self._sign_package)
        self.candidate_sign_button = QPushButton('Doğrulanmış Adayı İmzala…')
        self.candidate_sign_button.clicked.connect(self._sign_reviewed_candidate)
        # Kalıcı ana navigasyon. Manuel iş akışı ayrı bir paneldir; otomatik
        # işlem sırasında gizlense bile ana menü ve günlük görünür kalır.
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
        navigation_entries = (
            ('package', 'Projeden paket hazırla', self._open_generic_package),
            ('projects', 'Projelerim', self._open_recovery),
            ('automatic', 'Otomatik Mod', lambda: self._set_usage_mode('automatic')),
            ('manual', 'Manuel Mod', lambda: self._set_usage_mode('manual')),
            ('windows', 'Windows Test Merkezi', self._open_windows_test_center),
            ('queue', 'İşlem Kuyruğu', self._open_operation_queue),
            ('history', 'İşlem Geçmişi', self._open_history_page),
            ('settings', 'Ayarlar', self._open_settings),
        )
        for key, label, handler in navigation_entries:
            nav_button = QPushButton(label)
            nav_button.setObjectName('primaryNavigationButton')
            nav_button.setCheckable(True)
            nav_button.setMinimumHeight(35)
            nav_button.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
            nav_button.clicked.connect(handler)
            primary_nav_layout.addWidget(nav_button)
            self.primary_nav_buttons[key] = nav_button
            action = self.compact_navigation_menu.addAction(label)
            action.setCheckable(True)
            action.triggered.connect(lambda checked=False, callback=handler: callback())
            self.compact_nav_actions[key] = action
        primary_nav_layout.addStretch(1)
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
        content_layout.addWidget(sidebar)
        self.current_stage_title = QLabel('Hazırlık ve gerekli araçlar')
        self.current_stage_title.setObjectName('pageTitle')
        content_layout.addWidget(self.current_stage_title)
        self.current_stage_hint = QLabel('Bu aşamayla ilgili işlemler aşağıda listelenir.')
        self.current_stage_hint.setObjectName('subtitle')
        content_layout.addWidget(self.current_stage_hint)
        # Each stage owns its scroll area. A stacked widget INSIDE a scroll area
        # can collapse its pages' geometry and hide all action buttons on Windows.
        self.stage_stack = QStackedWidget()
        content_layout.addWidget(self.stage_stack, 1)
        workspace.addWidget(content_frame, 7)
        layout.addLayout(workspace, 1)
        # Eylemler işlem sırasına göre; her ana aşamanın altında ilişkili araçlar.
        self._add_stage(self.sidebar_layout, '1  ·  Hazırlık ve gerekli araçlar',
                        [], expanded=True)
        self._install_precheck_panel()
        source_form.addWidget(self._source_section_title('KAYNAK İŞLEMLERİ'))
        source_actions = QGridLayout()
        source_actions.setHorizontalSpacing(10)
        source_actions.setVerticalSpacing(8)
        for index, action in enumerate((self.sync_button, self.go)):
            action.setObjectName('actionButton' if index == 0 else 'secondaryButton')
            action.setMinimumHeight(40)
            action.setMinimumWidth(0)
            action.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
            source_actions.addWidget(action, 0, index)
        source_actions.setColumnStretch(0, 1)
        source_actions.setColumnStretch(1, 1)
        self._responsive_grids.append((source_actions, [self.sync_button, self.go]))
        source_form.addLayout(source_actions)
        source_form.addWidget(self._source_section_title('PULL REQUEST · İNCELEME VE BİRLEŞTİRME'))
        self.pr_review_button = QPushButton('GitHub değişikliklerini incele')
        self.pr_review_button.setObjectName('secondaryButton')
        self.pr_review_button.clicked.connect(self._review_github_pr)
        self.pr_merge_button = QPushButton('Değişiklikleri onayla ve birleştir')
        self.pr_merge_button.setObjectName('secondaryButton')
        self.pr_merge_button.setToolTip('Taslak, başarısız veya bekleyen CI durumunda birleştirme engellenir; yayın yapmaz.')
        self.pr_merge_button.clicked.connect(self._merge_github_pr)
        review_grid = QGridLayout()
        review_grid.setHorizontalSpacing(10)
        review_grid.setVerticalSpacing(8)
        review_grid.setColumnStretch(0, 1)
        review_grid.setColumnStretch(1, 1)
        for index, button in enumerate((self.pr_review_button, self.pr_merge_button)):
            button.setMinimumHeight(40)
            button.setMinimumWidth(0)
            button.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
            review_grid.addWidget(button, 0, index)
        self.pr_merge_candidate_button = QPushButton('Birleşen dosyalardan test paketi hazırla')
        self.pr_merge_candidate_button.setObjectName('secondaryButton')
        self.pr_merge_candidate_button.setToolTip('CI başarılı ve taslak olmayan PR; onaylı birleştirme sonrası güncel main kaynağından testli aday hazırlar. Yayın yapmaz.')
        self.pr_merge_candidate_button.clicked.connect(self._merge_pr_and_prepare_candidate)
        self.pr_merge_candidate_button.setMinimumHeight(40)
        self.pr_merge_candidate_button.setMinimumWidth(0)
        review_grid.addWidget(self.pr_merge_candidate_button, 1, 0, 1, 2)
        source_form.addLayout(review_grid)
        self.local_pr_review_button = QPushButton('Gönderilecek değişiklikleri incele')
        self.local_pr_review_button.setObjectName('secondaryButton')
        self.local_pr_review_button.clicked.connect(lambda: self._local_to_github_pr(False))
        self.local_pr_upload_button = QPushButton('GitHub’da değişiklik taslağı aç…')
        self.local_pr_upload_button.setObjectName('secondaryButton')
        self.local_pr_upload_button.clicked.connect(lambda: self._local_to_github_pr(True))
        local_pr_row = QHBoxLayout()
        local_pr_row.setSpacing(10)
        for button in (self.local_pr_review_button, self.local_pr_upload_button):
            button.setMinimumHeight(40)
            button.setMinimumWidth(0)
            button.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
            local_pr_row.addWidget(button, 1)
        source_form.addLayout(local_pr_row)
        self.local_delivery_button = QPushButton('Paketi hazırla ve GitHub taslağına yükle…')
        self.local_delivery_button.clicked.connect(self._prepare_local_draft)
        source_form.addWidget(self.local_delivery_button)
        self.local_delivery_retry = QPushButton('Yüklemeyi tekrar dene…')
        self.local_delivery_retry.clicked.connect(self._retry_local_draft)
        source_form.addWidget(self.local_delivery_retry)
        self.local_cleanup_button = QPushButton('Geçici proje kopyasını temizle…')
        self.local_cleanup_button.clicked.connect(self._cleanup_local_candidate)
        source_form.addWidget(self.local_cleanup_button)
        self._add_stage(self.sidebar_layout, '2  ·  Kaynak kodu ve sürüm kontrolü',
                        [], extra=source_form)
        self._add_stage(self.sidebar_layout, '3  ·  GitHub Runner kurulumu', runner_buttons + github_buttons[:3])
        self._add_stage(self.sidebar_layout, '4  ·  Derleme ve test paketleme',
                        [self.automate], extra=build_form)
        self.local_package_review = QPushButton('Paketi ve test sonuçlarını incele')
        self.local_package_review.clicked.connect(self._open_local_package_review)
        self.local_extension_verify = QPushButton('Son Yerel Eklenti ZIP’ini Doğrula')
        self.local_extension_verify.clicked.connect(self._verify_local_extension)
        self._add_stage(self.sidebar_layout, '5  ·  Artifact ve test kanıtlarını doğrulama',
                        [self.artifact_select_button, self.artifact_auto_button,
                         self.artifact_import_button, self.artifact_local_zip_button, self.actions_setup_review_button, self.review_link_button, self.evidence_status_button, self.evidence_next_button, self.evidence_go_button, self.artifact_download_button, self.artifact_check_button,
                         self.evidence_review_button, self.candidate_review_button,
                         self.candidate_bridge_button, self.local_extension_verify, self.local_package_review])
        self._add_stage(self.sidebar_layout, '6  ·  İmza anahtarları ve güvenli imzalama',
                        [register, generate, self.sign_button,
                         self.candidate_sign_button], extra=signing_row)
        self.release_notice = QLabel('Yayın yalnızca doğrulanmış, yönetilen iş klasörü üzerinden yapılır. Test ve Ed25519 kanıtları zorunludur.')
        self.release_notice.setWordWrap(True)
        self.release_notice.setObjectName('subtitle')
        self.full_draft_button = QPushButton('Test et, imzala ve GitHub taslağı aç')
        self.full_draft_button.setToolTip('Yeni GitHub main kaynaklarından taslak ve uzak doğrulama; resmî yayın veya PR birleştirme YOK')
        self.full_draft_button.clicked.connect(self._prepare_full_draft)
        self.candidate_pipeline_button = QPushButton('GitHub dosyalarından test paketi hazırla')
        self.candidate_pipeline_button.clicked.connect(self._prepare_managed_candidate)
        self.candidate_pipeline_button.setToolTip('Onaylı yerel iş: kaynak, test ve kurulum adayı; imza veya GitHub yayını yapmaz')
        self.managed_sign_button = QPushButton('Test edilmiş paketi imzala')
        self.managed_sign_button.clicked.connect(self._sign_managed_candidate)
        self.bridge_sign_button = QPushButton('Geçiş Anahtarıyla İmzala…')
        self.bridge_sign_button.clicked.connect(self._sign_mizansen_bridge)
        self.bridge_sign_button.setToolTip('Kalıcı anahtarı değiştirmez. Şu an yalnızca köprü güven politikası doğrulanmış projeler desteklenir; yayın yapmaz.')
        self.draft_pipeline_button = QPushButton('İmzala ve GitHub taslağını doğrula')
        self.draft_pipeline_button.clicked.connect(self._sign_and_prepare_draft)
        self.draft_pipeline_button.setToolTip('Yalnızca onaylı GitHub taslağı oluşturur; resmî yayını başlatmaz')
        self.release_inspect_button = QPushButton('Yayın hazırlığını kontrol et')
        self.release_inspect_button.setToolTip('Bu işlem paket çıktı klasörünü değil, Jobs/job-... olarak oluşturulmuş yönetilen yayın işini denetler')
        self.release_inspect_button.clicked.connect(self._inspect_release_job)
        self.release_draft_button = QPushButton('GitHub yayın taslağı oluştur')
        self.release_draft_button.clicked.connect(self._create_release_draft)
        self.release_verify_button = QPushButton('GitHub’daki taslağı doğrula')
        self.release_verify_button.clicked.connect(self._verify_release_draft)
        self.release_publish_button = QPushButton('Yayını onayla')
        self.release_publish_button.clicked.connect(self._publish_release_job)
        self._add_stage(self.sidebar_layout, '7  ·  Yayın öncesi son kontrol',
                        [self.full_draft_button, self.candidate_pipeline_button, self.draft_pipeline_button, self.managed_sign_button, self.bridge_sign_button, self.release_inspect_button, self.release_draft_button,
                         self.release_verify_button, self.release_publish_button],
                        extra=self._notice_layout())
        self.sidebar_layout.addStretch(1)
        # Proje ve yerel iş yönetimi ayrı bir pencere değil, ana çalışma sayfasıdır.
        from recovery_panel import RecoveryPanel
        self.recovery_panel = RecoveryPanel(self)
        self.recovery_back_button = QPushButton('← İş akışına dön')
        self.recovery_back_button.setObjectName('secondaryButton')
        self.recovery_back_button.setMaximumWidth(220)
        self.recovery_back_button.clicked.connect(self._close_recovery)
        self.recovery_panel.layout().insertWidget(0, self.recovery_back_button)
        self.stage_stack.addWidget(self.recovery_panel)
        self.stage_titles.append('Projeler ve yerel işler')
        self.stage_hints.append('Projeleri ve yerel işleri buradan yönetin. Yayın işlemleri ayrıca onay gerektirir.')
        self.stage_panels.append((self.recovery_button, self.recovery_panel))
        self._build_settings_page(setup_row)
        self._install_integrated_tool_pages()
        self.home_page = self._build_automatic_home()
        self.home_page_index = self.stage_stack.addWidget(self.home_page)
        self.stage_stack.addWidget(self.result_panel)
        self.stage_stack.setCurrentIndex(0)
        self.current_stage_hint.setText(self.stage_hints[0])
        self.progress_app_label = QLabel('')
        self.progress_app_label.setObjectName('operationProgressApp')
        self.progress_app_label.setMinimumWidth(0)
        self.progress_app_label.hide()  # Redundant title; the journal already identifies the operation.
        self.progress_operation_label = QLabel('')
        self.progress_operation_label.setObjectName('subtitle')
        self.progress_operation_label.setWordWrap(True)
        self.progress_operation_label.hide()  # Stage list already describes the current operation.
        self.progress_stage_count = QLabel('0/8 aşama')
        self.progress_stage_count.setObjectName('operationProgressCount')
        self.progress_status = QLabel('Bekliyor')
        self.progress_status.setObjectName('operationProgressStatus')
        self.operation_progress.setMinimumWidth(140)
        self.operation_progress.setMaximumWidth(250)
        self.operation_progress.setSizePolicy(QSizePolicy.Fixed, QSizePolicy.Fixed)
        self.operation_progress.setMaximumHeight(12)
        progress_layout = self.automatic_progress_panel.layout()
        progress_identity = QHBoxLayout()
        progress_identity.setSpacing(10)
        progress_identity.addWidget(self.progress_app_label)
        progress_identity.addWidget(self.progress_operation_label, 1)
        self.progress_operation_label.hide()
        progress_heading = QHBoxLayout()
        progress_heading.setContentsMargins(0, 1, 0, 0)
        progress_heading.setSpacing(7)
        # Only the bar and its percentage belong on this bottom row.
        progress_heading.addStretch(1)
        progress_heading.addWidget(self.operation_progress, 0, Qt.AlignRight)
        progress_heading.addWidget(self.progress_status, 0, Qt.AlignRight)
        self.operation_phase.hide()
        # Stage count replaces the redundant 'İşlem çalışıyor...' status text.
        self.statusBar().addWidget(self.progress_stage_count)
        self.progress_stage_count.setVisible(True)
        progress_layout.insertLayout(0, progress_identity)
        # Place numerical completion below stage rows, never above them.
        self._journal_progress_heading = progress_heading
        self.log_title = QLabel('İŞLEM GÜNLÜĞÜ')
        self.log_title.setObjectName('sectionEyebrow')
        layout.addWidget(self.log_title)
        log_footer = QHBoxLayout()
        self.detail_log_toggle = QPushButton('Ayrıntılı Günlüğü Göster')
        self.detail_log_toggle.setObjectName('secondaryButton')
        self.detail_log_toggle.setCheckable(True)
        self.detail_log_toggle.setChecked(False)
        self.detail_log_toggle.toggled.connect(self._set_detail_log_visible)
        log_footer.addWidget(self.detail_log_toggle)
        log_footer.addStretch(1)
        self.log_copy = QPushButton('Kopyala')
        self.log_copy.setIcon(QIcon(str(ROOT / 'assets' / 'icons' / 'copy.svg')))
        self.log_copy.setIconSize(QSize(16, 16))
        self.log_copy.setObjectName('logUtilityButton')
        self.log_copy.setToolTip('Günlüğün tamamını panoya kopyala')
        self.log_copy.clicked.connect(self._copy_log)
        log_footer.addWidget(self.log_copy)
        self.log_clear = QPushButton('Temizle')
        self.log_clear.setObjectName('logUtilityButton')
        self.log_clear.setToolTip('Yalnızca ekrandaki günlüğü temizle; dosyalara dokunmaz')
        self.log_clear.clicked.connect(self._clear_log)
        log_footer.addWidget(self.log_clear)
        self.log_toggle = QPushButton('Ayrıntılı günlük')
        self.log_toggle.setObjectName('logToggleButton')
        self.log_toggle.setToolTip('Teknik kayıtları ana işlem alanında aç veya kapat (Ctrl+L)')
        self.log_toggle.clicked.connect(self._toggle_log_height)
        log_footer.addWidget(self.log_toggle)
        self.cancel_button.setObjectName('logStopButton')
        log_footer.addWidget(self.cancel_button)
        journal = QFrame()
        journal.setObjectName('operationJournal')
        journal_layout = QVBoxLayout(journal)
        journal_layout.setContentsMargins(6, 2, 6, 2)
        journal_layout.setSpacing(1)
        layout.addWidget(journal)
        self.log = QPlainTextEdit()
        self.log.setObjectName('operationJournalText')
        self.log.setReadOnly(True)
        self.log.setMinimumHeight(48)
        self.log.setMaximumHeight(180)
        self.log.setFixedHeight(52)
        self.log.setPlaceholderText('Kontrol ve test çıktıları burada görüntülenir…')
        self.log.setMaximumBlockCount(12000)
        self._pending_log_lines = []
        self._summary_log_lines = []
        self._workflow_stage_plan = ()
        self._log_flush_scheduled = False
        self.log.setVisible(False)
        self.log_detail_visible = False
        self.log_copy.setVisible(False)
        self.log_clear.setVisible(False)
        self.log_toggle.setVisible(False)
        self.journal_stage_panel = QFrame(journal)
        self.journal_stage_panel.setObjectName('journalStagePanel')
        stage_layout = QVBoxLayout(self.journal_stage_panel)
        stage_layout.setContentsMargins(5, 2, 5, 2)
        stage_layout.setSpacing(1)
        self.journal_stage_panel.setMinimumHeight(95)
        self.journal_stage_heading = QLabel('İş akışı · Aşamalar')
        self.journal_stage_heading.setObjectName('journalStageHeading')
        self.journal_stage_heading.setFixedHeight(14)
        stage_layout.addWidget(self.journal_stage_heading)
        self.journal_stage_heading.hide()
        self.journal_stage_rows = []
        for index in range(5):
            line = QLabel()
            line.setObjectName('journalStageRow')
            line.setWordWrap(False)
            line.setFixedHeight(17)
            line.setProperty('stageStatus', 'Bekliyor')
            stage_layout.addWidget(line)
            self.journal_stage_rows.append(line)
        self.journal_stage_panel.hide()
        self.journal_stage_scroll = QScrollArea(journal)
        self.journal_stage_scroll.setObjectName('journalStageScroll')
        self.journal_stage_scroll.setWidgetResizable(True)
        self.journal_stage_scroll.setFrameShape(QFrame.NoFrame)
        self.journal_stage_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.journal_stage_scroll.setVerticalScrollBarPolicy(Qt.ScrollBarAsNeeded)
        self.journal_stage_scroll.setFixedHeight(86)
        self.journal_stage_scroll.setWidget(self.journal_stage_panel)
        # A fixed viewport keeps the main menus stable while stages scroll.
        # Footer buttons stay to the right; progress is bottom-right.
        journal_body = QHBoxLayout()
        journal_body.setContentsMargins(0, 0, 0, 0)
        journal_body.setSpacing(8)
        journal_left = QVBoxLayout()
        journal_left.setContentsMargins(0, 0, 0, 0)
        journal_left.setSpacing(0)
        journal_left.addWidget(self.journal_stage_scroll)
        journal_body.addLayout(journal_left, 1)
        journal_body.addLayout(log_footer, 0)
        journal_layout.addLayout(journal_body)
        # Technical details expand here on the same main-workflow page.
        journal_layout.addWidget(self.log)
        journal_layout.addLayout(self._journal_progress_heading)
        self._log_shortcut = QShortcut(QKeySequence('Ctrl+L'), self)
        self._log_shortcut.activated.connect(self._toggle_log_height)
        self._stage_shortcuts = []
        for stage_number in range(1, 8):
            shortcut = QShortcut(QKeySequence(f'Ctrl+{stage_number}'), self)
            shortcut.activated.connect(lambda index=stage_number - 1: self._select_stage(index))
            self._stage_shortcuts.append(shortcut)
        self.statusBar().showMessage('Hazır — yalnızca yerel işlemler')
        self.stage_stack.currentChanged.connect(self._update_workflow_visibility)
        self._changed_category(self.category_choice.currentText())
        self._apply_theme()
        self._set_execution_mode(self.execution_mode)
        self._set_usage_mode(self.usage_mode, persist=False)
        self._reflow_action_buttons()
        QTimer.singleShot(0, self._update_primary_navigation_layout)
        from visual_identity import apply as apply_identity
        apply_identity(self)

    def _build_automatic_home(self):
        page = QScrollArea(self.stage_stack)
        page.setObjectName('automaticHomeScroll')
        page.setWidgetResizable(True)
        page.setFrameShape(QFrame.NoFrame)
        page.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        content = QWidget()
        content.setObjectName('automaticHomePage')
        layout = QVBoxLayout(content)
        layout.setContentsMargins(12, 8, 12, 10)
        layout.setSpacing(9)
        heading = QLabel('Ne yapmak istiyorsunuz?')
        heading.setObjectName('pageTitle')
        layout.addWidget(heading)
        self.automatic_home_status = QLabel('')
        self.automatic_home_status.setObjectName('subtitle')
        self.automatic_home_status.setWordWrap(True)
        identity = QHBoxLayout()
        self.automatic_app_icon = QLabel()
        self.automatic_app_icon.setFixedSize(34, 34)
        identity.addWidget(self.automatic_app_icon)
        identity.addWidget(self.automatic_home_status, 1)
        self.automatic_app_name = QLabel('')
        self.automatic_app_name.setObjectName('automaticAppName')
        self.automatic_app_name.setWordWrap(True)
        identity.addWidget(self.automatic_app_name, 2)
        version_row = QHBoxLayout()
        version_label = QLabel('Sürüm')
        version_row.addWidget(version_label)
        self.automatic_version_input = QLineEdit(self.version.text())
        self.automatic_version_input.setPlaceholderText('Örn. 1.2.3')
        self.automatic_version_input.setMaximumWidth(180)
        self.automatic_version_input.setAccessibleName('Yeni paket sürümü')
        self.automatic_version_input.textChanged.connect(self._automatic_version_changed)
        self.version.textChanged.connect(self._sync_automatic_version)
        version_row.addWidget(self.automatic_version_input)
        suggest = QPushButton('Sürüm öner')
        suggest.setObjectName('secondaryButton')
        suggest.setToolTip('Seçili uygulamanın son kararlı yayınına göre sürüm öner')
        suggest.clicked.connect(self._suggest_version)
        version_row.addWidget(suggest)
        version_row.addStretch(1)
        identity.addLayout(version_row, 3)
        layout.addLayout(identity)

        source_row = QGridLayout()
        source_row.setHorizontalSpacing(7)
        source_row.setVerticalSpacing(6)
        source_label = QLabel('Kaynak')
        source_row.addWidget(source_label, 0, 0)
        self.automatic_github_source_button = QPushButton('GitHub')
        self.automatic_github_source_button.setObjectName('workflowModeButton')
        self.automatic_github_source_button.setCheckable(True)
        self.automatic_github_source_button.clicked.connect(lambda: self._set_source_mode('github'))
        source_row.addWidget(self.automatic_github_source_button, 0, 1)
        self.automatic_local_source_button = QPushButton('Yerel kaynak')
        self.automatic_local_source_button.setObjectName('workflowModeButton')
        self.automatic_local_source_button.setIcon(
            self.style().standardIcon(QStyle.SP_ComputerIcon))
        self.automatic_local_source_button.setCheckable(True)
        self.automatic_local_source_button.clicked.connect(lambda: self._set_source_mode('computer'))
        source_row.addWidget(self.automatic_local_source_button, 0, 2)
        self.automatic_source_browse = QPushButton('Proje dosyası seç…')
        self.automatic_source_browse.setObjectName('secondaryButton')
        self.automatic_source_browse.setIcon(
            self.style().standardIcon(QStyle.SP_DialogOpenButton))
        self.automatic_source_browse.clicked.connect(self._choose_local_source)
        source_row.addWidget(self.automatic_source_browse, 1, 0)
        self.automatic_source_path = QLineEdit()
        self.automatic_source_path.setReadOnly(True)
        self.automatic_source_path.setPlaceholderText('Bilgisayardan kaynak seçilmedi')
        self.automatic_source_path.setToolTip(
            'Kaynak klasörünüz korunur; işlem yalıtılmış bir kopyada yürütülür.')
        source_row.addWidget(self.automatic_source_path, 1, 1, 1, 2)
        source_row.setColumnStretch(1, 1)
        source_row.setColumnStretch(2, 1)
        layout.addLayout(source_row)

        self.automatic_action_grid = QWidget()
        actions = QGridLayout(self.automatic_action_grid)
        self.automatic_action_layout = actions
        actions.setHorizontalSpacing(10)
        actions.setVerticalSpacing(8)
        cards = (
            ('Kurulum dosyası oluştur', 'Kaynağı kontrol et, testleri çalıştır ve yerel paket hazırla.',
             self._automatic_build, QStyle.SP_DialogSaveButton),
            ('Yeni sürüm hazırla', 'İmzalı aday ve GitHub taslağı için mevcut güvenlik onaylarını izle.',
             self._prepare_full_draft, QStyle.SP_ArrowUp),
            ('Hazır paketi kontrol et', 'Var olan imza ve güncelleme kanıtını doğrula; yeniden derleme yapma.',
             self._automatic_import_package, QStyle.SP_DialogApplyButton),
            ('Önceki işlemler', 'İş geçmişini ve doğrulanmış kanıtları görüntüle.',
             self._automatic_history, QStyle.SP_BrowserReload),
        )
        self.automatic_action_cards = {}
        for index, (title, hint, handler, icon) in enumerate(cards):
            button = QPushButton(f'{title}\n{hint}')
            button.setObjectName('automaticActionCard')
            button.setIcon(self.style().standardIcon(icon))
            button.setIconSize(QSize(22, 22))
            button.setMinimumHeight(78)
            button.setMinimumWidth(0)
            button.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Fixed)
            button.setToolTip(title + '\n' + hint)
            button.setProperty('cardTitle', {
                'Kurulum dosyası oluştur': 'Paket hazırla',
                'Yeni sürüm hazırla': 'GitHub taslağı hazırla',
                'Hazır paketi kontrol et': 'Paketi kontrol et',
                'Önceki işlemler': 'Geçmişi gör',
            }[title])
            button.setProperty('cardHint', hint)
            button.clicked.connect(handler)
            actions.addWidget(button, index // 2, index % 2)
            self.automatic_action_cards[title] = button
        actions.setColumnStretch(0, 1)
        actions.setColumnStretch(1, 1)
        layout.addWidget(self.automatic_action_grid)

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

    def _refresh_automatic_home(self):
        if not hasattr(self, 'automatic_app_name'):
            return
        name = self.app_choice.currentText()
        app = APPLICATIONS.get(name)
        local_path = self._local_source_folders.get(app, '')
        local_ready = self.source_mode == 'computer' and bool(local_path)
        self.automatic_app_name.setText(name if app else Path(local_path).name if local_ready else 'Henüz uygulama seçilmedi')
        index = self.app_choice.currentIndex()
        icon = self.app_choice.itemIcon(index) if index >= 0 else QIcon()
        self.automatic_app_icon.setPixmap(icon.pixmap(32, 32) if app else QPixmap())
        self.automatic_home_status.setText(
            'Kaynak: ' + ('Yerel kaynak' if self.source_mode == 'computer' else 'GitHub'))
        release_card = self.automatic_action_cards.get('Yeni sürüm hazırla')
        if release_card:
            release_card.setProperty('cardTitle', 'GitHub taslağına paket yükle' if self.source_mode == 'computer' else 'GitHub taslağı hazırla')
            release_card.setProperty('cardHint',
                'Yerel paketi test et, derle ve GitHub aday taslağına yükle.' if self.source_mode == 'computer' else
                'İmzalı aday ve GitHub taslağı için mevcut güvenlik onaylarını izle.')
            allowed = bool(app) and app != SELF_APP and (self.source_mode == 'github' or app in VERIFIED_BUILD)
            release_card.setEnabled(allowed)
            release_card.setToolTip(
                'Önce uygulama/eklenti seçin.' if not app else
                'Bu proje için doğrulanmış derleme tarifi gerekli.' if not allowed else
                'Yerel kaynağı test edip derler ve GitHub aday taslağına yükler; resmî yayın yapmaz.'
                if self.source_mode == 'computer' else
                'Yalnızca mevcut onaylı güvenlik adımlarıyla taslak hazırlar; yayın yapmaz.')
        build_card = self.automatic_action_cards.get('Kurulum dosyası oluştur')
        if build_card:
            build_card.setEnabled(True)
            build_card.setToolTip('Bir kaynak seçin. Derleme yöntemi proje dosyalarından belirlenir.')
        review_card = self.automatic_action_cards.get('Hazır paketi kontrol et')
        if review_card:
            review_card.setEnabled(bool(app) and app != SELF_APP)
            review_card.setToolTip(
                'Önce uygulama/eklenti seçin.' if not app else
                'Var olan imza ve güncelleme kanıtını doğrula; yeniden derleme yapma.')
        self.automatic_github_source_button.setEnabled(app != SELF_APP)
        self.automatic_github_source_button.setChecked(self.source_mode == 'github')
        self.automatic_local_source_button.setChecked(self.source_mode == 'computer')
        self.automatic_source_path.setText(local_path if app else self._local_source_entries.get(None, ''))
        self.automatic_source_browse.setVisible(self.source_mode == 'computer')
        self.automatic_source_path.setVisible(self.source_mode == 'computer')
        self.automatic_source_path.setToolTip(local_path)
        self._reflow_automatic_cards()

    def _reset_automatic_progress(self):
        self._automatic_progress_active = None
        for key, (title, row) in self.automatic_progress_rows.items():
            self._automatic_progress_states[key] = 'Bekliyor'
            row.setText(f'○ {title} — Bekliyor')
            row.setVisible(False)
        self._refresh_progress_header()

    def _set_automatic_progress(self, key, status):
        if key not in self.automatic_progress_rows:
            return
        title, row = self.automatic_progress_rows[key]
        self._automatic_progress_states[key] = status
        normalized = status.casefold()
        icon = ('✓' if normalized.startswith(('tamamlandı', 'doğrulandı')) else
                '◌' if normalized.startswith('çalışıyor') else
                '×' if normalized.startswith(('başarısız', 'hazırlanamadı')) else
                '!' if normalized.startswith('durduruldu') else
                '—' if normalized.startswith('atlandı') else '○')
        row.setText(f'{icon} {title} — {status}')
        # Show concise, real stage transitions only; pending steps stay hidden.
        self._refresh_compact_progress_rows()
        self._refresh_progress_header()

    def _refresh_compact_progress_rows(self):
        # These legacy per-operation rows are retained for state compatibility,
        # but the single journal stage panel now renders all visible statuses.
        # Never insert a second colored timeline above the compact journal.
        if not hasattr(self, 'automatic_progress_rows'):
            return
        for _key, (_title, row) in self.automatic_progress_rows.items():
            row.hide()

    def _refresh_progress_header(self):
        if not hasattr(self, 'progress_app_label'):
            return
        app_name = self.app_choice.currentText()
        self.progress_app_label.setText(app_name if app_name in APPLICATIONS else 'Uygulama seçilmedi')
        self.progress_app_label.hide()
        self.progress_operation_label.setText(
            getattr(self, 'operation_description', '') or 'İşlem bekliyor')
        active = getattr(self, '_automatic_progress_active', None)
        if active in self.automatic_progress_rows:
            title = self.automatic_progress_rows[active][0]
            self.operation_phase.setText(title)
            self.progress_stage_count.setText(
                f'{list(self.automatic_progress_rows).index(active) + 1}/'
                f'{len(self.automatic_progress_rows)} aşama')
        completed = sum(value.casefold().startswith(('tamamlandı', 'doğrulandı'))
                         for value in self._automatic_progress_states.values())
        if active not in self.automatic_progress_rows:
            self.progress_stage_count.setText(
                f'{completed}/{len(self._automatic_progress_states)} aşama tamamlandı')

    def _set_detail_log_visible(self, visible):
        """Expand diagnostics in place. Never create a separate window or duplicate the stages."""
        self.log_detail_visible = bool(visible)
        self.log_title.setVisible(True)
        self.detail_log_toggle.hide()
        self.log.setVisible(bool(visible) or self.usage_mode == 'manual')
        self.log.setFixedHeight(180 if visible else 52)
        compact_stages = not visible and self.usage_mode == 'automatic' and bool(getattr(self, '_current_journal_stages', ()))
        self.journal_stage_panel.setVisible(compact_stages)
        self.journal_stage_scroll.setVisible(compact_stages)
        self.log_copy.setVisible(True)
        self.log_toggle.setVisible(True)
        self.log_toggle.setText('Ayrıntıları gizle' if visible else 'Ayrıntılı günlük')
        self.log_clear.setVisible(self.usage_mode == 'manual')
        self._pending_log_lines.clear()
        if visible:
            self.log.setPlainText('\n'.join(getattr(self, 'operation_log_lines', ())))
            bar = self.log.verticalScrollBar()
            bar.setValue(bar.maximum())
        elif self.usage_mode == 'manual':
            self.log.setPlainText('\n'.join(self._summary_log_lines))
        else:
            self.log.clear()

    def _append_summary_log(self, message):
        self._summary_log_lines.append(message)
        if not self.log_detail_visible and self.log.isVisible():
            self.log.appendPlainText(message)
            self.log.verticalScrollBar().setValue(self.log.verticalScrollBar().maximum())

    def _refresh_stage_journal(self, result=None):
        from operation_result_summary import stage_summary
        plan = self._workflow_stage_plan
        stages = stage_summary(self.operation_log_lines, result, plan)
        self._current_journal_stages = stages
        if not stages:
            self.journal_stage_scroll.hide()
            return False
        # In automatic mode one compact stage list REPLACES the old text log.
        compact = self.usage_mode == 'automatic' and not self.log_detail_visible
        self.journal_stage_panel.setVisible(compact)
        self.journal_stage_scroll.setVisible(compact)
        self.log.setVisible(not compact)
        while len(self.journal_stage_rows) < len(stages):
            line = QLabel()
            line.setObjectName('journalStageRow')
            line.setWordWrap(True)
            self.journal_stage_panel.layout().addWidget(line)
            self.journal_stage_rows.append(line)
        # Render all stages into a fixed-height scroll viewport. Keep the active
        # step on screen without changing the outer journal's dimensions.
        symbols = {'Tamamlandı': '✓', 'Çalışıyor': '◉', 'Bekliyor': '○',
                   'Başarısız': '×', 'Durduruldu': '!', 'Atlandı': '—'}
        active = next((i for i, stage in enumerate(stages)
                       if stage['status'] in ('Çalışıyor', 'Başarısız', 'Durduruldu')), None)
        if active is None:
            active = max((i for i, stage in enumerate(stages)
                          if stage['status'] == 'Tamamlandı'), default=0)
        for index, row in enumerate(self.journal_stage_rows):
            if index >= len(stages):
                row.hide()
                continue
            stage = stages[index]
            state = stage['status']
            title = stage['title']
            row.setText(f"{symbols.get(state, '○')}  {stage['number']:02d}  {title}  ·  {state}")
            row.setToolTip(f"{stage['number']}. {title} — {state}")
            row.setProperty('stageStatus', state)
            row.style().unpolish(row)
            row.style().polish(row)
            row.show()
        if compact:
            # Layout geometry is updated after the event loop finishes drawing.
            # ensureWidgetVisible follows the active row as each stage advances.
            QTimer.singleShot(0, lambda current=active: (
                self.journal_stage_scroll.ensureWidgetVisible(self.journal_stage_rows[current], 0, 4)
                if (self.journal_stage_scroll.isVisible()
                    and current < len(self.journal_stage_rows)) else None))
        self.journal_stage_heading.setText(f'İş akışı · {sum(x["status"] == "Tamamlandı" for x in stages)}/{len(stages)} aşama tamamlandı')
        completed = sum(stage['status'] == 'Tamamlandı' for stage in stages)
        count = len(stages)
        self._summary_log_lines[:] = []
        for stage in stages:
            number = stage['number']
            title = stage['title']
            icon = symbols.get(stage['status'], '○')
            self._summary_log_lines.append(f"{icon} {number:02d}  {title}  ·  {stage['status']}")
        if not self.log_detail_visible and self.usage_mode != 'automatic':
            self.log.setPlainText('\n'.join(self._summary_log_lines))
        self._set_stage_percentage(completed, count, result)
        return True

    def _set_stage_percentage(self, completed, total, result=None):
        """Represent confirmed completed stages, never a speculative compiler percentage."""
        percent = (completed * 100 // total) if total else 0
        self.operation_progress.setRange(0, 100)
        self.operation_progress.setValue(percent)
        self.operation_progress.setTextVisible(False)
        self.progress_stage_count.setText(f'{completed}/{total} aşama tamamlandı')
        self.progress_stage_count.setVisible(True)
        self.progress_status.setText(f'%{percent}')
        self.progress_status.setToolTip('Tamamlanan aşamaların oranı; derlemenin gerçek işlem yüzdesi değildir.')
        state = ('failed' if result not in (None, 0, 130) else
                 'cancelled' if result == 130 else
                 'finished' if result == 0 else 'active')
        self.operation_progress.setProperty('progressState', state)
        self.progress_status.setProperty('progressState', state)
        for widget in (self.operation_progress, self.progress_status):
            widget.style().unpolish(widget)
            widget.style().polish(widget)

    def _append_detailed_log(self, message):
        if not self.log_detail_visible:
            return
        self._pending_log_lines.append(str(message))
        if not self._log_flush_scheduled:
            self._log_flush_scheduled = True
            QTimer.singleShot(60, self._flush_detailed_log)

    def _flush_detailed_log(self):
        self._log_flush_scheduled = False
        if not self.log_detail_visible or not self._pending_log_lines:
            self._pending_log_lines.clear()
            return
        batch = '\n'.join(self._pending_log_lines)
        self._pending_log_lines.clear()
        self.log.appendPlainText(batch)
        self.log.verticalScrollBar().setValue(self.log.verticalScrollBar().maximum())

    def _record_automatic_progress(self, message):
        import re
        stage = re.fullmatch(r'\[(\d+)\]\s+(.+)', message.strip())
        if stage:
            if self._automatic_progress_active:
                self._set_automatic_progress(self._automatic_progress_active, 'Tamamlandı')
            title = stage.group(2).casefold()
            if 'kaynak' in title and 'sürüm' not in title:
                key = 'source'
            elif 'sürüm' in title or 'doğrula' in title:
                key = 'app'
            elif any(token in title for token in ('kurulum', 'paket', 'setup', 'build', 'derle')):
                key = 'setup'
            elif 'test' in title:
                key = 'tests'
            else:
                key = 'app'
            if key == 'setup' and self._automatic_progress_states['tests'] == 'Bekliyor':
                self._set_automatic_progress('tests', 'Atlandı')
            self._automatic_progress_active = key
            self._set_automatic_progress(key, 'Çalışıyor')
            if getattr(self, '_automatic_operation_active', False):
                # Real percentage is the number of verified completed stages; no marquee.
                self.operation_progress.setRange(0, 100)
                self.operation_progress.setTextVisible(False)
                self.operation_progress.setVisible(True)
                # Progress percentage is supplied by _refresh_stage_journal.
        elif message.startswith(('GitHub commit doğrulandı:', 'LOCAL_SOURCE_VERIFIED=')):
            self._set_automatic_progress('source', 'Doğrulandı')
        elif message.startswith(('SIGNING_STAGE=key-check', 'SIGNING_STAGE=signing')):
            if self._automatic_progress_active:
                self._set_automatic_progress(self._automatic_progress_active, 'Tamamlandı')
            self._automatic_progress_active = 'security'
            self._set_automatic_progress('security', 'Çalışıyor')
        elif message == 'SIGNING_STAGE=verified' or message.startswith('AUTO_SIGNING_EVIDENCE='):
            self._set_automatic_progress('security', 'Doğrulandı')
            self._automatic_progress_active = None
        elif message.startswith('AUTO_SIGNING_UNAVAILABLE='):
            if self._automatic_progress_active == 'setup':
                self._set_automatic_progress('setup', 'Tamamlandı')
            self._set_automatic_progress('security', 'Atlandı veya desteklenmiyor')
            self._automatic_progress_active = None
        elif message.startswith('FINAL_OUTPUT_VERIFIED=') or message.startswith('PACKAGE_REVIEW_STAGE=integrity-verified'):
            self._set_automatic_progress('files', 'Doğrulandı')
        elif message.startswith('AUTO_RELEASE_READINESS='):
            if self._automatic_progress_active:
                self._set_automatic_progress(self._automatic_progress_active, 'Tamamlandı')
            self._automatic_progress_active = None
            self._set_automatic_progress('result', 'Tamamlandı')
            if self._automatic_progress_states['cleanup'] == 'Bekliyor':
                self._set_automatic_progress('cleanup', 'Çalışıyor')
        elif message.startswith('WORKSPACE_CLEANUP='):
            value = message.split('=', 1)[1].split(';', 1)[0]
            cleanup_status = {'completed': 'Tamamlandı', 'retained': 'Atlandı · yeniden deneme için korundu',
                              'failed': 'Başarısız'}.get(value, 'Doğrulanmadı')
            self._set_automatic_progress('cleanup', cleanup_status)
        elif message.startswith('Başarısız çalışma alanı yeniden deneme için korundu: '):
            self._set_automatic_progress('cleanup', 'Atlandı · yeniden deneme için korundu')
        elif message.startswith('TAMAMLANDI:'):
            if self._automatic_progress_active:
                self._set_automatic_progress(self._automatic_progress_active, 'Tamamlandı')
                self._automatic_progress_active = None
            self._set_automatic_progress('result', 'Tamamlandı')
            if self._automatic_progress_states['cleanup'] == 'Bekliyor':
                self._set_automatic_progress('cleanup', 'Çalışıyor')

    def _finish_automatic_progress(self, result):
        if not getattr(self, '_automatic_operation_active', False):
            return
        active = getattr(self, '_automatic_progress_active', None)
        if active and self._automatic_progress_states.get(active) == 'Çalışıyor':
            self._set_automatic_progress(active, 'Tamamlandı' if result == 0 else 'Başarısız')
        self._automatic_progress_active = None
        if self._automatic_progress_states['result'] == 'Bekliyor':
            self._set_automatic_progress('result', 'Tamamlandı' if result == 0 else 'Hazırlanamadı')
        for key, state in tuple(self._automatic_progress_states.items()):
            if state == 'Bekliyor':
                self._set_automatic_progress(key, 'Atlandı')
        self.progress_status.setText('Tamamlandı' if result == 0 else
                                     'Durduruldu' if result == 130 else 'Başarısız')
        self.operation_progress.setRange(0, 100)
        self.operation_progress.setTextVisible(False)
        self.operation_progress.setVisible(True)
        self.automatic_progress_panel.setVisible(False)  # No duplicate header.
        self.automatic_action_grid.setVisible(True)

    def _automatic_version_changed(self, value):
        if self.version.text() != value:
            self.version.setText(value)

    def _sync_automatic_version(self, value):
        if self.automatic_version_input.text() != value:
            self.automatic_version_input.setText(value)

    def _update_primary_navigation_layout(self):
        # 1080px avoids squeezing the work surface and manual workflow sidebar.
        # The popup retains full text at 800x600 and below, without tiny fonts.
        if not hasattr(self, 'compact_navigation_button') or not hasattr(self, 'primary_navigation'):
            return
        compact = self.width() < 1080
        self.primary_navigation.setVisible(not compact)
        self.compact_navigation_button.setVisible(compact)

    def _mark_primary_navigation(self, key):
        for item_key, button in getattr(self, 'primary_nav_buttons', {}).items():
            button.setChecked(item_key == key)
        for item_key, action in getattr(self, 'compact_nav_actions', {}).items():
            action.setChecked(item_key == key)

    def _reflow_workflow_steps(self):
        if not hasattr(self, 'stage_panels') or not self.stage_panels:
            return
        available = max(280, self.sidebar.width() - 28)
        compact = available < 1300 or self.config.get('window_layout') == 'compact'
        steps = [button for button, _ in self.stage_panels[:7] if not button.isHidden()]
        choices = [self.github_source_button, self.local_source_button]
        execution = [self.local_mode_button, self.actions_mode_button]
        buttons = choices + ([] if self.mode_switch.isHidden() else execution) + steps if compact else steps
        signature = (available, compact, tuple(button.text() for button in buttons))
        if getattr(self, '_workflow_strip_signature', None) == signature:
            self._fit_workflow_height()
            return
        self._workflow_strip_signature = signature
        while self.sidebar_layout.count():
            item = self.sidebar_layout.takeAt(0)
            row = item.layout()
            if row is not None:
                while row.count():
                    row.takeAt(0)
                row.deleteLater()
        for button in choices + execution + steps:
            button.setMinimumWidth(0)
            button.setMinimumHeight(28 if compact else 36)
            button.setIconSize(QSize(14, 14) if compact else QSize(18, 18))
            button.setStyleSheet(
                'QPushButton { padding: 4px 3px; font-size: 12px; }'
                'QPushButton:checked { padding-left: 3px; }' if compact else '')
        self.workflow_header.setVisible(not compact)
        if not compact:
            for button in choices:
                self.workflow_source_layout.addWidget(button)
                button.show()
            for button in execution:
                self.workflow_mode_layout.addWidget(button)
                button.show()
        rows = []
        occupied = 0
        for button in buttons:
            width = max(button.minimumWidth(), button.sizeHint().width())
            if not rows or occupied + 6 + width > available:
                row = QHBoxLayout()
                row.setContentsMargins(0, 0, 0, 0)
                row.setSpacing(6)
                self.sidebar_layout.addLayout(row)
                rows.append(row)
                occupied = 0
            row.addWidget(button)
            occupied += width + (6 if occupied else 0)
        for row in rows:
            row.addStretch(1)
        row_height = max((max(button.minimumHeight(), button.sizeHint().height())
                          for button in buttons), default=36)
        height = len(rows) * row_height
        height += max(0, len(rows) - 1) * self.sidebar_layout.spacing() + 8
        self.nav_scroll.setFixedHeight(max(44, height))
        self._fit_workflow_height()
        QTimer.singleShot(0, self._reflow_workflow_steps)

    def _fit_workflow_height(self):
        margins = self.sidebar.layout().contentsMargins()
        height = margins.top() + margins.bottom() + self.nav_scroll.height() + 4
        if not self.workflow_header.isHidden():
            height += self.workflow_header.sizeHint().height() + self.sidebar.layout().spacing()
        if not self.local_source_row.isHidden():
            height += self.local_source_row.sizeHint().height() + self.sidebar.layout().spacing()
        self.sidebar.setFixedHeight(height)
        self.work_surface.layout().invalidate()
        self.work_surface.layout().activate()

    def _update_workflow_visibility(self, *_):
        workflow_pages = [page for _, page in self.stage_panels[:7]]
        page = self.stage_stack.currentWidget()
        if isinstance(page, QScrollArea):
            page = page.widget()
        visible = self.usage_mode == 'manual' and page in workflow_pages
        self.sidebar.setVisible(visible)
        self.source_label.hide()
        self.execution_label.hide()
        self.mode_summary.hide()
        self.mode_switch.setToolTip(self.mode_summary.text())
        self.recovery_button.hide()
        self._reflow_workflow_steps()

    def _navigate_primary_section(self, key, page_index):
        if self.thread is not None:
            QMessageBox.information(self, 'İşlem sürüyor',
                                    'Bu bölüme geçmeden önce çalışan işlemin bitmesini bekleyin.')
            return False
        self.stage_stack.setCurrentIndex(page_index)
        self._mark_primary_navigation(key)
        return True

    def _set_usage_mode(self, mode, *, persist=True):
        if mode not in ('automatic', 'manual'):
            raise ValueError('Bilinmeyen kullanım modu')
        if self.thread is not None:
            return
        self.usage_mode = mode
        automatic = mode == 'automatic'
        self.automatic_mode_button.setChecked(automatic)
        self.manual_mode_button.setChecked(not automatic)
        self.nav_scroll.setVisible(not automatic)
        self._update_workflow_visibility()
        self._update_primary_navigation_layout()
        self._mark_primary_navigation('automatic' if automatic else 'manual')
        self.current_stage_title.setVisible(not automatic)
        self.current_stage_hint.setVisible(not automatic)
        self.execution_label.hide()
        self.mode_switch.setVisible(not automatic and self.category_choice.currentText() != 'Chrome / Edge Eklentileri')
        self.mode_summary.hide()
        self.source_label.setText('PROJE KAYNAĞI')
        self.operation_queue_button.setVisible(False)
        self.windows_test_button.setVisible(False)
        self.recovery_button.setVisible(True)
        self.automatic_progress_panel.setVisible(False)  # Suppress duplicate status header.
        self._refresh_compact_progress_rows()
        self.detail_log_toggle.setChecked(False)
        self._set_detail_log_visible(False)
        if automatic:
            self._refresh_automatic_home()
            self.work_surface.setVisible(True)
            self.stage_stack.setVisible(True)
            self.result_panel.setVisible(False)
            self.stage_stack.setCurrentIndex(self.home_page_index)
            self.current_stage_title.setText(APP_NAME)
            self.current_stage_hint.setText('')
            self._reflow_automatic_cards()
        else:
            self.work_surface.setVisible(True)
            self.result_panel.setVisible(False)
            self.stage_stack.setVisible(True)
            if APPLICATIONS.get(self.app_choice.currentText()) == SELF_APP:
                self._update_category_workflow()
            else:
                self._select_stage(0)
        self._update_workflow_visibility()
        if persist:
            self.config['usage_mode'] = mode
            self._save_config()

    def _return_from_result(self):
        page, title, hint = self._operation_return_view
        if page is self.home_page:
            self._return_to_automatic_home()
            return
        self.stage_stack.setCurrentWidget(page)
        self.current_stage_title.setText(title)
        self.current_stage_hint.setText(hint)

    def _return_to_automatic_home(self):
        self.result_panel.setVisible(False)
        self.result_home_button.setVisible(False)
        self.work_surface.setVisible(True)
        self.sidebar.setVisible(False)
        self._update_primary_navigation_layout()
        self._mark_primary_navigation('automatic')
        self.stage_stack.setVisible(True)
        self.stage_stack.setCurrentIndex(self.home_page_index)
        self.current_stage_title.setText(APP_NAME)
        self.current_stage_hint.setText('')
        self._reflow_automatic_cards()

    def _open_generic_package(self, checked=False, *, automatic=False):
        if self.thread is not None:
            return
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
        source.setAcceptDrops(True)
        source.setPlaceholderText('Proje dosyası, arşiv veya klasör bırakın')
        source.setToolTip('Dosyayı veya klasörü buraya bırakın ya da GitHub depo adresi girin.')
        source.setMinimumWidth(140)
        selected = APPLICATIONS.get(self.app_choice.currentText())
        local = self._local_source_entries.get(selected) or self._local_source_folders.get(selected)
        preset = getattr(self, '_project_package_source_pending', None)
        self._project_package_source_pending = None
        source.setText(preset or ((local or '') if self.source_mode == 'computer' else REPOSITORIES.get(selected, '')))
        row = QHBoxLayout()
        row.addWidget(source)
        pick = QPushButton('Kaynak seç…')
        pick.clicked.connect(lambda: source.setText(
            QFileDialog.getOpenFileName(self, 'Proje dosyası veya arşivi seç', '', 'Tüm dosyalar (*)')[0]
            or source.text()))
        row.addWidget(pick)
        form.addRow('Kaynak', row)
        project_type = QLabel('Kaynak seçilmedi')
        project_type.setWordWrap(True)
        form.addRow('Proje türü', project_type)
        entry = QLineEdit()
        entry.setPlaceholderText('Örn. src/main.py')
        form.addRow('Python başlangıç dosyası (isteğe bağlı)', entry)
        recipe_choice = QComboBox()
        recipe_choice.addItem('Otomatik seçim', '')
        recipe_choice.setToolTip('Birden fazla .NET projesinde derlenecek projeyi seçin.')
        form.addRow('Derleme tarifi / .NET projesi', recipe_choice)
        selection_note = QLabel('')
        selection_note.setWordWrap(True)
        form.addRow('Tarif durumu', selection_note)
        expected_output = QLabel('Kaynak seçildiğinde belirlenecek')
        expected_output.setWordWrap(True)
        form.addRow('Derleme yöntemi ve beklenen çıktı', expected_output)
        name = QLineEdit(selected or 'Uygulamam')
        form.addRow('Paket adı', name)
        last_suggestion = name.text()

        def suggest():
            nonlocal last_suggestion
            if name.text() not in ('', last_suggestion):
                return
            proposed = suggest_package_name(source.text().strip())
            if proposed:
                last_suggestion = proposed
                name.setText(proposed)

        def inspect_source():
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
                options = discover_candidates(raw)
                for project in options['dotnet_projects']:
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
                kind = preview_project_type(raw)
                if Path(raw).is_dir():
                    from generic_build_plan import plan_candidate
                    preview = plan_candidate(raw, Path.home() / 'Package-Pilotage-Preview-Output')
                    if preview['engine'] and not preview['issues']:
                        expected_output.setText(f"{preview['engine']} · {preview['output_kind']}")
                    elif preview['selection_required']:
                        expected_output.setText('Birden fazla tarif var · seçim zorunlu')
                    else:
                        expected_output.setText('Derleme tarifi ayrıca doğrulanacak')
                else:
                    expected_output.setText('Arşiv/GitHub çalışma kopyasında doğrulanacak')
                project_type.setText({
                    'python': 'Python', 'electron': 'Electron', 'node': 'Node.js',
                    'web': 'Web uygulaması', 'dotnet': '.NET', 'cpp': 'C / C++',
                    'java': 'Java', 'browser-extension': 'Tarayıcı eklentisi',
                    'multiple': 'Birden fazla teknoloji algılandı',
                }.get(kind, 'Proje türü belirlenemedi'))
            except (OSError, ValueError, RuntimeError, BadZipFile):
                project_type.setText('Kaynak okunamadı veya proje türü belirlenemedi')
            suggest()

        inspect_timer = QTimer(panel)
        inspect_timer.setSingleShot(True)
        inspect_timer.setInterval(200)
        inspect_timer.timeout.connect(inspect_source)
        def source_changed():
            entry.clear()
            inspect_timer.start()

        source.textChanged.connect(source_changed)
        inspect_source()
        package_format = QComboBox()
        for label, value in (('Otomatik · uygun Windows kurulum paketi', 'auto'),
                             ('Windows kurulum dosyası (Setup.exe)', 'setup'),
                             ('Taşınabilir paket', 'portable')):
            package_format.addItem(label, value)
        form.addRow('Paket türü', package_format)
        version = QLineEdit(self.version.text().strip() if automatic else '')
        version.setPlaceholderText('Proje sürümü · örn. 1.0.0')
        form.addRow('Sürüm', version)
        publisher = QLineEdit(self.publisher_name.text().strip())
        publisher.setPlaceholderText('Dosya özelliklerinde ve kurulumda görünen ad')
        form.addRow('Yayıncı adı', publisher)
        icon_path = QLineEdit()
        icon_path.setPlaceholderText('Proje simgesini otomatik bul')
        icon_row = QHBoxLayout()
        icon_row.addWidget(icon_path)
        icon_pick = QPushButton('Simge seç…')
        icon_pick.clicked.connect(lambda: icon_path.setText(
            QFileDialog.getOpenFileName(self, 'Windows simgesini seç', '', 'Windows simgesi (*.ico)')[0]
            or icon_path.text()))
        icon_row.addWidget(icon_pick)
        form.addRow('Uygulama simgesi', icon_row)
        windowed = QCheckBox('Konsol penceresini gizle (Python)')
        form.addRow(windowed)
        from output_paths import desktop_path
        destination = desktop_path()
        output = QLineEdit(str(destination if destination.is_dir() else Path.home()))
        output_row = QHBoxLayout()
        output_row.addWidget(output)
        output_pick = QPushButton('Değiştir…')
        output_pick.clicked.connect(lambda: output.setText(
            QFileDialog.getExistingDirectory(self, 'Paket klasörünü seç', output.text()) or output.text()))
        output_row.addWidget(output_pick)
        form.addRow('Paketin kaydedileceği yer', output_row)
        notice = QLabel('Package Pilotage kaynak türünü tanır ve uygun paketi hazırlar. '
                        'Projenin derleme ve test kodu bu bilgisayarda çalışabilir. Yalnız güvendiğin bir kaynak seç.')
        notice.setWordWrap(True)
        form.addRow(notice)
        controls = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        controls.button(QDialogButtonBox.Ok).setText('Paketi hazırla')
        controls.button(QDialogButtonBox.Cancel).setText('Geri dön')
        controls.accepted.connect(lambda: self._start_generic_package(
            source, entry, name, output, windowed, package_format, version, publisher, icon_path, recipe_choice))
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
        if automatic and source.text().strip():
            from source_candidates import discover_candidates
            raw = source.text().strip()
            try:
                options = discover_candidates(raw) if Path(raw).exists() else None
            except (OSError, ValueError, BadZipFile):
                options = None
            if options is not None and not options['selection_required']:
                old_form = getattr(self, '_automatic_generic_form', None)
                if old_form is not None:
                    old_form.deleteLater()
                self._automatic_generic_form = page
                self._start_generic_package(source, entry, name, output, windowed,
                                            package_format, version, publisher, icon_path, recipe_choice)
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
        self._mark_primary_navigation('automatic' if automatic else 'package')
        self.current_stage_title.setText('Otomatik paketleme · eksik bilgileri tamamla' if automatic else 'Projeden paket hazırla')
        self.current_stage_title.show()
        self.current_stage_hint.hide()
        for button, _ in self.stage_panels:
            button.setChecked(False)

    def _start_generic_package(self, source, entry, name, output, windowed,
                               package_format, version, publisher, icon_path, recipe_choice=None):
        from generic_exe import package_name, repository

        raw = source.text().strip()
        if not raw:
            QMessageBox.warning(self, 'Kaynak gerekli', 'Bir dosya, klasör veya GitHub deposu seç.')
            return
        if Path(raw).expanduser().exists():
            source_args = ['--source', raw]
        else:
            try:
                source_args = ['--github', repository(raw)]
            except ValueError as exc:
                QMessageBox.warning(self, 'Kaynak bulunamadı', str(exc))
                return
        # Preview is advisory; backend repeats the validation in its isolated source copy.
        selected_recipe = recipe_choice.currentData() if recipe_choice is not None else None
        if Path(raw).expanduser().exists():
            try:
                from source_candidates import discover_candidates
                options = discover_candidates(raw)
                if len(options['python_entries']) > 1 and not entry.text().strip():
                    QMessageBox.warning(self, 'Giriş dosyası seçimi gerekli',
                                        'Birden fazla Python başlangıç dosyası bulundu: ' +
                                        ', '.join(options['python_entries']))
                    return
                if len(options['dotnet_projects']) > 1 and not selected_recipe:
                    QMessageBox.warning(self, 'Derleme tarifi seçimi gerekli',
                                        'Birden fazla .NET projesi var. Birini seçin.')
                    return
            except (OSError, ValueError, BadZipFile) as exc:
                QMessageBox.warning(self, 'Kaynak ön kontrolü başarısız', str(exc))
                return
        destination = output.text().strip()
        if not destination or not Path(destination).expanduser().is_dir():
            QMessageBox.warning(self, 'Paket klasörü gerekli', 'Var olan bir çıktı klasörü seç.')
            return
        try:
            filename = package_name(name.text())
        except ValueError as exc:
            QMessageBox.warning(self, 'Paket adı', str(exc))
            return
        command = [sys.executable, str(ROOT / 'generic_exe.py'), *source_args,
                   '--name', filename, '--output', destination, '--authorized',
                   '--package-format', package_format.currentData(),
                   '--version', version.text().strip(), '--publisher', publisher.text().strip()]
        if entry.text().strip():
            command.extend(['--entry', entry.text().strip()])
        if selected_recipe:
            command.extend(['--recipe', selected_recipe])
        if windowed.isChecked():
            command.append('--window')
        if icon_path.text().strip():
            command.extend(['--icon', icon_path.text().strip()])
        self._launch(command, 'Proje türünü tanı ve paket hazırla',
                     workflow_stages=['Kaynağı hazırla', 'Proje türünü tanı',
                                      'Bağımlılıkları ve testleri çalıştır', 'Paketi oluştur', 'Paketi doğrula'])

    def _automatic_build(self):
        if self.thread is not None:
            return
        if self.source_mode == 'computer':
            selected = APPLICATIONS.get(self.app_choice.currentText())
            if not self._local_source_entries.get(selected):
                self._choose_local_source()
                if not self._local_source_entries.get(selected):
                    return
        self._open_generic_package(automatic=True)

    def _automatic_import_package(self):
        if not self._require_application():
            return
        artifact, _ = QFileDialog.getOpenFileName(
            self, 'Önceden imzalanmış Windows paketini seç', str(Path.home()),
            'Windows paketleri (*.exe)')
        if not artifact:
            return
        command = [sys.executable, str(ROOT / 'recovery_cli.py'), 'import-package',
                   '--jobs', str(ROOT / 'Jobs'), '--app', self.current_app(), '--artifact', artifact]
        if self.version.text().strip():
            command.extend(['--expected-version', self.version.text().strip()])
        self._launch(command, 'Hazır paketin receipt, SHA-256, Ed25519 ve updater manifest doğrulaması',
                     workflow_stages=['Paket bulundu', 'Dosya sağlamlığı doğrulanıyor',
                                      'Güvenlik imzası kontrol ediliyor',
                                      'Önceki işlem kanıtları inceleniyor'])

    def _automatic_history(self):
        self._set_usage_mode('automatic')
        self.result_panel.setVisible(False)
        self._open_history_page(automatic=True)

    def _history_back(self):
        if getattr(self, '_automatic_history_return', False):
            self._automatic_history_return = False
            self._set_usage_mode('automatic')
        else:
            self._open_operation_queue()

    def _build_settings_page(self, setup_row):
        """Ayarları tek sayfa içinde, bağımsız kategorilerle ve sabit kayıt alanıyla sun."""
        page = QWidget()
        page.setObjectName('settingsPage')
        outer = QVBoxLayout(page)
        outer.setContentsMargins(10, 8, 10, 8)
        outer.setSpacing(8)
        tabs = QTabWidget()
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
        appearance_layout.addWidget(QLabel('Görünüm ve başlangıç tercihleri'))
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
        preferences.addRow('Başlangıç iş akışı', self.settings_mode)
        self.settings_start_category = QComboBox()
        self.settings_start_category.addItem('Uygulamalar', 'applications')
        self.settings_start_category.addItem('Eklentiler', 'extensions')
        self.settings_start_category.setCurrentIndex(1 if self.config.get('default_start_category') == 'extensions' else 0)
        preferences.addRow('Başlangıç kategorisi', self.settings_start_category)
        self.settings_log_height = QComboBox()
        self.settings_log_height.addItem('Kompakt', 88)
        self.settings_log_height.addItem('Geniş', 200)
        self.settings_log_height.setCurrentIndex(1 if self.config.get('log_height') == 200 else 0)
        preferences.addRow('İşlem günlüğü', self.settings_log_height)
        self.settings_window_layout = QComboBox()
        self.settings_window_layout.addItem('Kompakt pencere (900 × 640)', 'compact')
        self.settings_window_layout.addItem('Geniş pencere (1280 × 850)', 'wide')
        self.settings_window_layout.setCurrentIndex(0 if self.config.get('window_layout', 'wide') == 'compact' else 1)
        preferences.addRow('Pencere düzeni', self.settings_window_layout)
        for combo in (self.settings_theme, self.settings_mode, self.settings_start_category, self.settings_log_height, self.settings_window_layout):
            combo.setMinimumHeight(34)
            combo.setMinimumWidth(160)
            combo.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
            combo.setView(QListView(combo))
        appearance_layout.addLayout(preferences)
        appearance_layout.addStretch(1)
        appearance_scroll = QScrollArea()
        appearance_scroll.setWidgetResizable(True)
        appearance_scroll.setFrameShape(QFrame.NoFrame)
        appearance_scroll.setWidget(appearance_page)
        tabs.addTab(appearance_scroll, 'Görünüm')

        publisher_page = QWidget()
        publisher_layout = QVBoxLayout(publisher_page)
        publisher_layout.setContentsMargins(12, 14, 12, 12)
        publisher_layout.setSpacing(10)
        publisher_layout.addWidget(QLabel('Geliştirici ve yayıncı profili'))
        self.settings_publisher_name = QLineEdit()
        self.settings_publisher_name.setObjectName('settingsPublisherName')
        self.settings_publisher_name.setMaxLength(80)
        self.settings_publisher_name.setPlaceholderText('Örn. mburakharput')
        publisher_layout.addWidget(QLabel('Windows yayıncısı · Seçili depo'))
        publisher_layout.addWidget(self.settings_publisher_name)
        publisher_buttons = QHBoxLayout()
        repo_button = QPushButton('Bu depo için kaydet')
        owner_button = QPushButton('Hesabımın tüm depolarında kullan')
        repo_button.clicked.connect(lambda: self._save_settings_publisher(False))
        owner_button.clicked.connect(lambda: self._save_settings_publisher(True))
        publisher_buttons.addWidget(repo_button)
        publisher_buttons.addWidget(owner_button)
        publisher_layout.addLayout(publisher_buttons)
        info = QLabel('Yayıncı bilgisi yalnızca onayla kaydedilir. AppId ve imza anahtarları değiştirilmez.')
        info.setWordWrap(True)
        publisher_layout.addWidget(info)
        publisher_layout.addStretch(1)
        tabs.addTab(publisher_page, 'Geliştirici Profili')

        tools_scroll = QScrollArea()
        tools_scroll.setWidgetResizable(True)
        tools_scroll.setFrameShape(QFrame.NoFrame)
        tools_body = QWidget()
        tools_layout = QVBoxLayout(tools_body)
        tools_layout.setContentsMargins(12, 14, 12, 12)
        tools_layout.setSpacing(10)
        tools_layout.addWidget(QLabel('Gerekli araçlar'))
        tools_intro = QLabel('Python, Git, Inno Setup ve diğer araçların durumunu kontrol edin.')
        tools_intro.setWordWrap(True)
        tools_layout.addWidget(tools_intro)
        tools_layout.addWidget(self.tools_button)
        tools_layout.addLayout(setup_row)
        self.tools_report = QPlainTextEdit()
        self.tools_report.setReadOnly(True)
        self.tools_report.setPlaceholderText('Araç kontrolü sonucu burada görünür.')
        tools_layout.addWidget(self.tools_report, 1)
        self.tools_tab = tools_scroll
        tools_scroll.setWidget(tools_body)
        tabs.addTab(tools_scroll, 'Gerekli Araçlar')

        # Kaydet alt çubukta sabit: araçlar sayfası kaydırılsa bile görünür.
        footer = QHBoxLayout()
        footer.addWidget(QLabel('Tercihler bu bilgisayarda saklanır.'))
        footer.addStretch(1)
        self.settings_back_button = QPushButton('← İş akışına dön')
        self.settings_back_button.setObjectName('secondaryButton')
        self.settings_back_button.setToolTip('Kaydedilmemiş değişiklikler varsa çıkmadan önce uyarır.')
        self.settings_back_button.clicked.connect(self._close_settings)
        footer.addWidget(self.settings_back_button)
        save = QPushButton('Ayarları kaydet')
        save.setObjectName('settingsSaveButton')
        save.clicked.connect(self._save_settings)
        footer.addWidget(save)
        outer.addLayout(footer)
        self.settings_page = page
        self.stage_stack.addWidget(page)
        self.stage_titles.append('Ayarlar')
        self.stage_hints.append('Görünüm, geliştirici profili ve gerekli araçları ayrı sekmelerden yönetin.')
        self.stage_panels.append((self.settings_button, page))

    def _open_settings(self):
        if self.thread is not None:
            QMessageBox.information(self, 'İşlem sürüyor', 'Ayarları değiştirmeden önce işlemin bitmesini bekleyin.')
            return
        self.settings_theme.setCurrentIndex(self.theme.currentIndex())
        self.settings_mode.setCurrentIndex(1 if self.config.get('default_execution_mode') == 'actions' else 0)
        self.settings_start_category.setCurrentIndex(1 if self.config.get('default_start_category') == 'extensions' else 0)
        self.settings_log_height.setCurrentIndex(1 if self.config.get('log_height') == 200 else 0)
        self.settings_window_layout.setCurrentIndex(0 if self.config.get('window_layout', 'wide') == 'compact' else 1)
        self._refresh_publisher_profile()
        self.settings_publisher_name.setText(self.publisher_name.text())
        self._settings_snapshot = self._settings_form_values()
        self._settings_return_stage = self.stage_stack.currentIndex()
        self._select_stage(self.stage_stack.indexOf(self.settings_page))
        self._mark_primary_navigation('settings')

    def _settings_form_values(self):
        return (
            self.settings_theme.currentIndex(),
            self.settings_mode.currentData(),
            self.settings_start_category.currentData(),
            self.settings_log_height.currentData(),
            self.settings_window_layout.currentData(),
            self.settings_publisher_name.text(),
        )

    def _close_settings(self):
        if self.stage_stack.currentWidget() is not self.settings_page:
            return
        if self._settings_form_values() != getattr(self, '_settings_snapshot', None):
            answer = QMessageBox.question(
                self, 'Kaydedilmemiş ayarlar',
                'Kaydedilmemiş değişiklikler var. Kaydetmeden iş akışına dönülsün mü?',
                QMessageBox.Yes | QMessageBox.No, QMessageBox.No,
            )
            if answer != QMessageBox.Yes:
                return
        return_stage = getattr(self, '_settings_return_stage', 0)
        if return_stage < 0 or return_stage >= len(self.stage_panels) or self.stage_panels[return_stage][1] is self.settings_page:
            return_stage = 0
        if self.usage_mode == 'automatic':
            self.stage_stack.setCurrentIndex(self.home_page_index)
            self.current_stage_title.setText('Paketleme Merkezi')
            self.current_stage_hint.setText('')
        else:
            self._select_stage(return_stage)

    def _open_required_tools_settings(self):
        """Hazırlık ekranından Ayarlar > Gerekli Araçlar sekmesine git."""
        self._open_settings()
        if self.stage_stack.currentWidget() is self.settings_page:
            self.settings_tabs.setCurrentWidget(self.tools_tab)

    def _save_settings_publisher(self, owner_wide=False):
        self.publisher_name.setText(self.settings_publisher_name.text())
        if owner_wide:
            self._save_owner_publisher_profile()
        else:
            self._save_publisher_profile()
        self.settings_publisher_name.setText(self.publisher_name.text())
        self._settings_snapshot = self._settings_form_values()

    def _save_settings(self):
        if self.thread is not None:
            QMessageBox.information(self, 'İşlem sürüyor', 'Ayarları değiştirmeden önce işlemin bitmesini bekleyin.')
            return
        self.config['theme'] = 'light' if self.settings_theme.currentIndex() else 'dark'
        self.config['default_execution_mode'] = self.settings_mode.currentData()
        self.config['default_start_category'] = self.settings_start_category.currentData()
        self.config['log_height'] = self.settings_log_height.currentData()
        self.config['window_layout'] = self.settings_window_layout.currentData()
        self._save_config()
        self._settings_snapshot = self._settings_form_values()
        self.theme.setCurrentIndex(self.settings_theme.currentIndex())
        self.log.setFixedHeight(self.settings_log_height.currentData())
        self.resize(*( (900, 640) if self.settings_window_layout.currentData() == 'compact' else (1280, 850) ))
        self.statusBar().showMessage('Ayarlar kaydedildi. Başlangıç iş akışı ve kategorisi sonraki açılışta uygulanır.')

    def _open_recovery(self):
        if self.thread is not None:
            QMessageBox.information(self, 'İşlem sürüyor', 'Önce işlemin bitmesini bekleyin.')
            return
        self._mark_primary_navigation('projects')
        self._return_stage = self.stage_stack.currentIndex() if self.stage_stack.currentIndex() != 7 else getattr(self, '_return_stage', 0)
        self._select_stage(7)

    def _close_recovery(self):
        self._select_stage(getattr(self, '_return_stage', 0))

    def saved_profile_ids(self):
        configured = self.config.get('saved_project_profiles', [])
        return {item for item in configured if isinstance(item, str)} if isinstance(configured, list) else set()

    def set_saved_profile(self, app, enabled):
        profiles = self.saved_profile_ids()
        if enabled:
            profiles.add(app)
        else:
            profiles.discard(app)
        self.config['saved_project_profiles'] = sorted(profiles)
        self._save_config()

    def _load_project_choices(self):
        global CATEGORIES, APPLICATIONS, REPOSITORIES, KINDS
        import catalog
        import build_recipes
        from github_sync import repositories
        from project_registry import load
        active = self.saved_profile_ids()
        CATEGORIES = {name: {title: slug for title, slug in items.items() if slug in active}
                      for name, items in catalog.CATEGORIES.items()}
        APPLICATIONS = {title: slug for items in CATEGORIES.values() for title, slug in items.items()}
        REPOSITORIES = repositories()
        KINDS = dict(build_recipes.KINDS)
        self.project_meta = {}
        for category, items in CATEGORIES.items():
            default_kind = 'extension' if category == 'Chrome / Edge Eklentileri' else 'windows'
            for project_name, project_id in items.items():
                self.project_meta[project_id] = {'name': project_name, 'kind': default_kind,
                                                'logo': str(LOGO) if project_id == SELF_APP else None}
        for p in load(ROOT / 'local-state' / 'projects.json'):
            if not p['enabled']:
                continue
            category = 'Chrome / Edge Eklentileri' if p['kind'] == 'extension' else 'Windows Uygulamaları'
            CATEGORIES[category][p['name']] = p['id']
            APPLICATIONS[p['name']] = p['id']
            KINDS[p['id']] = 'Chrome/Edge / özel proje' if p['kind'] == 'extension' else 'Windows / özel proje'
            self.project_meta[p['id']] = {'name': p['name'], 'kind': p['kind'], 'logo': p.get('logo')}

    def _require_application(self):
        if self.app_choice.currentText() in APPLICATIONS:
            return True
        QMessageBox.warning(
            self, 'Uygulama seçimi gerekli',
            'İşleme başlamadan önce üstteki listeden '
            + ('bir eklenti' if self.category_choice.currentText() == 'Chrome / Edge Eklentileri' else 'bir uygulama')
            + ' seçin.')
        self.app_choice.setFocus()
        return False

    def current_app(self):
        return APPLICATIONS[self.app_choice.currentText()]

    def _suggest_version(self):
        if not self._require_application():
            return
        # Use the worker process so a slow network response does not block Qt.
        app = APPLICATIONS[self.app_choice.currentText()]
        command = [sys.executable, '-c',
                   'from version_suggestion import suggest; print("VERSION_SUGGESTION=" + suggest(' + repr(app) + '))']
        self._launch(command, 'Son kararlı sürüm önerisi (sonuç işlem günlüğünde)')

    def _select_release_job(self):
        """Keep an explicitly validated job for this application for this GUI session."""
        from common_job_workspace import validate
        app = self.current_app()
        session = self._release_session
        if session['app'] == app and session['job']:
            try:
                validate(session['job'], app=app)
                return session['job']
            except (ValueError, OSError, KeyError):
                session.update(job=None, trusted_key=None)
        # Reuse the job selected in the project manager, if it belongs to this app.
        # Invalid/stale entries do not bypass the managed ownership check.
        if hasattr(self, 'recovery_panel') and hasattr(self.recovery_panel, 'job'):
            candidate = self.recovery_panel.job.text().strip()
            if candidate:
                from release_session_bridge import adopt_job
                try:
                    self._release_session = adopt_job(session, candidate, app)
                    self.release_notice.setText('Yönetilen yayın işi otomatik seçildi: ' + Path(candidate).name)
                    return self._release_session['job']
                except (ValueError, OSError, KeyError):
                    pass
        job = QFileDialog.getExistingDirectory(self, 'Yönetilen yayın işi seç: Jobs/job-... (Setup klasörü değil)', str(Path.home()))
        if not job:
            return None
        try:
            validate(job, app=app)
        except (ValueError, OSError, KeyError) as exc:
            QMessageBox.warning(self, 'Geçersiz yayın işi', str(exc) + '\n\nBu işlem yalnızca sahiplik kayıtları olan Jobs/job-... klasörlerini kabul eder; rundows/tekrar-002 paket çıktı klasörüdür.')
            return None
        session.update(app=app, job=job, trusted_key=None)
        self.release_notice.setText('Yayın işi seçildi: ' + Path(job).name + ' · ' + app +
                                    '. Her adımda sahiplik ve dosya kanıtları yeniden doğrulanır.')
        return job

    def _release_public_key(self):
        """Reuse the selected public key but never skip cryptographic verification."""
        session = self._release_session
        key = session['trusted_key']
        if key and Path(key).is_file():
            return key
        key, _ = QFileDialog.getOpenFileName(self, 'Güncelleyici tarafından güvenilen Ed25519 açık anahtarı', str(Path.home()), 'PEM (*.pem)')
        if key:
            session['trusted_key'] = key
        return key or None

    def _change_release_job(self):
        """Make changing the job explicit; prevent accidentally using another app's job."""
        self._release_session.update(app=None, job=None, trusted_key=None)
        self._select_release_job()

    def _prepare_full_draft(self):
        if not self._require_application():
            return
        """Generate, sign and verify a fresh GitHub draft, never publish it."""
        if self.source_mode != 'github':
            self._prepare_local_draft()
            return
        app = self.current_app()
        version = self.version.text().strip()
        if not version:
            QMessageBox.warning(self, 'Sürüm gerekli', 'Önce yayın sürümünü girin.')
            return
        try:
            from signing_manager import key_status
            from common_release_layout import layout
            if not key_status(SIGNING_SETTINGS, app):
                raise ValueError('Bu uygulamaya özel Ed25519 anahtarı tanıtılmadı')
            destination = layout(app, version)
        except (ValueError, OSError, KeyError) as exc:
            QMessageBox.warning(self, 'Güvenli taslak engellendi', str(exc))
            return
        trusted = self._release_public_key()
        if not trusted:
            return
        question = (f'{app} {version} için GitHub main kaynağı yeni iş klasörüne alınacak.\n'
                    'Testler çalışacak, Setup üretilecek ve Ed25519 imzası doğrulanacak.\n'
                    f'Taslak hedefi: {destination.release_repository} / {destination.tag}\n\n'
                    'Başarılıysa GERÇEK GitHub taslağı oluşturulacak ve dosyalar yüklenip doğrulanacak. '
                    'Taslak dosyaları erişilebilir olabilir. PR birleştirilmez; RESMÎ YAYIN YAPILMAZ.\n\n'
                    'Bütün bu işlemlere onay veriyor musunuz?')
        if QMessageBox.question(self, 'Test → İmzala → GitHub taslağı ONAYI', question,
                                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                                QMessageBox.StandardButton.No) != QMessageBox.StandardButton.Yes:
            return
        self._launch([sys.executable, str(ROOT / 'managed_full_draft_pipeline.py'),
                      '--app', app, '--version', version,
                      '--config', str(SIGNING_SETTINGS), '--trusted-key', trusted,
                      '--approve-draft'],
                     'GitHub main → Test → Setup → Ed25519 → taslak → uzak doğrulama')

    def _prepare_local_draft(self, build_only=False):
        if not self._require_application():
            return
        if self.source_mode != 'computer':
            self._set_source_mode('computer')
        app = self.current_app()
        args = self._local_source_argument(app)
        if args is None or '--local-entrypoint' not in args:
            if args is not None:
                QMessageBox.warning(self, 'Giriş dosyası gerekli', 'Yerel kaynak için projenin ana dosyasını seçin.')
            return
        version = self.version.text().strip()
        from common_release_layout import layout
        try:
            if app == SELF_APP and build_only:
                from pilotage_package import archive_name
                archive_name(version)
            else:
                destination = layout(app, version)
            if app not in VERIFIED_BUILD:
                raise ValueError('Bu proje için doğrulanmış derleme tarifi yok')
        except ValueError as exc:
            QMessageBox.warning(self, 'Yerel taslak engellendi', str(exc))
            return
        source = args[args.index('--local-source') + 1]
        entry = args[args.index('--local-entrypoint') + 1]
        if build_only:
            if QMessageBox.question(self, 'Yerel test ve paketleme onayı',
                    f'{self.app_choice.currentText()} {version}\nKaynak: {source}\n'
                    'Özgün dosyalar korunacak; ayrı kopyada testler ve derleme çalışacak. '
                    'GitHub üzerinde değişiklik yapılmaz. Devam edilsin mi?',
                    QMessageBox.Yes | QMessageBox.No, QMessageBox.No) != QMessageBox.Yes:
                return
            jobs_args = ['--jobs', str(Path(source).parent / 'Package-Pilotage-Yerel-Isler' / 'Jobs')] if app == SELF_APP else []
            self._launch([sys.executable, str(ROOT / 'local_delivery.py'), '--app', app,
                          '--version', version, '--source', source, '--entrypoint', entry,
                          '--build-only', '--authorized', *jobs_args],
                         'Yerel kaynak → test → doğrulanmış paket; GitHub yüklemesi yok',
                         workflow_stages=['Yerel kaynağı hazırla', 'Kaynakları doğrula', 'Testleri çalıştır', 'Yeni paketi oluştur'])
            return
        text = (f'{self.app_choice.currentText()} {version}\nKaynak: {source}\n'
                f'GitHub hedefi: {destination.release_repository}\n\n'
                'Özgün kaynak korunacak; ayrı kopyada testler çalışacak ve yeni paket derlenecek. '
                'Başarılıysa paket, dosya özeti ve test özeti GERÇEK GitHub aday taslağına yüklenecek. '
                'Taslak erişilebilir olabilir. Kaynak kodu ve .env dosyası bu işlemle yüklenmez.\n\n'
                'Bu imzasız TEST adayıdır; güncelleyici veya resmî yayın değildir. '
                'Son yayın ayrıca mevcut imza, bağımsız test ve açık onay kapılarından geçer. '
                'Yükleme başladıktan sonra uzak dosya doğrulaması tamamlanır. Devam edilsin mi?')
        if QMessageBox.question(self, 'Yerel paket → GitHub TASLAK onayı', text,
                QMessageBox.Yes | QMessageBox.No, QMessageBox.No) != QMessageBox.Yes:
            return
        self._launch([sys.executable, str(ROOT / 'local_delivery.py'), '--app', app,
                      '--version', version, '--source', source, '--entrypoint', entry, '--approve-draft'],
                     'Yerel kaynak → test → yeni paket → GitHub aday taslağı → uzak doğrulama',
                     workflow_stages=['Yerel kaynağı hazırla', 'Kaynakları doğrula', 'Testleri çalıştır',
                                      'Yeni paketi oluştur', 'GitHub taslağını yükle ve doğrula'])

    def _retry_local_draft(self):
        if not self._require_application():
            return
        job = self._select_release_job()
        if not job:
            return
        try:
            from common_job_workspace import validate, state
            from local_delivery import recheck_inputs
            from common_release_layout import layout
            path, owner = validate(job, self.current_app())
            recheck_inputs(path)
            if not all(state(path)['steps'].get(s) for s in ('source', 'test', 'build')):
                raise ValueError('Yerel test ve derleme kanıtları tamamlanmalı')
            destination = layout(owner['app'], owner['version'])
        except (OSError, ValueError, KeyError) as exc:
            QMessageBox.warning(self, 'Tekrar yükleme engellendi', str(exc))
            return
        if QMessageBox.question(self, 'Yalnız GitHub aday yüklemesini tekrar dene',
                f"{owner['app']} {owner['version']} · {path.name}\n"
                f'Hedef: {destination.release_repository}\n'
                'Kaynak ve paket yeniden doğrulanacak; derleme tekrarlanmayacak. '
                'Mevcut taslağın dosyaları farklıysa üzerine yazılmayacak. Resmî yayın yapılmaz. Devam edilsin mi?',
                QMessageBox.Yes | QMessageBox.No, QMessageBox.No) != QMessageBox.Yes:
            return
        self._launch([sys.executable, str(ROOT / 'local_delivery.py'), '--app', owner['app'],
                      '--version', owner['version'], '--job', str(path), '--approve-draft'],
                     'Yerel adayın GitHub yüklemesini yeniden dene ve uzak dosyaları doğrula')

    def _cleanup_local_candidate(self):
        if not self._require_application():
            return
        job = self._select_release_job()
        if not job:
            return
        try:
            from common_job_workspace import validate
            path, owner = validate(job, self.current_app())
        except (ValueError, OSError) as exc:
            QMessageBox.warning(self, 'Temizlik engellendi', str(exc))
            return
        if QMessageBox.question(self, 'Geçici kaynak kopyasını temizle',
                f'{path.name}\nGitHub aday dosyaları yeniden indirilip doğrulanacak. '
                'Yalnız bu işin kaynak kopyası temizlenecek. Özgün proje, paket ve kanıtlar korunacak. '
                'Aynı işi yeniden derlemek için kaynakları yeniden seçmek gerekir. Devam edilsin mi?',
                QMessageBox.Yes | QMessageBox.No, QMessageBox.No) != QMessageBox.Yes:
            return
        self._launch([sys.executable, str(ROOT / 'local_delivery.py'), '--app', owner['app'],
                      '--version', owner['version'], '--job', str(path), '--cleanup-source', '--authorized'],
                     'Uzak aday dosyalarını doğrula ve yalnız geçici kaynak kopyasını temizle')

    def _prepare_managed_candidate(self):
        if self.source_mode == 'computer':
            self._prepare_local_draft(build_only=True)
            return
        app = self.current_app()
        version = self.version.text().strip()
        if not version:
            QMessageBox.warning(self, 'Sürüm gerekli', 'Önce paketlenecek sürümü girin.')
            return
        question = (f'{app} {version} için GitHub kaynakları yeni bir yönetilen işe alınacak, '
                    'testler çalıştırılacak ve başarılıysa Windows paketi oluşturulacak.\n\n'
                    'Bu işlem GitHub PR birleştirme, Ed25519 imzalama veya yayın yapmaz. Devam edilsin mi?')
        if QMessageBox.question(self, 'Yönetilen paket hazırlığı', question,
                                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                                QMessageBox.StandardButton.No) != QMessageBox.StandardButton.Yes:
            return
        self._launch([sys.executable, str(ROOT / 'managed_candidate_pipeline.py'),
                      '--app', app, '--version', version, '--authorized'],
                     'GitHub kaynağı → Test → doğrulanmış Setup adayı')

    def _sign_managed_candidate(self):
        """Sign only the selected app's existing tested managed job with pinned trust."""
        job = self._select_release_job()
        if not job:
            return
        from common_job_workspace import validate, state
        try:
            path, owner = validate(job, app=self.current_app())
            steps = state(path)['steps']
            if not all(item in steps for item in ('source', 'test', 'build')):
                raise ValueError('İmzalama için kaynak, test ve derleme kanıtları gerekli')
            from signing_manager import key_status
            if not key_status(SIGNING_SETTINGS, owner['app']):
                raise ValueError('Bu uygulama için önceden tanıtılmış Ed25519 anahtarı bulunamadı')
        except (OSError, KeyError, ValueError) as exc:
            QMessageBox.warning(self, 'İmzalama engellendi', str(exc))
            return
        trusted = self._release_public_key()
        if not trusted:
            return
        answer = QMessageBox.question(
            self, 'Yönetilen aday imza onayı',
            f"{owner['app']} {owner['version']} için yalnızca doğrulanmış Setup, kayıtlı Ed25519 anahtarıyla imzalanacak.\n"
            'Bu Authenticode imzası veya GitHub yayını değildir. Devam edilsin mi?',
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No)
        if answer != QMessageBox.StandardButton.Yes:
            return
        self._launch([sys.executable, str(ROOT / 'managed_candidate_sign_cli.py'),
                      '--job', str(path), '--config', str(SIGNING_SETTINGS),
                      '--trusted-public-key', trusted, '--authorized'],
                     'Yönetilen Setup için Ed25519 imzalama ve bağımsız anahtar doğrulaması')

    def _sign_mizansen_bridge(self):
        """Sign a bridge candidate without changing the registered Mizansen key."""
        if self.current_app() != 'mizansen':
            QMessageBox.warning(self, 'Anahtar geçiş politikası gerekli',
                                'Bu proje için doğrulanmış eski açık anahtar politikası henüz kayıtlı değil. İmzalama engellendi.')
            return
        job = self._select_release_job()
        if not job:
            return
        from common_job_workspace import validate, state
        try:
            path, owner = validate(job, app='Mizansen')
            if not all(state(path)['steps'].get(x) for x in ('source', 'test', 'build')):
                raise ValueError('Önce GitHub kaynak, test ve derleme adımlarını tamamlayın')
            if not key_status(SIGNING_SETTINGS, 'Mizansen'):
                raise ValueError('Mizansen kalıcı yeni anahtarı kayıtlı değil')
        except (ValueError, OSError, KeyError, SigningError) as exc:
            QMessageBox.warning(self, 'Köprü imzası engellendi', str(exc))
            return
        old_key, _ = QFileDialog.getOpenFileName(
            self, 'Eski MediAsist/Mizansen Ed25519 özel anahtarını seç', str(Path.home()),
            'Ed25519 anahtar (*.key *.pem *.txt);;Tüm dosyalar (*)')
        if not old_key:
            return
        try:
            from bridge_sign_cli import LEGACY_PUBLIC_KEY_HEX
            from cryptography.hazmat.primitives import serialization
            info = inspect_key(old_key)
            raw = serialization.load_pem_public_key(info['public_pem']).public_bytes(
                serialization.Encoding.Raw, serialization.PublicFormat.Raw)
            if raw.hex() != LEGACY_PUBLIC_KEY_HEX:
                raise ValueError('Seçilen özel anahtar, mevcut kurulu Mizansen sürümlerinin güvendiği eski anahtar değil')
        except (ValueError, OSError, SigningError) as exc:
            QMessageBox.warning(self, 'Eski anahtar eşleşmedi', str(exc))
            return
        response = QMessageBox.question(
            self, 'Mizansen köprü imzası — ayrı onay',
            f"{owner['version']} sürümündeki TEST EDİLMİŞ Mizansen Setup ve manifesti eski güven anahtarıyla imzalanacak.\n\n"
            'Mizansen için kayıtlı YENİ özel anahtar değiştirilmez. GitHub taslağı veya resmî yayın oluşturulmaz.\n\n'
            'Bu işlemden sonra eski kurulu sürümde güncelleme doğrulaması gerekir. Devam edilsin mi?',
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No)
        if response != QMessageBox.StandardButton.Yes:
            return
        self._launch([sys.executable, str(ROOT / 'bridge_sign_cli.py'), '--job', str(path),
                      '--config', str(SIGNING_SETTINGS), '--legacy-private-key', old_key,
                      '--authorized'], 'Mizansen: eski güven anahtarıyla köprü manifest imzası')

    def _sign_and_prepare_draft(self):
        """Sign tested managed candidate, upload draft and verify remote bytes."""
        job = self._select_release_job()
        if not job:
            return
        try:
            from common_job_workspace import validate, state
            from signing_manager import key_status
            path, owner = validate(job, app=self.current_app())
            if not all(state(path)['steps'].get(name) for name in ('source', 'test', 'build')):
                raise ValueError('Kaynak, test ve derleme kanıtları eksik')
            if not key_status(SIGNING_SETTINGS, owner['app']):
                raise ValueError('Bu uygulama için kayıtlı Ed25519 anahtarı yok')
            from common_release_layout import layout
            destination = layout(owner['app'], owner['version'])
        except (ValueError, OSError, KeyError) as exc:
            QMessageBox.warning(self, 'Taslak hazırlığı engellendi', str(exc))
            return
        key = self._release_public_key()
        if not key:
            return
        target = f'{destination.release_repository} / {destination.tag}'
        question = (f'{owner["app"]} {owner["version"]} için imzalama yapılacak ve\n'
                    f'{target} hedefinde gerçek GitHub taslağı oluşturularak dosyalar yüklenecek.\n\n'
                    'Bu işlem herkese açık dosyalar içerebilir. GitHub PR birleştirilmez, '
                    'resmî Release yayımlanmaz. Devam edilsin mi?')
        if QMessageBox.question(self, 'İmzala ve GitHub taslağı oluştur', question,
                                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                                QMessageBox.StandardButton.No) != QMessageBox.StandardButton.Yes:
            return
        self._launch([sys.executable, str(ROOT / 'managed_draft_pipeline.py'),
                      '--job', str(path), '--app', owner['app'],
                      '--config', str(SIGNING_SETTINGS), '--trusted-key', key,
                      '--approve-draft'],
                     'Ed25519 imzala → GitHub taslağı → uzak dosyaları doğrula')

    def _inspect_release_job(self):
        job = self._select_release_job()
        if job:
            self._launch([sys.executable, str(ROOT / 'release_job_cli.py'), 'inspect', '--job', job,
                          '--app', self.current_app()], 'Yayın adayının yerel doğrulaması')

    def _create_release_draft(self):
        job = self._select_release_job()
        if not job:
            return
        key = self._release_public_key()
        if not key:
            return
        try:
            from common_release_job import release_plan
            from common_release_signature_review import review
            plan = release_plan(job)
            review(plan, key)
            from release_notes import suggest_from_git
            suggested_notes = suggest_from_git(Path(job) / 'source', plan['source_commit'])
        except (ValueError, OSError, KeyError) as exc:
            QMessageBox.warning(self, 'Taslak engellendi', str(exc))
            return
        notes, accepted = QInputDialog.getMultiLineText(
            self, 'Sürüm notlarını düzenle',
            'GitHub commit başlıklarından hazırlanan taslağı inceleyip düzenleyin:',
            suggested_notes)
        if not accepted:
            return
        if not notes.strip():
            QMessageBox.warning(self, 'Sürüm notları gerekli', 'Yayın taslağı için sürüm notları boş bırakılamaz.')
            return
        target = f"{plan['repository']} / {plan['tag']}"
        question = (f'{target} hedefinde taslak GitHub Release oluşturulacak ve doğrulanmış dosyalar yüklenecek.\n'
                    'Kaynak depoda yayın oluşturulmaz. Bu işlem herkese açık dosyalar içerebilir.\n\n'
                    'Taslak oluşturmayı ve dosya yüklemeyi onaylıyor musunuz?')
        if QMessageBox.question(self, 'GitHub taslak yayın onayı', question,
                                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                                QMessageBox.StandardButton.No) != QMessageBox.StandardButton.Yes:
            return
        self._launch([sys.executable, str(ROOT / 'release_job_cli.py'), 'draft', '--job', job,
                      '--app', self.current_app(), '--trusted-key', key, '--approve-draft',
                      '--notes', notes],
                     'GitHub taslak Release ve uzak dosya doğrulaması')

    def _verify_release_draft(self):
        job = self._select_release_job()
        if not job:
            return
        key = self._release_public_key()
        if key:
            self._launch([sys.executable, str(ROOT / 'release_job_cli.py'), 'verify-draft', '--job', job,
                          '--app', self.current_app(), '--trusted-key', key],
                         'GitHub taslak dosyalarının uzak bütünlük kontrolü')

    def _publish_release_job(self):
        job = self._select_release_job()
        if not job:
            return
        key = self._release_public_key()
        if not key:
            return
        evidence, _ = QFileDialog.getOpenFileName(self, 'Bağımsız Windows kurulum ve yükseltme test kanıtı', str(Path.home()), 'JSON (*.json)')
        if not evidence:
            return
        signature, _ = QFileDialog.getOpenFileName(self, 'Test kanıtının imzası', str(Path(evidence).parent), 'İmzalar (*.sig)')
        if not signature:
            return
        test_key, _ = QFileDialog.getOpenFileName(self, 'Bağımsız test imzacısının açık anahtarı', str(Path.home()), 'PEM (*.pem)')
        if not test_key:
            return
        try:
            from common_job_workspace import state
            from common_release_final import approval_text
            saved = state(job)['steps'].get('draft')
            if not saved:
                raise ValueError('İmzalı ve doğrulanmış taslak kaydı bulunamadı')
            exact_approval = approval_text(saved['plan'])
        except (ValueError, OSError, KeyError) as exc:
            QMessageBox.warning(self, 'Yayın engellendi', str(exc))
            return
        typed, ok = QInputDialog.getText(self, 'Resmî yayın onayı',
            'Bu işlem gerçek GitHub Release yayımlar. Onay için tam metni girin:\n' + exact_approval)
        if not ok or typed != exact_approval:
            QMessageBox.information(self, 'Yayın iptal edildi', 'Tam yayın onayı girilmedi; yayın yapılmadı.')
            return
        self._launch([sys.executable, str(ROOT / 'release_job_cli.py'), 'publish', '--job', job,
            '--app', self.current_app(), '--trusted-key', key, '--test-evidence', evidence,
            '--test-signature', signature, '--trusted-test-key', test_key, '--approval', typed],
            'Bağımsız imzalı test kanıtlarıyla GitHub Release yayını')

    def _notice_layout(self):
        notice = QVBoxLayout()
        notice.addWidget(self.release_notice)
        self.release_change_job_button = QPushButton('Yayın işini veya açık anahtarı değiştir…')
        self.release_change_job_button.setObjectName('secondaryButton')
        self.release_change_job_button.setMaximumWidth(320)
        self.release_change_job_button.clicked.connect(self._change_release_job)
        row = QHBoxLayout()
        row.addWidget(self.release_change_job_button)
        row.addStretch(1)
        notice.addLayout(row)
        return notice

    def _set_source_mode(self, mode):
        if self.thread is not None:
            return
        if mode == 'github' and APPLICATIONS.get(self.app_choice.currentText()) == SELF_APP:
            return
        if mode not in ('github', 'computer'):
            raise ValueError('Bilinmeyen kaynak türü')
        self.source_mode = mode
        if mode == 'computer' and self.execution_mode == 'actions':
            self.execution_mode = 'local'
        self._update_category_workflow()
        from visual_identity import apply as apply_identity
        apply_identity(self)

    def _set_local_self_version(self, folder):
        try:
            self.version.setText((folder / 'VERSION.txt').read_text(encoding='utf-8').strip())
        except (OSError, ValueError):
            self.version.clear()

    def _choose_local_source(self):
        if self.thread is not None:
            return
        app = APPLICATIONS.get(self.app_choice.currentText())
        selected, _ = QFileDialog.getOpenFileName(
            self, 'Projenin ana dosyasını seç', str(Path.home()),
            'Proje arşivleri ve giriş dosyaları (*.zip *.rar *.7z *.tar *.gz *.tgz *.bz2 *.xz *.py *.json *.js *.mjs *.cjs *.ts *.tsx *.cs *.csproj *.vcxproj *.sln *.slnx *.slnf *.xml *.gradle *.kts *.java *.html *.cpp *.c *.h *.toml CMakeLists.txt CMakePresets.json Makefile);;Tüm dosyalar (*)')
        if not selected:
            return
        try:
            entry = Path(selected).absolute()
            from archive_source import is_source_archive
            archive = is_source_archive(entry)
            path = entry.parent if archive else project_root_for_entry(entry)
        except (OSError, ValueError) as exc:
            QMessageBox.warning(self, 'Yerel kaynak', f'Seçilen dosya kullanılamıyor: {exc}')
            return
        self._local_source_folders[app] = str(entry if archive else path)
        self._local_source_entries[app] = str(entry)
        if app == SELF_APP and not archive:
            self._set_local_self_version(path)
        self._update_category_workflow()

    def _local_source_argument(self, app):
        if self.source_mode != 'computer':
            return []
        selected = self._local_source_folders.get(app, '')
        if not selected or not Path(selected).is_dir():
            QMessageBox.warning(self, 'Yerel kaynak gerekli', 'Önce Yerel kaynak seçeneğinden proje dosyasını seçin.')
            return None
        entrypoint = self._local_source_entries.get(app)
        if entrypoint and Path(entrypoint).is_file():
            return ['--local-source', selected, '--local-entrypoint', entrypoint]
        if self.usage_mode == 'automatic':
            QMessageBox.warning(self, 'Yerel kaynak gerekli', 'Otomatik Mod için proje giriş dosyasını seçin.')
            return None
        return ['--local-source', selected]

    def _set_execution_mode(self, mode):
        if self.thread is not None:
            return
        if mode not in ('local', 'actions'):
            raise ValueError('Bilinmeyen iş akışı modu')
        if mode == 'actions' and self.source_mode == 'computer':
            QMessageBox.information(self, 'GitHub Actions', 'Yerel kaynak GitHub deposuna aktarılmadan Actions üzerinde derlenemez. Önce GitHub kaynağını seçin.')
            self._update_category_workflow()
            return
        self.execution_mode = mode
        if hasattr(self, 'recovery_panel'):
            self.recovery_panel.apply_execution_mode(mode)
        self.local_mode_button.setChecked(mode == 'local')
        self.actions_mode_button.setChecked(mode == 'actions')
        self._update_category_workflow()

    def _workflow_stage_labels(self, extension):
        if extension:
            return {
                0: 'Hazırlık',
                1: 'GitHub kaynak ve sürüm',
                3: 'Eklenti ZIP oluşturma',
                4: 'Yerel ZIP ve manifest doğrulama',
                6: 'Mağaza yükleme hazırlığı',
            }
        if self.execution_mode == 'actions':
            return {
                0: 'Hazırlık',
                1: 'GitHub kaynak ve sürüm',
                2: 'GitHub Actions / Runner',
                4: 'Artifact ve test kanıtı',
                5: 'Güvenli imzalama',
                6: 'GitHub Release hazırlığı',
            }
        return {
            0: 'Hazırlık',
            1: 'GitHub kaynak ve sürüm',
            3: 'Yerel EXE / Setup derleme ve test',
            4: 'Paket ve derleme kanıtı',
            5: 'Güvenli imzalama',
            6: 'GitHub Release hazırlığı',
        }

    def _install_precheck_panel(self):
        """Dört okunaklı durum kartı; yalnızca ön kontrol bilgisi gösterir."""
        page = self.stage_stack.widget(0)
        panel = page.widget()
        content = panel.layout()
        heading = QLabel('Paketleme Ön Kontrolü')
        heading.setObjectName('pageTitle')
        content.insertWidget(0, heading)
        description = QLabel('Seçili uygulamanın hazırlık durumunu inceleyin. Bu kontrol paket oluşturmaz, kurulum veya yayın başlatmaz.')
        description.setWordWrap(True)
        content.insertWidget(1, description)
        self.precheck_labels = {}
        self.precheck_badges = {}
        self.precheck_icons = {}
        self.precheck_rows = {}
        checks = (
            ('tools', 'Gerekli araçlar', '⚙'),
            ('github', 'GitHub bağlantısı', '⌘'),
            ('signing', 'İmza anahtarı', '◇'),
            ('config', 'Paketleme ayarları', '▣'),
        )
        cards = QWidget()
        cards.setObjectName('precheckCards')
        card_layout = QVBoxLayout(cards)
        card_layout.setContentsMargins(0, 4, 0, 4)
        card_layout.setSpacing(5)
        for key, title, symbol in checks:
            card = QFrame()
            card.setObjectName('precheckCard')
            card.setStyleSheet('QFrame#precheckCard { border: 1px solid palette(mid); border-radius: 9px; }')
            row = QHBoxLayout(card)
            row.setContentsMargins(9, 6, 9, 6)
            row.setSpacing(8)
            icon = QLabel(symbol)
            icon.setObjectName('precheckIcon_' + key)
            icon.setAlignment(Qt.AlignCenter)
            icon.setFixedSize(27, 27)
            icon.setStyleSheet('font-size: 17px; font-weight: bold;')
            row.addWidget(icon)
            text_column = QVBoxLayout()
            text_column.setSpacing(3)
            title_label = QLabel(title)
            title_label.setObjectName('precheckTitle_' + key)
            title_label.setStyleSheet('font-weight: 600; font-size: 13px;')
            text_column.addWidget(title_label)
            detail = QLabel('Henüz kontrol edilmedi.')
            detail.setObjectName('precheck_' + key)
            detail.setWordWrap(True)
            text_column.addWidget(detail)
            row.addLayout(text_column, 1)
            badge = QLabel('Kontrol gerekli')
            badge.setObjectName('precheckBadge_' + key)
            badge.setAlignment(Qt.AlignCenter)
            badge.setMinimumWidth(92)
            badge.setSizePolicy(QSizePolicy.Fixed, QSizePolicy.Preferred)
            row.addWidget(badge)
            card_layout.addWidget(card)
            self.precheck_labels[key] = detail
            self.precheck_badges[key] = badge
            self.precheck_icons[key] = icon
            self.precheck_rows[key] = card
        content.insertWidget(2, cards)
        cards.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Maximum)
        actions = QHBoxLayout()
        actions.addStretch(1)
        refresh = QPushButton('Ön kontrolleri yenile')
        refresh.setObjectName('precheckRefresh')
        refresh.setMinimumWidth(0)
        refresh.setMaximumWidth(190)
        refresh.clicked.connect(self._refresh_prechecks)
        settings = QPushButton('Gerekli araçlar ve ayarlar')
        settings.setMinimumWidth(0)
        settings.setMaximumWidth(220)
        settings.clicked.connect(self._open_required_tools_settings)
        actions.addWidget(refresh)
        actions.addWidget(settings)
        content.insertLayout(3, actions)

    def _set_precheck(self, key, detail, state):
        """Durum açıklaması ve etiketi aynı doğrulanmış veriye dayanır."""
        self.precheck_labels[key].setText(detail)
        badge = self.precheck_badges[key]
        badge.setText(state)
        colors = {
            'Eksik': ('#7d2733', '#ffdddd'),
            'Bağlı': ('#176047', '#d7fae8'),
            'Hazır': ('#176047', '#d7fae8'),
            'Kısmi': ('#6c4b0f', '#fff0bd'),
            'Kontrol gerekli': ('#344863', '#e8f0ff'),
            'Uygulanmaz': ('#414954', '#f0f1f3'),
        }
        background, foreground = colors.get(state, colors['Kontrol gerekli'])
        badge.setStyleSheet('QLabel { background-color: %s; color: %s; padding: 4px 6px; border-radius: 7px; font-size: 11px; font-weight: 600; }' % (background, foreground))

    def _refresh_prechecks(self):
        """No network calls on GUI thread; external GitHub check remains explicit."""
        if not hasattr(self, 'precheck_labels'):
            return
        app = APPLICATIONS.get(self.app_choice.currentText())
        extension = self.category_choice.currentText() == 'Chrome / Edge Eklentileri'
        actions_mode = self.execution_mode == 'actions' and not extension
        status = check_tools()
        required = ['git'] if self.source_mode == 'github' else []
        if actions_mode:
            required.append('gh')
        elif not extension:
            required.extend(['python', 'iscc'])
        available = [status[key]['name'] for key in required if status[key]['installed']]
        missing = [status[key]['name'] for key in required if not status[key]['installed']]
        detail = []
        if available:
            detail.append('Hazır: ' + ', '.join(available))
        if missing:
            detail.append('Eksik: ' + ', '.join(missing))
        self._set_precheck('tools', ' · '.join(detail) or 'Bu iş akışında ek araç gerekmiyor.',
                           'Eksik' if missing else 'Hazır' if available else 'Uygulanmaz')
        github_info = getattr(self, '_last_github_connection', None)
        if github_info is None:
            github_detail = 'GitHub bağlantısı: Kontrol edilmedi. Kaynak / Sürüm ekranından “Bağlantıyı Kontrol Et” ile doğrulayın.'
            github_state = 'Kontrol gerekli'
        elif github_info.get('connected'):
            github_detail = 'GitHub bağlantısı doğrulandı. Hesap: ' + str(github_info.get('account') or 'GitHub')
            github_state = 'Bağlı'
        else:
            github_detail = 'GitHub bağlantısı doğrulanamadı. Üstteki “Kontrol et / Yenile” düğmesinden tekrar deneyin.'
            github_state = 'Bağlı değil'
        self._set_precheck('github', github_detail, github_state)
        if not app:
            for key in ('signing', 'config'):
                self._set_precheck(key, 'Bu kontrol için bir uygulama veya eklenti seçin.', 'Kontrol gerekli')
            return
        if extension:
            signing = 'Mağaza ZIP hazırlığı için bu kontrol uygulanmaz.'
            signing_state = 'Uygulanmaz'
        else:
            try:
                record = key_status(SIGNING_SETTINGS, app)
                signing = ('Anahtar kayıtlı; içeriği henüz doğrulanmadı.' if record else
                           'Seçili uygulama için anahtar tanıtılmadı; imzalama aşamasında gerekebilir.')
                signing_state = 'Kısmi' if record else 'Eksik'
            except (SigningError, OSError, ValueError) as exc:
                signing = 'İmza anahtarı kontrol edilemedi (' + type(exc).__name__ + ').'
                signing_state = 'Kontrol gerekli'
        self._set_precheck('signing', signing, signing_state)
        repo = self.source.text().strip()
        version = self.version.text().strip()
        if repo and '/' in repo:
            summary = f'Depo {repo} · ' + (
                f'Beklenen sürüm {version}' if version else 'Beklenen sürüm girilmedi (isteğe bağlı)')
            summary += ' · Derleme tarifi ayrıca doğrulanmalıdır.'
            config_state = 'Kısmi'
        else:
            summary = 'Geçerli kaynak depo seçilmedi.'
            config_state = 'Eksik'
        self._set_precheck('config', summary, config_state)

    @staticmethod
    def _source_section_title(title):
        label = QLabel(title)
        label.setObjectName('sectionEyebrow')
        return label

    def _add_stage(self, layout, title, controls, *, extra=None, expanded=False, note=None):
        """Her aşamayı sol menüden seçilen tek bir çalışma sayfasında göster."""
        stage_index = len(self.stage_panels)
        short_names = {
            'Hazırlık ve gerekli araçlar': 'Hazırlık',
            'Kaynak kodu ve sürüm kontrolü': 'Kaynak kodu ve sürüm',
            'GitHub Runner kurulumu': 'GitHub Runner',
            'Derleme ve test paketleme': 'Derleme ve test',
            'Artifact ve test kanıtlarını doğrulama': 'Paket ve kanıt kontrolü',
            'İmza anahtarları ve güvenli imzalama': 'Güvenli imzalama',
            'Yayın öncesi son kontrol': 'Yayın öncesi kontrol',
        }
        step, full_name = title.split('·', 1)
        header = QPushButton(f'{step.strip()}  ·  {short_names.get(full_name.strip(), full_name.strip())}')
        self.stage_titles.append(full_name.strip())
        header.setObjectName('stageHeader')
        header.setCheckable(True)
        header.setChecked(expanded)
        header.setMinimumHeight(36)
        header.setMinimumWidth(header.sizeHint().width())
        header.setToolTip(title)
        header.setSizePolicy(QSizePolicy.Minimum, QSizePolicy.Fixed)
        layout.addWidget(header)

        panel = QWidget()
        panel.setObjectName('stageContent')
        content = QVBoxLayout(panel)
        content.setContentsMargins(6, 12, 10, 12)
        content.setSpacing(12)
        guidance = {
            0: 'Önce gerekli araçları kontrol edin. Bu aşama paket oluşturmaz.',
            1: 'Önce GitHub kaynaklarını alın; ardından sürüm ve kaynak kontrolünü çalıştırın.',
            2: 'Runner araçları GitHub Actions içindir. Yerel derleme için bu aşama gerekmez.',
            3: 'Tek Tık işlemi kaynak kontrolü ve test derlemesi içindir; resmî yayın değildir.',
            4: 'Önce incelenecek paketi seçin, ardından doğrulama ve kanıt kontrollerini çalıştırın.',
            5: 'Önce mevcut imza anahtarını kaydedin veya doğrulayın. Yeni anahtar üretimi eskisini değiştirmemelidir.',
            6: 'Yayın öncesi son güvenlik kontrolünü tamamlayın; test çıktıları tek başına yayın izni vermez.',
        }
        hint = guidance.get(stage_index, 'İlgili işlemler bu sayfada listelenir.')
        self.stage_hints.append(hint)
        if extra is not None:
            content.addLayout(extra)
        if controls:
            if stage_index == 1 and len(controls) == 2:
                # Kaynak / Sürüm: two everyday actions need no disclosure panel.
                # Reuse the responsive reflow logic for narrow windows.
                actions_title = QLabel('KAYNAK İŞLEMLERİ')
                actions_title.setObjectName('sectionEyebrow')
                content.addWidget(actions_title)
                source_actions_grid = QGridLayout()
                source_actions_grid.setHorizontalSpacing(10)
                source_actions_grid.setVerticalSpacing(8)
                source_actions_grid.setColumnStretch(0, 1)
                source_actions_grid.setColumnStretch(1, 1)
                for position, action in enumerate(controls):
                    action.setObjectName('actionButton' if position == 0 else 'secondaryButton')
                    action.setMinimumHeight(42)
                    action.setMinimumWidth(0)
                    action.setMaximumWidth(16777215)
                    action.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
                    action.setToolTip(action.text())
                    source_actions_grid.addWidget(action, 0, position)
                self._responsive_grids.append((source_actions_grid, list(controls)))
                content.addLayout(source_actions_grid)
            elif len(controls) >= 6:
                # Long tool pages remain navigable without scrolling through every action.
                search = QLineEdit(panel)
                search.setObjectName('stageActionSearch')
                search.setClearButtonEnabled(True)
                search.setPlaceholderText('Bu aşamadaki işlemleri ara…')
                search.setToolTip('Yalnızca bu sayfadaki işlem düğmelerini filtreler')
                content.addWidget(search)
                count = QLabel(f'{len(controls)} işlem mevcut')
                count.setObjectName('subtitle')
                content.addWidget(count)
                # The counter must be based on actions enabled for the selected mode.
                self._stage_tool_groups[stage_index] = {'actions': tuple(controls), 'count': count, 'search': search}
                search.textChanged.connect(lambda _value, stage=stage_index:
                    self._refresh_stage_tool_group(stage))
            if stage_index != 1 or len(controls) != 2:
                # The main action stays visible above the tools rather than becoming
                # one cell in a very long, hard-to-scan button grid.
                primary = controls[0]
                primary_heading = QLabel('İLK ADIM' if stage_index in (1, 4, 5) else 'ÖNERİLEN İŞLEM')
                primary_heading.setObjectName('sectionEyebrow')
                content.addWidget(primary_heading)
                primary.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
                primary.setMaximumWidth(560)
                primary.setMinimumHeight(48)
                primary.setMinimumWidth(0)
                primary.setToolTip(primary.text())
                primary.setObjectName('actionButton')
                content.addWidget(primary)
                if len(controls) > 1:
                    # Long tool collections stay collapsed until needed.  Search opens
                    # the group so matching results remain visible.
                    secondary_toggle = QPushButton(panel)
                    secondary_toggle.setObjectName('secondaryActionsToggle')
                    secondary_toggle.setProperty('secondaryCount', len(controls) - 1)
                    secondary_toggle.setProperty('disclosureBase', 'Diğer işlemler')
                    secondary_toggle.setProperty('disclosureShow', f'Diğer işlemleri göster ({len(controls) - 1})')
                    secondary_toggle.setProperty('disclosureHide', f'Diğer işlemleri gizle ({len(controls) - 1})')
                    secondary_toggle.setText(f'＋ Diğer işlemleri göster ({len(controls) - 1})')
                    secondary_toggle.setMinimumHeight(38)
                    secondary_toggle.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
                    secondary_toggle.setMaximumWidth(300)
                    secondary_toggle.setCheckable(True)
                    secondary_toggle.setChecked(len(controls) < 6)
                    if secondary_toggle.isChecked():
                        secondary_toggle.setText(f'－ Diğer işlemleri gizle ({len(controls) - 1})')
                    secondary_toggle.setToolTip('Diğer işlem düğmelerini göster veya gizle')
                    content.addWidget(secondary_toggle)
                    secondary_panel = QWidget(panel)
                    secondary_panel.setObjectName('secondaryActionsPanel')
                    secondary_panel.setVisible(secondary_toggle.isChecked())
                    secondary_layout = QVBoxLayout(secondary_panel)
                    secondary_layout.setContentsMargins(0, 4, 0, 0)
                    secondary_layout.setSpacing(8)
                    secondary_heading = QLabel('DİĞER İŞLEMLER')
                    secondary_heading.setObjectName('sectionEyebrow')
                    secondary_layout.addWidget(secondary_heading)
                    grid = QGridLayout()
                    grid.setHorizontalSpacing(12)
                    grid.setVerticalSpacing(10)
                    secondary_controls = list(controls[1:])
                    for index, button in enumerate(secondary_controls):
                        button.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
                        button.setToolTip(button.text())
                        button.setMinimumHeight(44)
                        button.setMinimumWidth(0)
                        button.setObjectName('secondaryButton')
                        grid.addWidget(button, index // 2, index % 2)
                    self._responsive_grids.append((grid, secondary_controls))
                    secondary_layout.addLayout(grid)
                    content.addWidget(secondary_panel)
                    secondary_toggle.toggled.connect(lambda checked, pane=secondary_panel, toggle=secondary_toggle:
                        self._toggle_secondary_actions(checked, pane, toggle))
                    if stage_index in self._stage_tool_groups:
                        self._stage_tool_groups[stage_index].update(toggle=secondary_toggle, pane=secondary_panel, heading=primary_heading)
                    if len(controls) >= 6:
                        search.textChanged.connect(lambda query, toggle=secondary_toggle:
                            toggle.setChecked(True) if query.strip() and toggle.isVisible() else None)
        if note:
            message = QLabel(note)
            message.setObjectName('subtitle')
            message.setWordWrap(True)
            content.addWidget(message)
        content.addStretch(1)
        stage_scroll = QScrollArea()
        stage_scroll.setObjectName('stagePageScroll')
        stage_scroll.setWidgetResizable(True)
        stage_scroll.setFrameShape(QFrame.NoFrame)
        stage_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        stage_scroll.setWidget(panel)
        stage_scroll.viewport().setMinimumWidth(0)
        stage_scroll.setWidgetResizable(True)
        self.stage_stack.addWidget(stage_scroll)
        header.clicked.connect(lambda _=False, i=stage_index: self._select_stage(i))
        self.stage_panels.append((header, panel))

    @staticmethod
    def _toggle_secondary_actions(checked, pane, toggle):
        """Expand/collapse secondary tools without disconnecting their actions."""
        pane.setVisible(checked)
        show_text = toggle.property('disclosureShow')
        hide_text = toggle.property('disclosureHide')
        if show_text and hide_text:
            toggle.setText(f'－ {hide_text}' if checked else f'＋ {show_text}')
        elif toggle.objectName() == 'secondaryActionsToggle':
            total = toggle.property('secondaryCount') or 0
            toggle.setText(f'－ Diğer işlemleri gizle ({total})' if checked
                           else f'＋ Diğer işlemleri göster ({total})')
        elif hasattr(toggle, 'setArrowType'):
            toggle.setArrowType(Qt.DownArrow if checked else Qt.RightArrow)

    def _refresh_stage_tool_group(self, stage):
        """Show and count only tools belonging to the active execution mode.

        The Actions-only tools must never be resurrected by the search box,
        and a one-action local page must not advertise 15 invisible actions.
        """
        info = self._stage_tool_groups.get(stage)
        if not info:
            return
        query = ' '.join(info['search'].text().casefold().split())
        available = [button for button in info['actions'] if button.property('modeAvailable') is not False]
        matching = [button for button in available if query in ' '.join(button.text().casefold().split())]
        for button in info['actions']:
            button.setVisible(button in matching)
        count = info['count']
        count.setText(f'{len(matching)} / {len(available)} işlem gösteriliyor' if query
                      else f'{len(available)} işlem mevcut')
        toggle = info.get('toggle')
        if toggle is not None:
            secondary = [button for button in matching if button is not info['actions'][0]]
            has_secondary = bool(secondary)
            primary_available = info['actions'][0] in matching
            toggle.setVisible(has_secondary and primary_available)
            info['pane'].setVisible(has_secondary and (not primary_available or toggle.isChecked()))
            toggle.setProperty('secondaryCount', len(secondary))
            toggle.setProperty('disclosureShow', f'Diğer işlemleri göster ({len(secondary)})')
            toggle.setProperty('disclosureHide', f'Diğer işlemleri gizle ({len(secondary)})')
            if has_secondary and primary_available:
                self._toggle_secondary_actions(toggle.isChecked(), info['pane'], toggle)
        if 'heading' in info:
            info['heading'].setVisible(bool(matching) and info['actions'][0] in matching)

    @staticmethod
    def _filter_stage_actions(query, actions, count_label):
        """Filter long tool lists without changing execution wiring or deleting actions."""
        normalized = ' '.join(query.casefold().split())
        visible = 0
        for button in actions:
            matches = normalized in ' '.join(button.text().casefold().split())
            button.setVisible(matches)
            visible += bool(matches)
        count_label.setText(f'{visible} / {len(actions)} işlem gösteriliyor' if normalized
                            else f'{len(actions)} işlem mevcut')

    def _copy_log(self):
        self._flush_detailed_log()
        # Always copy the complete raw operation log, even while the compact view
        # only displays two status rows and the technical text widget is hidden.
        complete_log = getattr(self, 'operation_log_lines', ())
        contents = '\n'.join(str(line) for line in complete_log) if complete_log else self.log.toPlainText()
        if not contents:
            self.statusBar().showMessage('Kopyalanacak günlük kaydı yok.', 4000)
            return
        QApplication.clipboard().setText(contents)
        self.statusBar().showMessage('İşlem günlüğü panoya kopyalandı.', 4000)

    def _clear_log(self):
        # Log view only: never delete build artifacts or evidence files.
        self._summary_log_lines.clear()
        self._pending_log_lines.clear()
        self.log.clear()
        self.statusBar().showMessage('Ekrandaki günlük temizlendi.', 4000)

    def _toggle_log_height(self):
        """Toggle the embedded technical log without opening a dialog (Ctrl+L)."""
        self._set_detail_log_visible(not self.log_detail_visible)

    def _reflow_action_buttons(self):
        """Use one column when the stage viewport cannot fit two usable actions."""
        if not hasattr(self, 'stage_stack'):
            return
        available = self.stage_stack.width() - 60
        columns = 1 if available < 455 else 2
        if getattr(self, '_action_columns', None) == columns:
            return
        self._action_columns = columns
        for grid, buttons in self._responsive_grids:
            for button in buttons:
                grid.removeWidget(button)
            for index, button in enumerate(buttons):
                grid.addWidget(button, index // columns, index % columns)

    def _reflow_automatic_cards(self):
        if not hasattr(self, 'automatic_action_layout') or not hasattr(self, 'home_page'):
            return
        width = max(self.home_page.viewport().width(), self.stage_stack.width() - 48)
        columns = 1 if width < 620 else 2
        from PySide6.QtGui import QFontMetrics
        available = max(120, (width - 56) // columns - 62)
        for button in self.automatic_action_cards.values():
            metrics = QFontMetrics(button.font())
            hint = metrics.elidedText(button.property('cardHint') or '', Qt.ElideRight, available)
            button.setText((button.property('cardTitle') or '') + '\n' + hint)
        if getattr(self, '_automatic_action_columns', None) == columns:
            return
        self._automatic_action_columns = columns
        for button in self.automatic_action_cards.values():
            self.automatic_action_layout.removeWidget(button)
        for index, button in enumerate(self.automatic_action_cards.values()):
            self.automatic_action_layout.addWidget(button, index // columns, index % columns)
        self.automatic_action_layout.activate()
        self.automatic_action_grid.updateGeometry()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._update_primary_navigation_layout()
        self._reflow_action_buttons()
        self._reflow_automatic_cards()
        self._reflow_workflow_steps()

    def _select_stage(self, index):
        self.stage_stack.setCurrentIndex(index)
        current_page = self.stage_stack.currentWidget()
        if isinstance(current_page, QScrollArea):
            current_page.verticalScrollBar().setValue(0)
        for position, (button, _) in enumerate(self.stage_panels):
            button.setChecked(position == index)
        if index < 7:
            self.nav_scroll.ensureWidgetVisible(self.stage_panels[index][0])
        self.current_stage_title.setText(self.stage_titles[index])
        self.current_stage_hint.setText(self.stage_hints[index])
        if index == 1 and self.source_mode == 'computer':
            self.current_stage_hint.setText('Yerel projenin ana dosyasını seçin. Kaynak kopyası, test, paketleme ve GitHub yüklemesi ayrı doğrulanır; özgün dosyalar korunur.')

    def _load_config(self):
        try:
            data = json.loads(CONFIG_PATH.read_text(encoding='utf-8'))
            return data if isinstance(data, dict) else {}
        except (OSError, ValueError):
            return {}

    def _save_config(self):
        try:
            from recovery_storage import write
            write(CONFIG_PATH, self.config)
        except OSError as exc:
            self.log.appendPlainText(f'Ayar kaydedilemedi: {exc}')

    def _changed_category(self, category):
        if self.thread is not None:
            return
        self.app_choice_label.setText('Eklenti' if category == 'Chrome / Edge Eklentileri' else 'Uygulama')
        self.app_choice.blockSignals(True)
        self.app_choice.clear()
        self.app_choice.addItem('Eklenti seç...' if category == 'Chrome / Edge Eklentileri' else 'Uygulama seç...')
        self.app_choice.setIconSize(QSize(18, 18))
        default_kind = 'extension' if category == 'Chrome / Edge Eklentileri' else 'windows'
        for project_name, project_id in CATEGORIES.get(category, {}).items():
            meta = self.project_meta.get(project_id, {'kind': default_kind, 'logo': None})
            icon = make_app_icon(project_name, project_id, kind=meta.get('kind', default_kind), logo_path=meta.get('logo'))
            self.app_choice.addItem(icon, project_name)
        self.app_choice.blockSignals(False)
        self.app_choice.setCurrentIndex(0)
        self._release_session.update(app=None, job=None, trusted_key=None)
        self.source.clear()
        self.version.clear()
        self._refresh_automatic_home()
        self._update_category_workflow()

    def _changed_app(self, name):
        if self.thread is not None:
            return
        if name not in APPLICATIONS:
            self._refresh_automatic_home()
            return
        # Never carry a different application's release job or signing trust over.
        if self._release_session.get('app') != APPLICATIONS[name]:
            self._release_session.update(app=None, job=None, trusted_key=None)
        app = APPLICATIONS[name]
        self.source.setText(REPOSITORIES.get(app, ''))
        self.version.clear()
        if app == SELF_APP:
            self._local_source_folders.setdefault(app, str(ROOT))
            self._local_source_entries.setdefault(app, str(ROOT / 'main.py'))
            self._set_local_self_version(Path(self._local_source_folders[app]))
            self.source_mode = 'computer'
            self.execution_mode = 'local'
        self._refresh_publisher_profile()
        self._refresh_output()
        supported = APPLICATIONS[name] in VERIFIED_BUILD
        from catalog import APPLICATIONS as builtins
        custom = APPLICATIONS[name] not in builtins.values()
        self.go.setEnabled(not custom and app != SELF_APP)
        self.automate.setEnabled(True)
        self.source_check_button.setEnabled(not custom and app != SELF_APP)
        self.playlist_review.setChecked(False)
        self.playlist_review.setVisible(APPLICATIONS[name] == 'playlist-studio')
        self.package.setChecked(False)
        self.package.setEnabled(supported)
        self.install_path_hint.setVisible(KINDS[APPLICATIONS[name]].lower().find('windows') >= 0 or APPLICATIONS[name] in ('rundows', 'paranoya'))
        self._refresh_signing_status()
        self.bridge_sign_button.setEnabled(APPLICATIONS[name] == 'mizansen')
        self.bridge_sign_button.setToolTip('Doğrulanmış eski güven anahtarı: Mizansen' if APPLICATIONS[name] == 'mizansen' else 'Bu projede eski anahtar geçiş politikası tanımlanmamış; güvenli imza kapalı')
        self._update_category_workflow()
        self._refresh_prechecks()
        self.capability.setText('Yerel test paketleme kullanılabilir (Windows projelerinde Python, PyInstaller ve Inno Setup gerekebilir); resmî yayın kapalı.' if supported else
            f'{KINDS[APPLICATIONS[name]]} — Ön kontrol kullanılabilir; test/EXE üretimi henüz doğrulanmadı.')

    def _update_category_workflow(self):
        """Show steps in execution order for the selected package type."""
        extension = self.category_choice.currentText() == 'Chrome / Edge Eklentileri'
        app_id = APPLICATIONS.get(self.app_choice.currentText())
        self_project = app_id == SELF_APP
        labels = {3: 'Test paketi hazırla'} if self_project else self._workflow_stage_labels(extension)
        self.github_source_button.setEnabled(not self_project)
        self.sync_button.setEnabled(not self_project)
        self.suggest_version_button.setEnabled(not self_project)
        self.github_source_button.setChecked(self.source_mode == 'github')
        self.local_source_button.setChecked(self.source_mode == 'computer')
        self.local_source_row.setVisible(self.source_mode == 'computer')
        self.local_pr_review_button.setVisible(self.source_mode == 'computer' and not self_project)
        self.local_pr_upload_button.setVisible(self.source_mode == 'computer' and not self_project)
        app_id = APPLICATIONS.get(self.app_choice.currentText())
        self.local_source_path.setText(self._local_source_folders.get(app_id, '') if app_id else
                                       self._local_source_entries.get(None, ''))
        self._refresh_automatic_home()
        self.local_mode_button.setText('Yerel dosyadan derle' if self.source_mode == 'computer' else 'Yerel derleme')
        self.actions_mode_button.setEnabled(self.source_mode == 'github')
        self.sync_button.setText('Proje kopyası hazırla' if self.source_mode == 'computer' else 'Dosyaları GitHub’dan al')
        self.pr_review_button.setEnabled(self.source_mode == 'github')
        self.pr_merge_button.setEnabled(self.source_mode == 'github')
        self.pr_merge_candidate_button.setEnabled(self.source_mode == 'github')
        self.local_mode_button.setChecked(self.execution_mode == 'local')
        self.actions_mode_button.setChecked(self.execution_mode == 'actions')
        if hasattr(self, 'recovery_panel'):
            self.recovery_panel.apply_execution_mode('local' if extension else self.execution_mode)
        automatic = getattr(self, 'usage_mode', 'manual') == 'automatic'
        self.mode_switch.setVisible(not extension and not automatic)
        self.mode_summary.hide()
        if extension:
            self.mode_summary.setText('Tarayıcı eklentileri yerelde hazırlanır; mağaza yükleme adımı ayrıca planlanır.')
        elif self.source_mode == 'computer':
            self.mode_summary.setText('Yerel dosyalar ayrı bir kopyada derlenir ve test edilir.')
        elif self.execution_mode == 'actions':
            self.mode_summary.setText('GitHub Actions / Runner akışı seçildi. Derleme GitHub tarafında ilerler, ardından artifact ve kanıtlar incelenir.')
        else:
            self.mode_summary.setText('Yerel iş akışı seçildi. Derleme ve test bu bilgisayarda ilerler, ardından paket ve kanıtlar incelenir.')
        if self.source_mode == 'computer' and not self_project:
            labels[1] = 'Yerel kaynak ve sürüm'
        ordered_indices = list(labels)
        for i, (button, _) in enumerate(self.stage_panels):
            if i >= 7:
                button.setVisible(True)
                if i == 7:
                    button.hide()
                    button.setText('Projeler ve yerel işler')
                continue
            if i in labels:
                button.setVisible(True)
                button.setText(f'{ordered_indices.index(i) + 1}  ·  {labels[i]}')
                self.stage_titles[i] = labels[i]
                button.setToolTip(labels[i])
                button.setMinimumWidth(button.sizeHint().width())
            else:
                button.setVisible(False)
        for button in (self.artifact_select_button, self.artifact_auto_button,
                       self.artifact_import_button, self.artifact_local_zip_button, self.actions_setup_review_button, self.review_link_button, self.evidence_status_button, self.evidence_next_button, self.evidence_go_button, self.artifact_download_button, self.artifact_check_button,
                       self.evidence_review_button, self.candidate_review_button,
                       self.candidate_bridge_button):
            button.setVisible(not extension and self.execution_mode == 'actions')
        for button in (self.live_preflight_button, self.job_plan_button, self.monitor_button):
            button.setVisible(not extension and self.execution_mode == 'actions')
        self.local_package_review.setVisible(not extension and self.execution_mode == 'local')
        self.build_advanced_toggle.setVisible(not self_project)
        self.local_extension_verify.setVisible(extension)
        # Availability is distinct from visibility: search must not reveal
        # hidden GitHub Actions controls in the local workflow.
        group = self._stage_tool_groups.get(4)
        if group:
            for button in group['actions']:
                allowed = (button is self.local_extension_verify if extension else
                           button is self.local_package_review if self.execution_mode == 'local' else
                           button not in (self.local_package_review, self.local_extension_verify))
                button.setProperty('modeAvailable', allowed)
            self._refresh_stage_tool_group(4)
        if extension:
            self.release_notice.setText(
                'ZIP ve manifest doğrulamasından sonra Chrome Web Store / Edge Add-ons mağaza yüklemesini hazırlayın. Mağazaya otomatik yükleme henüz etkin değil.')
        elif self.execution_mode == 'actions':
            self.release_notice.setText(
                'Seçilen yöntem: GitHub Actions / Runner. Yerel derleme aşamaları gizlenir; GitHub artifact ve kanıtları doğrulandıktan sonra imzalama ve Release hazırlığına geçilir. Son yayın ayrıca açık onay ve bağımsız Windows test kanıtı gerektirir.')
        else:
            self.release_notice.setText(
                'Seçilen yöntem: yerel derleme. Bu bilgisayarda derle, doğrula ve imzala; ardından Release hazırlığını incele. Son yayın ayrıca açık onay ve bağımsız Windows test kanıtı gerektirir.')
        # Store uploads do not require a separate Ed25519 ZIP signature.
        self.auto_sign.setVisible(False)
        self._reflow_workflow_steps()
        visible_indexes = set(labels)
        visible_indexes.update(range(7, len(self.stage_panels)))
        current_index = self.stage_stack.currentIndex()
        fallback = ordered_indices[0] if ordered_indices else 0
        if getattr(self, 'usage_mode', 'manual') == 'automatic' and hasattr(self, 'home_page_index'):
            self.stage_stack.setCurrentIndex(self.home_page_index)
            self.current_stage_title.setText(APP_NAME)
            self.current_stage_hint.setText('')
        else:
            self._select_stage(current_index if current_index in visible_indexes else fallback)
        self._refresh_prechecks()
        if extension:
            self.current_stage_hint.setText('Tarayıcı eklentileri için yerel ZIP hazırlama ve mağaza öncesi doğrulama akışı gösteriliyor.')
        elif self.execution_mode == 'actions':
            self.current_stage_hint.setText('GitHub Actions akışı seçildi. Runner hazırlığı ve uzak artifact doğrulama adımları gösteriliyor.')
        else:
            self.current_stage_hint.setText('Yerel iş akışı seçildi. GitHub Runner aşamaları gizlenir; yerel derleme ve test adımları gösterilir.')
    def _open_local_package_review(self):
        self._open_recovery()
        self.recovery_panel.tabs.setCurrentIndex(2)

    def _verify_local_extension(self):
        app = APPLICATIONS[self.app_choice.currentText()]
        if self.category_choice.currentText() != 'Chrome / Edge Eklentileri':
            QMessageBox.warning(self, 'Paket doğrulama', 'Bu kontrol yalnızca tarayıcı eklentileri içindir.')
            return
        self._launch([sys.executable, str(ROOT / 'extension_zip_review.py'),
                      '--folder', str(self._output_destination(app))],
                     'Yerel eklenti ZIP / Manifest V3 doğrulama')

    def _refresh_signing_status(self):
        name = self.app_choice.currentText()
        if not name or name not in APPLICATIONS:
            return
        try:
            record = key_status(SIGNING_SETTINGS, APPLICATIONS[name])
            if record:
                self.signing_status.setText('Kayıtlı anahtar · ' + APPLICATIONS[name])
                self.signing_fingerprint.setText(record['fingerprint'])
                self.sign_register_button.setText('Anahtarı değiştir…')
                for button in (self.sign_copy_button, self.sign_verify_button, self.sign_export_button):
                    button.setEnabled(True)
            else:
                self.signing_status.setText('Bu uygulama için imza anahtarı tanıtılmadı')
                self.signing_fingerprint.clear()
                self.sign_register_button.setText('İmza Anahtarını Tanıt…')
                for button in (self.sign_copy_button, self.sign_verify_button, self.sign_export_button):
                    button.setEnabled(False)
        except SigningError as exc:
            self.signing_status.setText(str(exc))
            self.signing_fingerprint.clear()
            for button in (self.sign_copy_button, self.sign_verify_button, self.sign_export_button):
                button.setEnabled(False)

    def _registered_key_info(self):
        app = APPLICATIONS[self.app_choice.currentText()]
        record = key_status(SIGNING_SETTINGS, app)
        if not record:
            raise SigningError('Bu uygulamanın kayıtlı anahtarı yok')
        info = inspect_key(record['path'])
        if info['fingerprint'] != record['fingerprint']:
            raise SigningError('Kayıtlı anahtar değişmiş; doğrulama başarısız')
        return info

    def _copy_signing_fingerprint(self):
        try:
            info = self._registered_key_info()
            QApplication.clipboard().setText(info['fingerprint'])
        except (SigningError, OSError) as exc:
            QMessageBox.warning(self, 'Anahtar doğrulanamadı', str(exc))

    def _verify_registered_key(self):
        try:
            info = self._registered_key_info()
            self._refresh_signing_status()
            QMessageBox.information(self, 'Anahtar doğrulandı',
                'Özel anahtar, kayıtlı açık anahtar parmak iziyle eşleşiyor.\n\n'
                + info['fingerprint'] + '\n\n'
                'Bu yerel doğrulama GitHub güncelleyici güven zincirini doğrulamaz.')
        except (SigningError, OSError) as exc:
            QMessageBox.warning(self, 'Anahtar doğrulanamadı', str(exc))

    def _export_public_key(self):
        try:
            info = self._registered_key_info()
        except (SigningError, OSError) as exc:
            QMessageBox.warning(self, 'Anahtar doğrulanamadı', str(exc))
            return
        app = APPLICATIONS[self.app_choice.currentText()]
        destination, _ = QFileDialog.getSaveFileName(self, 'Yalnızca Ed25519 AÇIK anahtarını dışa aktar',
            str(Path.home() / (app + '.pub.pem')), 'Açık anahtar (*.pem)')
        if not destination:
            return
        target = Path(destination).expanduser().resolve()
        if target.exists():
            QMessageBox.warning(self, 'Dosya mevcut', 'Var olan dosyanın üzerine yazılmadı.')
            return
        try:
            # Exclusive creation: private material is never exported.
            with target.open('xb') as stream:
                stream.write(info['public_pem'])
            QMessageBox.information(self, 'Açık anahtar dışa aktarıldı',
                'Yalnızca açık anahtar kaydedildi. Özel anahtar GitHub’a gönderilmedi.')
        except OSError as exc:
            QMessageBox.warning(self, 'Kaydetme hatası', str(exc))

    def _register_key(self):
        chosen, _ = QFileDialog.getOpenFileName(self, 'Ed25519 özel anahtarını seç', str(Path.home()), 'PEM anahtar (*.pem *.key);;Tüm dosyalar (*)')
        if not chosen:
            return
        try:
            info = inspect_key(chosen)
        except SigningError as exc:
            QMessageBox.warning(self, 'Anahtar okunamadı', str(exc))
            return
        existing = key_status(SIGNING_SETTINGS, APPLICATIONS[self.app_choice.currentText()])
        if existing and existing['fingerprint'] != info['fingerprint']:
            if QMessageBox.warning(self, 'Anahtar değiştirme onayı',
                'Kayıtlı anahtarın parmak izi farklı. Yeni anahtara geçiş mevcut kurulu sürümlerin güncellemesini bozabilir.\n\n'
                'Eski özel anahtar dosyası silinmeyecek. Kayıt değiştirilsin mi?',
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No) != QMessageBox.StandardButton.Yes:
                return
        answer = QMessageBox.question(self, 'Açık anahtar parmak izini onayla',
            'Bu anahtarın açık anahtar parmak izi:\n' + info['fingerprint'] +
            '\n\nBağımsız olarak doğruladığın anahtarla eşleşiyorsa kaydet.\n'
            'Özel anahtarın içeriği asla ayarlara kopyalanmaz.',
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No)
        if answer != QMessageBox.StandardButton.Yes:
            return
        try:
            enroll_key(SIGNING_SETTINGS, APPLICATIONS[self.app_choice.currentText()], chosen, info['fingerprint'])
            self._refresh_signing_status()
        except SigningError as exc:
            QMessageBox.warning(self, 'Kayıt başarısız', str(exc))

    def _generate_key(self):
        app = APPLICATIONS[self.app_choice.currentText()]
        destination, _ = QFileDialog.getSaveFileName(
            self, 'Yeni özel anahtar konumu (gizli ve eşitlenmeyen klasör)',
            str(Path.home() / (app + '.key')), 'Ed25519 özel anahtarı (*.key)')
        if not destination:
            return
        notice = ('Yeni ve benzersiz Ed25519 anahtarı yalnızca bu bilgisayarda oluşturulacak.\n'
                  'Anahtarı GitHub veya buluta yüklemeyin; güvenli yedek alın.\n\n'
                  'ÖNEMLİ: Eski kurulu sürümlere yeni açık anahtar güvenli bir geçiş\n'
                  'güncellemesiyle tanıtılmadan yeni anahtarla resmî yayın YAPMAYIN.\n\n'
                  'Anahtar oluşturulsun mu?')
        if QMessageBox.question(self, 'Yeni uygulama anahtarı', notice,
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No) != QMessageBox.StandardButton.Yes:
            return
        try:
            result = generate_unique_key(SIGNING_SETTINGS, app, destination)
            self._refresh_signing_status()
            QMessageBox.information(self, 'Anahtar oluşturuldu',
                'Açık anahtar parmak izi:\n' + result['fingerprint'] +
                '\n\nAçık anahtar geçişi yapılana kadar resmî yayında kullanmayın.')
        except (SigningError, OSError) as exc:
            QMessageBox.warning(self, 'Anahtar oluşturulamadı', str(exc))

    def _sign_package(self):
        app = APPLICATIONS[self.app_choice.currentText()]
        try:
            record = key_status(SIGNING_SETTINGS, app)
        except SigningError as exc:
            QMessageBox.warning(self, 'İmza ayarı', str(exc))
            return
        if record is None:
            answer = QMessageBox.question(
                self, 'İlk imza anahtarı oluşturulsun mu?',
                'Bu uygulamanın Ed25519 paket imza anahtarı henüz yok.\n'
                'Güvenli yerel klasörde uygulamaya özel yeni anahtar otomatik oluşturulup kaydedilecek.\n'
                'Var olan başka uygulama anahtarlarına dokunulmayacak.\n\n'
                'Bu, Windows Authenticode kod imzası değildir. Yeni açık anahtar '
                'uygulamanın güncelleyicisine güvenli biçimde tanıtılmadan resmî yayın yapılmamalıdır.\n'
                'Özel anahtarı ayrıca güvenli biçimde yedeklemelisiniz.\n\nOluşturulsun mu?',
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No)
            if answer != QMessageBox.StandardButton.Yes:
                return
            try:
                record, created = provision_missing_key(SIGNING_SETTINGS, app)
                self._refresh_signing_status()
                if created:
                    QMessageBox.information(self, 'Yeni anahtar hazır',
                        'Yeni Ed25519 anahtarı kaydedildi. Açık anahtar parmak izi:\n' +
                        record['fingerprint'] + '\n\nAnahtar yedeği ve güncelleyici güven geçişi gereklidir.')
            except (SigningError, OSError) as exc:
                QMessageBox.warning(self, 'Anahtar oluşturulamadı', str(exc))
                return
        chosen, _ = QFileDialog.getOpenFileName(self, 'İmzalanacak yerel paketi seç', str(Path.home()), 'Paketler (*.exe *.zip);;Tüm dosyalar (*)')
        if not chosen:
            return
        if QMessageBox.question(self, 'Yerel paket imzalama',
            f'{Path(chosen).name} dosyası kayıtlı Ed25519 anahtarıyla imzalanacak.\n'
            'Bu işlem Windows Authenticode imzası veya GitHub yayını değildir. Devam edilsin mi?',
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No) != QMessageBox.StandardButton.Yes:
            return
        self._launch([sys.executable, str(ROOT / 'signing_cli.py'), '--config', str(SIGNING_SETTINGS), '--app', app,
                      '--artifact', chosen], 'Yerel Ed25519 imzalama')

    def _sign_reviewed_candidate(self):
        app = APPLICATIONS[self.app_choice.currentText()]
        if key_status(SIGNING_SETTINGS, app) is None:
            QMessageBox.warning(self, 'Anahtar gerekli', 'Önce uygulama anahtarını tanıtın.')
            return
        artifact, _ = QFileDialog.getOpenFileName(self, 'İmzalanacak aday paketi seç', str(Path.home()), 'Paket (*.zip *.exe)')
        if not artifact:
            return
        candidate, _ = QFileDialog.getOpenFileName(self, 'Aday kanıtı JSON dosyasını seç', str(Path(artifact).parent), 'JSON (*.json)')
        if not candidate:
            return
        public_key, _ = QFileDialog.getOpenFileName(self, 'Bağımsız olarak doğrulanmış açık anahtarı seç', str(Path.home()), 'PEM (*.pem)')
        if not public_key:
            return
        if QMessageBox.question(self, 'Aday paket imzası',
                'Seçilen aday ve anahtar eşleşmeleri kontrol edilerek yerel Ed25519 imzası oluşturulacak. '
                'Bu işlem GitHub yayını yapmaz. İmzalamayı onaylıyor musunuz?',
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No) != QMessageBox.StandardButton.Yes:
            return
        self._launch([sys.executable, str(ROOT / 'candidate_signing_cli.py'),
            '--config', str(SIGNING_SETTINGS), '--app', app, '--artifact', artifact,
            '--candidate', candidate, '--trusted-public-key', public_key,
            '--operator-approved'], 'Doğrulanmış adayın yerel imzalanması')

    def _output_destination(self, app):
        return output_location(app, self.config.get('output_dirs', {}).get(app))

    def _refresh_output(self):
        if self.app_choice.currentText() in APPLICATIONS:
            self.output_path.setText(str(self._output_destination(APPLICATIONS[self.app_choice.currentText()])))

    def _choose_output(self):
        app = APPLICATIONS[self.app_choice.currentText()]
        selected = QFileDialog.getExistingDirectory(self, 'Paket çıktı klasörünü seç', str(self._output_destination(app)))
        if selected:
            self.config.setdefault('output_dirs', {})[app] = selected
            self._save_config()
            self._refresh_output()

    def _open_output(self, folder=None):
        if folder is None or isinstance(folder, bool):
            folder = self._output_destination(self.current_app())
        folder = Path(folder)
        if not folder.is_dir():
            QMessageBox.information(self, 'Çıktı klasörü', 'Henüz paket oluşturulmadı. Beklenen konum:\n' + str(folder))
            return
        try:
            if sys.platform == 'win32':
                os.startfile(str(folder))
            else:
                subprocess.Popen(['xdg-open', str(folder)])
        except OSError as exc:
            QMessageBox.warning(self, 'Klasör açılamadı', str(exc))

    def _refresh_publisher_profile(self):
        repo = self.source.text().strip()
        try:
            status = connection_status()
            suggestion = suggest_publisher(repo, status.get('account') if status.get('connected') else None)
            saved = approved_publisher(repo)
            self.publisher_name.setText(saved or suggestion or '')
            self.publisher_name.setToolTip('Kaydedilmiş yayıncı' if saved else 'Öneri; kaydedilmeden derlemede kullanılmaz')
        except (PublisherError, OSError, ValueError):
            self.publisher_name.clear()

    def _save_publisher_profile(self):
        repo = self.source.text().strip()
        name = self.publisher_name.text().strip()
        try:
            from publisher_profiles import validate_publisher
            validate_publisher(name)
        except PublisherError as exc:
            QMessageBox.warning(self, 'Yayıncı adı', str(exc))
            return
        if QMessageBox.question(self, 'Yayıncı profili onayı',
                f'Depo: {repo}\nWindows yayıncısı: {name}\nBu yayıncı sonraki derlemelerde de kullanılsın mı?',
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No) != QMessageBox.StandardButton.Yes:
            return
        try:
            save_publisher(repo, name)
        except (PublisherError, OSError, ValueError) as exc:
            QMessageBox.warning(self, 'Yayıncı kaydedilemedi', str(exc))
            return
        self.publisher_name.setToolTip('Depo için onaylandı ve kaydedildi')
        QMessageBox.information(self, 'Yayıncı kaydedildi', f'{repo} için yayıncı: {name}')

    def _save_owner_publisher_profile(self):
        repo = self.source.text().strip()
        name = self.publisher_name.text().strip()
        try:
            from publisher_profiles import validate_publisher, validate_repo
            owner = validate_repo(repo).split('/')[0]
            validate_publisher(name)
            status = connection_status()
            account = str(status.get('account') or '').strip()
            if not status.get('connected') or account.lower() != owner:
                QMessageBox.warning(self, 'Geliştirici profili',
                    'Tüm depolar için profil kaydetmek üzere depo sahibi GitHub hesabıyla bağlanmalısınız.')
                return
        except (PublisherError, OSError, ValueError) as exc:
            QMessageBox.warning(self, 'Geliştirici profili', str(exc))
            return
        if QMessageBox.question(self, 'Geliştirici profili onayı',
                f'GitHub hesabı: {account}\nVarsayılan Windows yayıncısı: {name}\n'
                'Yalnızca bu hesaba ait depolarda kullanılacak. Depo bazlı istisnalar korunacak. Devam edilsin mi?',
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No) != QMessageBox.StandardButton.Yes:
            return
        try:
            save_owner_publisher(owner, name)
        except (PublisherError, OSError, ValueError) as exc:
            QMessageBox.warning(self, 'Geliştirici profili kaydedilemedi', str(exc))
            return
        self._refresh_publisher_profile()
        QMessageBox.information(self, 'Geliştirici profili kaydedildi',
            f'{account} hesabına ait depolar için varsayılan yayıncı: {name}')

    def _source_destination(self, app):
        """Internal per-project workspace; no user-supplied folder or path required."""
        base = Path(os.environ.get('LOCALAPPDATA', str(Path.home() / '.cache')))
        return str(base / 'PaketlemeMerkezi' / 'workspace' / app)

    def _local_to_github_pr(self, upload=False):
        """Never mutate the original local folder or push directly to main."""
        if self.source_mode != 'computer':
            QMessageBox.information(self, 'Yerel kaynak', 'Önce sol menüden Yerel kaynak seçeneğini kullanın.')
            return
        app = APPLICATIONS[self.app_choice.currentText()]
        source = self._local_source_folders.get(app, '')
        if not source or not Path(source).is_dir():
            QMessageBox.warning(self, 'Yerel klasör gerekli', 'Önce kaynak klasörünü seçin.')
            return
        if upload:
            answer = QMessageBox.question(self, 'GitHub taslak PR onayı',
                f'Kaynak: {source}\nHedef: {REPOSITORIES[app]}\n\n'
                'Yalnızca yeni/değişen ve güvenlik filtresinden geçen kaynaklar '
                'GitHub üzerinde yeni bir inceleme dalına YÜKLENECEK ve taslak PR açılacak. '
                'main dalı, kurulu program ve mevcut dosyalar değiştirilmeyecek. Devam edilsin mi?',
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No)
            if answer != QMessageBox.StandardButton.Yes:
                return
        command = [sys.executable, str(ROOT / 'local_github_pr.py'), '--app', app, '--source', source]
        if upload:
            command.append('--upload')
        self._launch(command, 'Yerel kaynak → GitHub taslak PR' if upload else 'Yerel kaynak GitHub fark ön incelemesi')

    def _review_github_pr(self):
        """Check CI and draft/mergeability before any future publishing action."""
        app = APPLICATIONS[self.app_choice.currentText()]
        default_pr = recent_pr(app, REPOSITORIES[app]) or (5 if app == 'mizansen' else 1)
        number, accepted = QInputDialog.getInt(
            self, 'GitHub PR kontrolü',
            'İncelenecek PR numarası (yalnızca okuma, birleştirme yapılmaz):',
            default_pr, 1, 999999)
        if not accepted:
            return
        self._launch([sys.executable, str(ROOT / 'github_pr_gate.py'),
                      '--app', app, '--pr', str(number)], 'GitHub PR ve CI ön kontrolü')

    def _merge_github_pr(self):
        """Only merge explicitly approved, fresh, CI-green non-draft PRs."""
        from github_pr_gate import read_pr
        app = APPLICATIONS[self.app_choice.currentText()]
        default_pr = recent_pr(app, REPOSITORIES[app]) or (5 if app == 'mizansen' else 1)
        number, accepted = QInputDialog.getInt(self, 'PR birleştirme ön kontrolü',
            'İncelenecek PR numarası:', default_pr, 1, 999999)
        if not accepted:
            return
        try:
            repo, pr, ready, reasons = read_pr(app, number)
        except (ValueError, RuntimeError, OSError, subprocess.TimeoutExpired, json.JSONDecodeError) as exc:
            QMessageBox.warning(self, 'PR kontrol edilemedi', str(exc))
            return
        if not ready or pr.get('baseRefName') != 'main':
            blockers = reasons + (['Hedef dal main değil'] if pr.get('baseRefName') != 'main' else [])
            QMessageBox.warning(self, 'Birleştirme engellendi', '\n'.join(blockers))
            return
        sha = pr.get('headRefOid') or ''
        if QMessageBox.warning(self, 'GitHub PR birleştirme onayı',
                f'Depo: {repo}\nPR #{number}: {pr.get("title", "")}\n'
                f'Commit: {sha}\n\nBu işlem PR değişikliklerini main dalına BİRLEŞTİRİR. '
                'Yayın başlatmaz. Onaylıyor musun?',
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No) != QMessageBox.StandardButton.Yes:
            return
        self._launch([sys.executable, str(ROOT / 'github_pr_merge.py'),
                      '--app', app, '--pr', str(number), '--expected-sha', sha],
                     'Onaylı GitHub PR birleştirme')

    def _merge_pr_and_prepare_candidate(self):
        """Recheck PR, obtain merge+build consent, then prepare fresh main."""
        from github_pr_gate import read_pr
        if self.source_mode != 'github':
            QMessageBox.warning(self, 'GitHub kaynağı gerekli', 'Önce GitHub kaynağını seçin.')
            return
        app = self.current_app()
        version = self.version.text().strip()
        if not version:
            QMessageBox.warning(self, 'Sürüm gerekli', 'Önce beklenen sürümü girin.')
            return
        default_pr = recent_pr(app, REPOSITORIES[app]) or (5 if app == 'mizansen' else 1)
        number, accepted = QInputDialog.getInt(self, 'Birleştir ve paket hazırla', 'PR numarası:', default_pr, 1, 999999)
        if not accepted:
            return
        try:
            repo, pr, ready, reasons = read_pr(app, number)
        except (ValueError, RuntimeError, OSError, subprocess.TimeoutExpired, json.JSONDecodeError) as exc:
            QMessageBox.warning(self, 'PR kontrol edilemedi', str(exc))
            return
        if not ready or pr.get('baseRefName') != 'main':
            blockers = reasons + (['Hedef dal main değil'] if pr.get('baseRefName') != 'main' else [])
            QMessageBox.warning(self, 'İşlem engellendi', '\n'.join(blockers))
            return
        sha = pr.get('headRefOid') or ''
        question = (f'{repo} PR #{number}\nCommit: {sha}\nSürüm: {version}\n\n'
                    'PR yeniden doğrulanıp main dalına BİRLEŞTİRİLECEK. Ardından güncel main '
                    'yeni yönetilen işte test edilip Windows Setup oluşturulacak.\n\n'
                    'Derleme başarısız olursa PR birleştirmesi geri alınmaz. '
                    'Ed25519 imza ve GitHub yayını yapılmaz. Onaylıyor musun?')
        if QMessageBox.question(self, 'Birleştirme + derleme onayı', question,
                                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                                QMessageBox.StandardButton.No) != QMessageBox.StandardButton.Yes:
            return
        self._launch([sys.executable, str(ROOT / 'approved_pr_candidate.py'),
                      '--app', app, '--pr', str(number), '--expected-sha', sha,
                      '--version', version, '--approve-merge-build'],
                     'Onaylı PR → güncel main → testli Setup')

    def _sync(self):
        app = APPLICATIONS[self.app_choice.currentText()]
        destination = self._source_destination(app)
        local_args = self._local_source_argument(app)
        if local_args is None:
            return
        if local_args:
            self._launch([sys.executable, str(ROOT / 'local_source_prepare.py'),
                          '--source', local_args[1], '--destination', destination],
                         'Yerel kaynak çalışma kopyası')
            return
        if QMessageBox.question(self, 'GitHub kaynaklarını indir',
                f'Depo: {REPOSITORIES[app]}\nKaynaklar uygulamanın geçici çalışma alanına alınacak.\n'
                'GitHub CLI (gh) ile özel depo erişimi gerekir. Devam edilsin mi?',
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No) != QMessageBox.StandardButton.Yes:
            return
        self._launch([sys.executable, str(ROOT / 'github_sync.py'), '--app', app,
                      '--destination', destination], 'GitHub kaynak eşitleme')

    def _automate(self, check_only=False):
        if not self._require_application():
            return
        app = APPLICATIONS[self.app_choice.currentText()]
        if (not check_only and self.source_mode == 'computer'
                and Path(self._local_source_entries.get(app, '')).suffix.lower() == '.zip'):
            self._open_generic_package()
            return
        if app == SELF_APP:
            if not check_only:
                self._prepare_local_draft(build_only=True)
            return
        destination = self._source_destination(app)
        local_args = self._local_source_argument(app)
        if local_args is None:
            return
        if app not in VERIFIED_BUILD:
            QMessageBox.information(self, 'Güvenli ön kontrol',
                'Bu uygulama için paketleme henüz doğrulanmadı. GitHub’dan indirme ve ön kontrol yapılacak.')
        if QMessageBox.question(self, 'Tek tuşla işlem',
                f'{self.app_choice.currentText()} kaynakları ' + ('seçili yerel klasörden kopyalanacak' if local_args else 'GitHub’dan alınacak') + ' ve kontrol edilecek.\n' +
                ('Yalnızca kaynak ve sürüm doğrulaması yapılacak. ' if check_only else 'Destekleniyorsa yerel TEST paketi hazırlanacak. ') + 'Resmî yayın yapılmayacak. Devam edilsin mi?',
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No) != QMessageBox.StandardButton.Yes:
            return
        command = [sys.executable, str(ROOT / 'workflow.py'), '--app', app,
                   '--destination', destination, '--fresh-workspace',
                   '--output', str(self._output_destination(app))] + local_args
        if self.version.text().strip():
            command.extend(['--expected-version', self.version.text().strip()])
        try:
            publisher = approved_publisher(REPOSITORIES[app])
        except (PublisherError, OSError, ValueError) as exc:
            QMessageBox.warning(self, 'Yayıncı profili', str(exc))
            return
        if publisher:
            command.extend(['--publisher', publisher])

        if check_only or app not in VERIFIED_BUILD:
            command.append('--check-only')
        else:
            command.append('--release-review')
        if app == 'playlist-studio' and self.playlist_review.isChecked():
            command.append('--playlist-review')
        from automatic_signing import signing_support
        sign_update = not check_only and signing_support(app)
        if sign_update:
            try:
                if key_status(SIGNING_SETTINGS, app) is None:
                    QMessageBox.warning(
                        self, 'İmza anahtarı gerekli',
                        'Bu uygulamanın güncelleyici imza anahtarı kayıtlı değil. Yeni anahtar oluşturulmadı; otomatik paketleme güvenli biçimde başlatılmadı.')
                    return
            except SigningError as exc:
                QMessageBox.warning(self, 'İmza ayarları', str(exc))
                return
            command.extend(['--sign-update', '--signing-config', str(SIGNING_SETTINGS)])
        if self.auto_sign.isChecked():
            if app not in {'izrota', 'e-okul-yardimcisi'}:
                QMessageBox.warning(self, 'Otomatik imzalama', 'Otomatik imza şu anda yalnızca eklenti test paketlerinde kullanılabilir.')
                return
            if key_status(SIGNING_SETTINGS, app) is None:
                QMessageBox.warning(self, 'İmza anahtarı', 'Önce bu uygulamanın imza anahtarını tanıtın.')
                return
            command.extend(['--sign-test', '--signing-config', str(SIGNING_SETTINGS)])
        workflow_stages = ['Kaynakları hazırla', 'Kaynakları ve sürümü doğrula']
        if app == 'playlist-studio' and self.playlist_review.isChecked():
            workflow_stages.insert(1, 'Geçici inceleme dalına geç')
        if not check_only and app in VERIFIED_BUILD:
            workflow_stages.append('Uygulama testlerini çalıştır')
            workflow_stages.append('Yerel test paketini oluştur')
            if sign_update:
                workflow_stages.append('Güncelleme imzasını ve manifesti doğrula')
        self._launch(command, 'Kaynakları al ve kontrol et' if check_only else 'Kaynakları al, kontrol et ve TEST paketle',
                     workflow_stages=workflow_stages)

    def _runner_status(self):
        app = APPLICATIONS[self.app_choice.currentText()]
        self._launch([sys.executable, str(ROOT / 'runner_status.py'), '--app', app],
                     'GitHub self-hosted runner durumu (salt okunur)')

    def _runner_preflight(self):
        app = APPLICATIONS[self.app_choice.currentText()]
        self._launch([sys.executable, str(ROOT / 'runner_preflight.py'), '--app', app],
                     'Runner kurulum ön kontrolü (salt okunur, kayıt yapılmaz)')

    def _runner_setup_plan(self):
        app = APPLICATIONS[self.app_choice.currentText()]
        self._launch([sys.executable, str(ROOT / 'runner_setup_plan.py'), '--app', app],
                     'Runner kurulum rehberi (yalnızca bilgi; kayıt yapılmaz)')

    def _runner_bundle_verify(self):
        # Read-only check: never extract or register a runner.
        chosen, _ = QFileDialog.getOpenFileName(
            self, 'GitHub Windows runner ZIP dosyasını seç', str(Path.home()),
            'ZIP arşivi (*.zip)')
        if not chosen:
            return
        from PySide6.QtWidgets import QInputDialog
        digest, ok = QInputDialog.getText(
            self, 'Runner SHA-256',
            'GitHub runner kurulum sayfasında belirtilen SHA-256 değerini gir:')
        if not ok:
            return
        import re
        if not re.fullmatch(r'[a-fA-F0-9]{64}', digest.strip()):
            QMessageBox.warning(self, 'Geçersiz SHA-256',
                                'GitHub üzerinde doğruladığın 64 haneli SHA-256 değeri gerekli.')
            return
        self._launch([sys.executable, str(ROOT / 'runner_bundle.py'),
                      '--zip', chosen, '--sha256', digest.strip()],
                     'Runner ZIP güvenlik doğrulaması (kurulum veya kayıt yapılmaz)')

    def _runner_stage_check(self):
        # Temporary unpack and cleanup only; no registration, no runner execution.
        chosen, _ = QFileDialog.getOpenFileName(
            self, 'Doğrulanacak GitHub Windows runner ZIP', str(Path.home()),
            'ZIP arşivi (*.zip)')
        if not chosen:
            return
        from PySide6.QtWidgets import QInputDialog
        digest, ok = QInputDialog.getText(
            self, 'Runner SHA-256', 'GitHub sayfasındaki SHA-256 değerini gir:')
        if not ok:
            return
        import re
        if not re.fullmatch(r'[a-fA-F0-9]{64}', digest.strip()):
            QMessageBox.warning(self, 'Geçersiz SHA-256',
                                '64 haneli SHA-256 değeri gerekli.')
            return
        self._launch([sys.executable, str(ROOT / 'runner_stage.py'),
                      '--zip', chosen, '--sha256', digest.strip()],
                     'Runner geçici dosya kontrolü (kaydetme, kayıt veya çalıştırma yok)')

    def _runner_install_files(self):
        # Explicit consent. Installs files only, never registers or starts runner.
        chosen, _ = QFileDialog.getOpenFileName(
            self, 'GitHub Windows Runner ZIP', str(Path.home()), 'ZIP (*.zip)')
        if not chosen:
            return
        from PySide6.QtWidgets import QInputDialog
        digest, ok = QInputDialog.getText(
            self, 'Runner SHA-256', 'GitHub kurulum sayfasındaki SHA-256 değerini gir:')
        if not ok:
            return
        import re
        if not re.fullmatch(r'[a-fA-F0-9]{64}', digest.strip()):
            QMessageBox.warning(self, 'Geçersiz SHA-256', '64 haneli SHA-256 gerekli.')
            return
        parent = QFileDialog.getExistingDirectory(
            self, 'Kurulum için üst klasör seç', str(Path.home()))
        if not parent:
            return
        destination = str(Path(parent) / 'PaketlemeRunner')
        decision = QMessageBox.question(
            self, 'Runner dosyalarını kur',
            f'Doğrulanmış arşiv yalnızca yeni klasöre açılacak:\n{destination}\n\n'
            'GitHub kaydı, komut çalıştırma ve Actions başlatma YAPILMAYACAK. '
            'Bu işlemi onaylıyor musun?',
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No)
        if decision != QMessageBox.StandardButton.Yes:
            return
        self._launch([sys.executable, str(ROOT / 'runner_install.py'),
                      '--zip', chosen, '--sha256', digest.strip(),
                      '--destination', destination],
                     'Onaylı runner dosyası kurulumu (kayıt ve çalıştırma yok)')

    def _runner_registration_readiness(self):
        app = APPLICATIONS[self.app_choice.currentText()]
        folder = QFileDialog.getExistingDirectory(
            self, 'Kurulmuş runner klasörünü seç', str(Path.home()))
        if not folder:
            return
        self._launch([sys.executable, str(ROOT / 'runner_registration.py'),
                      '--app', app, '--directory', folder],
                     'Runner kayıt hazırlığı kontrol ediliyor (kayıt veya Actions yok)')

    def _workflow_preflight(self):
        app = APPLICATIONS[self.app_choice.currentText()]
        self._launch([sys.executable, str(ROOT / "runner_workflow_check.py"), "--app", app],
                     "GitHub iş akışı salt okunur ön kontrolü; başlatma kapalı")

    def _workflow_policy_check(self):
        chosen, _ = QFileDialog.getOpenFileName(
            self, 'İncelenecek GitHub workflow YAML dosyasını seç',
            str(Path.home()), 'YAML (*.yml *.yaml)')
        if not chosen:
            return
        self._launch([sys.executable, str(ROOT / 'runner_workflow_policy.py'),
                      '--file', chosen],
                     'Yalnızca elle başlatılan, özel runner workflow politikası kontrolü')

    def _live_dispatch_preflight(self):
        app = APPLICATIONS[self.app_choice.currentText()]
        sha, ok = __import__('PySide6.QtWidgets', fromlist=['QInputDialog']).QInputDialog.getText(
            self, 'GitHub commit doğrula', 'Tam 40 karakterlik Git commit SHA:')
        if not ok:
            return
        sha = sha.strip()
        import re
        if not re.fullmatch(r'[0-9a-fA-F]{40}', sha):
            QMessageBox.warning(self, 'Geçersiz commit', '40 karakterlik Git SHA gerekli.')
            return
        self._launch([sys.executable, str(ROOT / 'runner_live_preflight.py'),
                      '--app', app, '--commit', sha],
                     'GitHub commit ve runner salt okunur kontrolü (Actions başlatılmaz)')

    def _prepare_live_job_plan(self):
        app = APPLICATIONS[self.app_choice.currentText()]
        self._launch([sys.executable, str(ROOT / 'runner_plan_live.py'),
                      '--app', app],
                     'GitHub dalı, commit, workflow ve runner kontrolü; derleme BAŞLATILMAZ')

    def _monitor_runs(self):
        app = APPLICATIONS[self.app_choice.currentText()]
        self._launch([sys.executable, str(ROOT / 'runner_monitor.py'), '--app', app],
                     'GitHub Actions salt okunur durum ve artifact listesi (paket indirilmez)')

    def _review_candidate(self):
        app = APPLICATIONS[self.app_choice.currentText()]
        self._launch([sys.executable, str(ROOT / 'runner_candidate_review.py'), '--app', app],
                     'GitHub artifact ve iş kanıtı birlikte denetleniyor; imza/yayın YOK')

    def _bridge_local_candidate(self):
        from PySide6.QtWidgets import QInputDialog
        import re
        app = APPLICATIONS[self.app_choice.currentText()]
        path, _ = QFileDialog.getOpenFileName(self, 'İncelenecek yerel paketi seç',
                                              str(Path.home()), 'Paketler (*.exe *.zip)')
        if not path:
            return
        digest, ok = QInputDialog.getText(self, 'Bağımsız doğrulama',
                                           'GitHub dışındaki güvenilir kaynaktan SHA-256:')
        if not ok:
            return
        digest = digest.strip()
        if not re.fullmatch(r'[a-fA-F0-9]{64}', digest):
            QMessageBox.warning(self, 'Geçersiz SHA-256', '64 karakterlik SHA-256 gerekli.')
            return
        self._launch([sys.executable, str(ROOT / 'candidate_bridge_review.py'),
                      '--app', app, '--artifact', path, '--independent-sha256', digest],
                     'Canlı GitHub kanıtı ve yerel paket kontrolü; imza/yayın YOK')

    def _review_build_evidence(self):
        from PySide6.QtWidgets import QInputDialog
        import re
        app = APPLICATIONS[self.app_choice.currentText()]
        run_id, ok = QInputDialog.getInt(self, 'Derleme kanıtı', 'GitHub işlem kimliği:', 1, 1)
        if not ok:
            return
        sha, ok = QInputDialog.getText(self, 'Derleme kanıtı', 'Tam Git commit SHA:')
        if not ok:
            return
        sha = sha.strip()
        if not re.fullmatch(r'[0-9a-fA-F]{40}', sha):
            QMessageBox.warning(self, 'Geçersiz commit', '40 karakterlik Git SHA gerekli.')
            return
        self._launch([sys.executable, str(ROOT / 'runner_evidence_review.py'),
                      '--app', app, '--run-id', str(run_id), '--commit', sha],
                     'GitHub derleme kanıtları salt okunur inceleniyor; imza/yayın YOK')

    def _verify_artifact_zip(self):
        app = APPLICATIONS[self.app_choice.currentText()]
        path, _ = QFileDialog.getOpenFileName(self, 'GitHub artifact ZIP dosyasını seç',
                                              str(Path.home()), 'ZIP paketleri (*.zip)')
        if not path:
            return
        from PySide6.QtWidgets import QInputDialog
        commit, ok = QInputDialog.getText(self, 'Kaynak commit', 'Tam Git commit SHA (40 hane):')
        if not ok:
            return
        expected, ok = QInputDialog.getText(self, 'Bağımsız SHA-256', 'ZIP SHA-256 (64 hane):')
        if not ok:
            return
        run_id, ok = QInputDialog.getInt(self, 'GitHub işlem kimliği', 'Workflow run ID:', 1, 1)
        if not ok:
            return
        import re
        if not re.fullmatch(r'[0-9a-fA-F]{40}', commit.strip()) or not re.fullmatch(r'[0-9a-fA-F]{64}', expected.strip()):
            QMessageBox.warning(self, 'Geçersiz bilgi', 'Commit 40, SHA-256 ise 64 onaltılık karakter olmalıdır.')
            return
        self._launch([sys.executable, str(ROOT / 'runner_artifact_verify.py'), '--app', app,
                      '--archive', path, '--commit', commit.strip(), '--sha256', expected.strip(),
                      '--run-id', str(run_id)], 'Artifact yerel güvenlik kontrolü (yayın yapılmaz)')

    def _select_latest_artifact(self):
        app = APPLICATIONS[self.app_choice.currentText()]
        self._launch([sys.executable, str(ROOT / 'runner_artifact_select.py'),
                      '--app', app],
                     'GitHub son başarılı manuel derleme paketini bul (yalnızca metadata)')

    def _inspect_latest_artifact(self):
        app = APPLICATIONS[self.app_choice.currentText()]
        self._launch([sys.executable, str(ROOT / 'runner_artifact_auto.py'), '--app', app],
                     'Son başarılı GitHub artifact adayını geçici indir ve doğrula (imza/yayın YOK)')

    def _import_actions_candidate(self):
        app = APPLICATIONS[self.app_choice.currentText()]
        destination = Path.home() / 'Downloads' / 'Paketleme-Merkezi' / 'Actions'
        self._launch([sys.executable, str(ROOT / 'github_actions_import.py'), '--app', app,
                      '--destination', str(destination)],
                     'Son başarılı GitHub Actions adayını indir ve ZIP kontrolü yap (imza/yayın YOK)')

    def _import_actions_local_zip(self):
        app = APPLICATIONS[self.app_choice.currentText()]
        archive, _ = QFileDialog.getOpenFileName(self, 'İndirilmiş GitHub Actions ZIP dosyasını seç',
                                                  str(Path.home() / 'Downloads'), 'ZIP dosyaları (*.zip)')
        if not archive:
            return
        destination = QFileDialog.getExistingDirectory(self, 'Doğrulanmış ZIP nereye kaydedilsin?',
                                                        str(Path.home() / 'Downloads'))
        if not destination:
            return
        self._launch([sys.executable, str(ROOT / 'github_actions_import.py'), '--app', app,
                      '--destination', destination, '--local-zip', archive],
                     'Seçilen ZIP dosyasını GitHub Actions derleme kimliği ve SHA-256 ile eşleştir (imza/yayın YOK)')

    def _review_imported_actions_setup(self):
        app = self.current_app()
        archive, _ = QFileDialog.getOpenFileName(self, 'Doğrulanmış Actions ZIP dosyasını seç',
                                                  str(Path.home() / 'Downloads'), 'ZIP dosyaları (*.zip)')
        if not archive:
            return
        report, _ = QFileDialog.getOpenFileName(self, 'Aynı ZIP için doğrulama raporunu seç',
                                                 str(Path(archive).parent), 'JSON raporları (*.json)')
        if not report:
            return
        default = Path.home() / 'Downloads' / 'Paketleme-Merkezi' / f'{app}-Paket-Inceleme'
        dest, ok = QInputDialog.getText(self, 'Yeni inceleme klasörü',
                                        'Paket ve derleme kayıtları için yeni inceleme klasörü:', text=str(default))
        if not ok or not dest.strip():
            return
        self._launch([sys.executable, str(ROOT / 'actions_setup_review.py'), '--app', app,
                      '--archive', archive, '--report', report, '--destination', dest.strip()],
                     'Doğrulanmış paket → SHA-256 ve derleme kanıtlarını incele (imza/yayın YOK)')

    def _link_review_evidence(self):
        """Attach reviewed bytes to an existing managed job without promoting release state."""
        job = self._select_release_job()
        if not job:
            return
        from common_job_workspace import validate
        try:
            path, owner = validate(job, app=self.current_app())
        except (ValueError, OSError, KeyError) as exc:
            QMessageBox.warning(self, 'Kanıt bağlantısı engellendi', str(exc))
            return
        folder = QFileDialog.getExistingDirectory(
            self, 'setup-review.json ve evidence-index.json içeren inceleme klasörünü seç',
            str(Path.home() / 'Downloads' / 'Paketleme-Merkezi'))
        if not folder:
            return
        if QMessageBox.question(
                self, 'Kanıtları ilişkilendir — yalnızca inceleme',
                f'{owner["app"]} {owner["version"]} yönetilen işiyle seçilen inceleme klasörü eşleştirilecek.\n\n'
                'Uygulama/sürüm, kaynak commit ve SHA-256 kayıtları yeniden kontrol edilir.\n'
                'Bu işlem test, derleme, imza veya yayın onayı VERMEZ. Devam edilsin mi?',
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No) != QMessageBox.StandardButton.Yes:
            return
        self._launch([sys.executable, str(ROOT / 'release_job_cli.py'), 'link-review',
                      '--job', str(path), '--app', owner['app'], '--review-directory', folder],
                     'İnceleme kanıtlarını yönetilen yayın adayına bağla (imza/yayın YOK)')

    def _inspect_review_evidence_status(self):
        job = self._select_release_job()
        if not job:
            return
        from common_job_workspace import validate
        try:
            path, owner = validate(job, app=self.current_app())
        except (ValueError, OSError, KeyError) as exc:
            QMessageBox.warning(self, 'Kanıt durumu', str(exc))
            return
        self._launch([sys.executable, str(ROOT / 'release_job_cli.py'), 'evidence-status',
                      '--job', str(path), '--app', owner['app']],
                     'Yayın adayının bağlı kanıtlarını ve eksik aşamalarını kontrol et (yayın YOK)')

    def _inspect_evidence_next(self):
        """Explain missing stages without promoting them or starting a release."""
        job = self._select_release_job()
        if not job:
            return
        from common_job_workspace import validate
        try:
            path, owner = validate(job, app=self.current_app())
        except (ValueError, OSError, KeyError) as exc:
            QMessageBox.warning(self, 'Sonraki güvenli adım', str(exc))
            return
        self._launch([sys.executable, str(ROOT / 'release_job_cli.py'), 'evidence-next',
                      '--job', str(path), '--app', owner['app']],
                     'Eksik kanıtları ve sonraki güvenli adımı göster (imza/yayın YOK)')

    def _dispatch_evidence_next(self):
        """Run only an already guarded project-neutral workflow step."""
        job = self._select_release_job()
        if not job:
            return
        from common_job_workspace import validate
        from common_evidence_dispatch import suggested_dispatch
        try:
            path, owner = validate(job, app=self.current_app())
            route = suggested_dispatch(path)
        except (ValueError, OSError, KeyError, TypeError) as exc:
            QMessageBox.warning(self, 'İşlem başlatılamadı', str(exc))
            return
        if not route['available']:
            QMessageBox.information(self, 'İşlem güvenlik nedeniyle bekliyor', route['reason'])
            return
        # Never bypass the selected app's existing version and source guards.
        handler = route['handler']
        if QMessageBox.question(
                self, 'Sonraki güvenli işlem',
                f"{owner['app']} {owner['version']}\n\n{route['label']}\n\n"
                f"{route['reason']}\n\nMevcut güvenlik kontrolleri ve işlem onayları geçerlidir. Devam edilsin mi?",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No) != QMessageBox.StandardButton.Yes:
            return
        if handler == '_prepare_managed_candidate':
            self.version.setText(owner['version'])
        getattr(self, handler)()

    def _download_artifact_candidate(self):
        from PySide6.QtWidgets import QInputDialog
        import re
        app = APPLICATIONS[self.app_choice.currentText()]
        run_id, ok = QInputDialog.getInt(self, 'GitHub derleme', 'Başarılı manuel workflow run ID:', 1, 1)
        if not ok:
            return
        artifact_id, ok = QInputDialog.getInt(self, 'GitHub artifact', 'Bu derlemeye ait artifact ID:', 1, 1)
        if not ok:
            return
        commit, ok = QInputDialog.getText(self, 'Git commit', 'Derlenen kaynak commit SHA (40 hane):')
        if not ok:
            return
        if not re.fullmatch(r'[0-9a-fA-F]{40}', commit.strip()):
            QMessageBox.warning(self, 'Geçersiz commit', 'Tam 40 haneli commit SHA gerekli.')
            return
        self._launch([sys.executable, str(ROOT / 'runner_artifact_download.py'),
                      '--app', app, '--run-id', str(run_id), '--artifact-id', str(artifact_id),
                      '--commit', commit.strip()],
                     'GitHub artifact geçici indirme ve aday ZIP kontrolü (imza/yayın YOK)')

    def _install_integrated_tool_pages(self):
        """Embed the existing tools in the main stage stack, not top-level dialogs.

        Reuse their existing action handlers and workers without changing
        signing, publishing, or Windows execution permissions.
        """
        for label, hint, button, attr in (
            ('İşlem Kuyruğu', 'Kaynak kontrolü ve yerel test paketleri; imza ve yayın yok.',
             self.operation_queue_button, '_queue_page'),
            ('Windows Test Merkezi', 'Kurulum testleri ve bağımsız kanıt doğrulaması.',
             self.windows_test_button, '_windows_test_page'),
        ):
            page = QWidget(self.stage_stack)
            page_layout = QVBoxLayout(page)
            page_layout.setContentsMargins(0, 0, 0, 0)
            back = QPushButton('← İş akışına dön')
            back.setObjectName('secondaryButton')
            back.setMaximumWidth(220)
            back.clicked.connect(lambda _=False: self._select_stage(0))
            page_layout.addWidget(back)
            if attr == '_queue_page':
                # App list is populated only after the main UI has been constructed.
                # Use a temporary safe ID; the selected project is synced on open.
                initial_app_id = APPLICATIONS.get(self.app_choice.currentText(), '')
                tool = OperationQueueDialog(initial_app_id, page)
                self._queue_dialog = tool
            else:
                tool = WindowsTestCenterDialog(page)
                self._windows_test_dialog = tool
            tool.setWindowFlags(Qt.Widget)
            tool.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
            page_layout.addWidget(tool, 1)
            tool.show()
            self.stage_stack.addWidget(page)
            self.stage_titles.append(label)
            self.stage_hints.append(hint)
            self.stage_panels.append((button, page))
            setattr(self, attr, page)
        from operation_history_dialog import OperationHistoryDialog
        from release_status_panel_dialog import ReleaseStatusPanelDialog
        for label, widget_class, attr in (
            ('İşlem Geçmişi ve Kanıt Merkezi', OperationHistoryDialog, '_history_page'),
            ('Sürüm Durumu ve Yayına Hazırlık', ReleaseStatusPanelDialog, '_release_status_page'),
        ):
            page = QWidget(self.stage_stack)
            page_layout = QVBoxLayout(page)
            page_layout.setContentsMargins(0, 0, 0, 0)
            back = QPushButton('← İşlem kuyruğuna dön')
            if attr == '_history_page':
                self.history_page_back_button = back
                back.clicked.connect(self._history_back)
            else:
                back.clicked.connect(self._open_operation_queue)
            page_layout.addWidget(back)
            tool = widget_class(self._queue_dialog.queue.path, parent=page)
            tool.setWindowFlags(Qt.Widget)
            tool.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
            page_layout.addWidget(tool, 1)
            tool.show()
            self.stage_stack.addWidget(page)
            self.stage_titles.append(label)
            self.stage_hints.append(label)
            self.stage_panels.append((back, page))
            setattr(self, attr, page)
            setattr(self, attr + '_widget', tool)
        open_test = QPushButton('Seçili paketi Windows Test Merkezi’nde aç')
        open_test.clicked.connect(self._open_selected_history_artifact_in_windows_test)
        self._history_page.layout().insertWidget(2, open_test)
        self._queue_dialog.embedded_history_callback = self._open_history_page
        self._queue_dialog.embedded_release_callback = self._open_release_status_page

    def _open_history_page(self, *, automatic=False):
        self._automatic_history_return = automatic
        self.history_page_back_button.setText(
            '← Otomatik Mod’a dön' if automatic else '← İşlem kuyruğuna dön')
        self._history_page_widget.refresh()
        self._select_stage(self.stage_stack.indexOf(self._history_page))
        self._mark_primary_navigation('history')

    def _open_release_status_page(self):
        self._release_status_page_widget.refresh()
        self._select_stage(self.stage_stack.indexOf(self._release_status_page))

    def _open_selected_history_artifact_in_windows_test(self):
        job = self._history_page_widget.selected_job()
        if not job:
            QMessageBox.warning(self, 'Windows testi', 'Önce bir paketleme kaydı seçin.')
            return
        history = self._history_page_widget.history
        entries = [e for e in history.evidence(job['id'])
                   if e.get('scope') == 'sha256-only-not-signature-or-publication'
                   and str(e.get('file', '')).lower().endswith('.exe')]
        if not entries or not history.verify_file(entries[-1]):
            QMessageBox.warning(self, 'Windows testi', 'Bu işlem için doğrulanabilir bir kurulum EXE kanıtı bulunamadı.')
            return
        entry = entries[-1]
        _, label = self._windows_test_dialog.paths['artifact']
        self._windows_test_dialog.paths['artifact'] = (entry['file'], label)
        label.setText(Path(entry['file']).name)
        label.setToolTip(entry['file'])
        self._windows_test_dialog.details.setPlainText(
            'SHA-256 eşleşen kurulum dosyası seçildi. Bağımsız Windows test oturumu için '
            'paket kaydı JSON ve diğer test kanıtları ayrıca gereklidir. '
            'Bu işlem kurulum veya imzalama başlatmaz.')
        self._open_windows_test_center()

    def _open_windows_test_center(self):
        if self.thread is not None:
            QMessageBox.information(self, 'İşlem sürüyor', 'Önce işlemin bitmesini bekleyin.')
            return
        self._select_stage(self.stage_stack.indexOf(self._windows_test_page))
        self._mark_primary_navigation('windows')

    def _open_operation_queue(self):
        app_id = APPLICATIONS.get(self.app_choice.currentText())
        if not app_id:
            QMessageBox.warning(self, 'Uygulama seçimi', 'Önce listeden bir uygulama seçin.')
            return
        self._queue_dialog.app_id = app_id
        self._queue_dialog.package_button.setEnabled(app_id in VERIFIED_BUILD and app_id != SELF_APP)
        self._queue_dialog.refresh()
        self._select_stage(self.stage_stack.indexOf(self._queue_page))
        self._mark_primary_navigation('queue')

    def _check_tools(self):
        self._launch([sys.executable, str(ROOT / 'tool_check.py')], 'Gerekli araçların kontrolü')

    def _install_tool(self):
        tool = self.install_choice.currentData()
        status = check_tools()
        if status[tool]['installed']:
            QMessageBox.information(self, 'Araç zaten mevcut',
                f"{status[tool]['name']} zaten bulunuyor. Kurulum yapılmadı.")
            return
        try:
            command = install_command(tool)
        except (RuntimeError, ValueError) as exc:
            QMessageBox.warning(self, 'Kurulum kullanılamıyor', str(exc))
            return
        label, package_id = PACKAGES[tool]
        answer = QMessageBox.question(self, 'Araç kurulum onayı',
            f'{label} bilgisayarınıza winget ile kurulacak.\n'
            f'Onaylı paket: {package_id}\n\n'
            'Bu işlem internet erişimi ve gerekirse Windows yönetici onayı '
            'isteyebilir. GitHub Actions veya yayın başlatılmaz.\n\nKurulsun mu?',
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No)
        if answer != QMessageBox.StandardButton.Yes:
            return
        self._launch([sys.executable, str(ROOT / 'tool_install.py'),
                      '--tool', tool], f'Kullanıcı onaylı araç kurulumu: {label}')

    def _start(self):
        """Fetch or safely copy first, then inspect without altering user sources."""
        if not self._require_application():
            return
        app = APPLICATIONS[self.app_choice.currentText()]
        destination = self._source_destination(app)
        local_args = self._local_source_argument(app)
        if local_args is None:
            return
        if self.package.isChecked() and app not in VERIFIED_BUILD:
            QMessageBox.warning(self, 'Paketleme kapalı', 'Bu projenin derleme yapısı henüz doğrulanmadı.')
            return
        if self.package.isChecked() and app == 'rundows' and sys.platform != 'win32':
            QMessageBox.warning(self, 'Windows gerekli', 'RunDows EXE derlemesi yalnızca Windows üzerinde çalışır.')
            return
        command = [sys.executable, str(ROOT / 'workflow.py'), '--app', app,
                   '--destination', destination, '--fresh-workspace',
                   '--output', str(self._output_destination(app))] + local_args
        if self.version.text().strip():
            command.extend(['--expected-version', self.version.text().strip()])
        if not self.package.isChecked():
            command.append('--check-only')
        self._launch(command, ('Yerel kaynağı güvenli kopyala' if local_args else 'GitHub’dan otomatik indir') + ' ve ' +
                     ('TEST paketle' if self.package.isChecked() else 'kaynakları kontrol et'))

    def _set_github_connection_ui(self, status, *, checked=True):
        """Synchronize header, source page and preparation card from one snapshot."""
        connected = bool(status.get('connected'))
        account = str(status.get('account') or 'GitHub')
        self._last_github_connection = dict(status) if checked else None
        if checked and connected:
            self.github_status.setText(f'Bağlı ({account})')
            self.github_login_button.setText(f'Bağlı: {account}')
            self.github_login_button.setToolTip(f'GitHub hesabı doğrulandı: {account}')
            self.github_login_button.setEnabled(False)
            self.github_check_button.setText('Yenile')
        elif checked:
            self.github_status.setText('Bağlı değil')
            self.github_login_button.setText('GitHub’a bağlan')
            self.github_login_button.setToolTip('GitHub hesabına bağlan')
            self.github_login_button.setEnabled(True)
            self.github_check_button.setText('Bağlantıyı kontrol et')
        else:
            self.github_status.setText('Kontrol edilmedi')
            self.github_login_button.setText('GitHub’a bağlan')
            self.github_login_button.setToolTip('GitHub hesabına bağlan')
            self.github_login_button.setEnabled(True)
            self.github_check_button.setText('Bağlantıyı kontrol et')
        self.github_status_button.setText('Yenile' if checked else 'Kontrol et')
        self.github_status_button.setToolTip('GitHub bağlantısını yeniden kontrol et' if checked else 'GitHub bağlantısını kontrol et')
        self._refresh_prechecks()

    def _github_login(self):
        current = connection_status()
        if current['connected']:
            self._set_github_connection_ui(current)
            self.log.appendPlainText('GitHub hesabı zaten bağlı. Yeniden giriş gerekmiyor.')
            return
        if getattr(self, 'login_thread', None) is not None:
            return
        # OAuth client ID is public; create/enable device flow on an OAuth App.
        client_id = os.environ.get('PAKETLEME_GITHUB_CLIENT_ID', '').strip()
        if not client_id:
            client_id, ok = QInputDialog.getText(
                self, 'GitHub OAuth ayarı',
                'GitHub OAuth App Client ID (Device Flow açık olmalı):')
            if not ok or not client_id.strip():
                return
            client_id = client_id.strip()
        self.github_login_button.setEnabled(False)
        self.github_status.setText('Giriş başlatılıyor')
        self.login_thread = QThread(self)
        self.login_worker = GitHubLoginWorker(client_id)
        self.login_worker.moveToThread(self.login_thread)
        self.login_thread.started.connect(self.login_worker.run)
        self.login_worker.code_ready.connect(self._github_code_ready)
        self.login_worker.finished.connect(self._github_login_finished)
        self.login_worker.finished.connect(self.login_thread.quit)
        self.login_thread.finished.connect(self.login_worker.deleteLater)
        self.login_thread.finished.connect(self.login_thread.deleteLater)
        self.login_thread.finished.connect(self._github_login_cleanup)
        self.login_thread.start()

    @Slot(str, str)
    def _github_code_ready(self, code, url):
        QApplication.clipboard().setText(code)
        webbrowser.open(url)
        self.github_status.setText('Onay bekleniyor')
        QMessageBox.information(self, 'GitHub’a bağlan',
            'Tarayıcıda GitHub doğrulama sayfası açıldı.\n\n'
            'Doğrulama kodu: ' + code + '\n\n'
            'Kod panoya kopyalandı. Tarayıcıda yapıştırıp erişimi onaylayın.\n'
            'Bu pencereyi kapatmak oturum isteğini iptal etmez.')

    @Slot(bool, str)
    def _github_login_finished(self, success, message):
        self.log.appendPlainText(message)
        if success:
            self._github_check()
        else:
            self._set_github_connection_ui({'connected': False, 'account': None})
            QMessageBox.warning(self, 'GitHub bağlantısı', message)
        if not success:
            self.github_login_button.setEnabled(True)

    @Slot()
    def _github_login_cleanup(self):
        self.login_thread = None
        self.login_worker = None

    def _github_check(self):
        status = connection_status()
        self._set_github_connection_ui(status)
        self.log.appendPlainText(status['message'] +
                                 ((' Kullanıcı: ' + status['account']) if status['connected'] else ''))

    def _retry_with_project_input(self):
        if self.thread is not None or not self._required_project_file:
            return
        filename = self._required_project_file
        selected, _ = QFileDialog.getOpenFileName(
            self, f'{filename} dosyasını seç', str(Path.home()), f'Yapılandırma ({filename});;Tüm dosyalar (*)')
        if not selected:
            return
        command = list(self._project_retry_command)
        if self.operation_app == 'generic-project':
            # Validate the user-provided file before re-running dependency installs.
            # Never display configuration values or place them in the operation log.
            try:
                from project_build_inputs import validate_selected_config
                required = getattr(self, '_required_project_fields', ())
                validate_selected_config(selected, required)
            except (OSError, UnicodeError, ValueError) as exc:
                QMessageBox.warning(self, 'Yapılandırma dosyası', str(exc))
                return
            if '--config-file' in command:
                index = command.index('--config-file')
                del command[index:index + 2]
            command.extend(['--config-file', selected])
            extra_env = None
        else:
            from teacher_public_env import read_public_values
            try:
                extra_env = read_public_values(selected)
            except (OSError, ValueError) as exc:
                QMessageBox.warning(self, 'Yapılandırma dosyası', str(exc))
                return
        self._launch(command, self.operation_description, workflow_stages=self._workflow_stage_plan,
                     extra_env=extra_env)

    def _launch(self, command, description, *, workflow_stages=None, extra_env=None):
        generic = len(command) > 1 and Path(command[1]) == ROOT / 'generic_exe.py'
        tool_diagnostics = len(command) > 1 and Path(command[1]) == ROOT / 'tool_check.py'
        if not (generic or tool_diagnostics) and not self._require_application():
            return
        if self.thread is not None:
            self.log.appendPlainText('Önce çalışan işlemin tamamlanmasını bekleyin.')
            return
        self._project_retry_command = tuple(command)
        self._required_project_file = None
        self._required_project_fields = ()
        self.result_input_button.hide()
        from operation_feedback import Feedback
        self.feedback = Feedback(OPERATION_STATE / 'operations.json')
        self.operation_app = ('generic-project' if generic else 'system-tools' if tool_diagnostics
                              else APPLICATIONS[self.app_choice.currentText()])
        try:
            self.feedback.start(self.operation_app, description)
        except ValueError as exc:
            self.log.appendPlainText(str(exc))
            return
        from safe_cancel_policy import can_cancel
        self._current_cancel_allowed = can_cancel(command, ROOT)
        self._workflow_cancel_file = None
        if len(command) > 1 and Path(str(command[1])) in {ROOT / 'workflow.py', ROOT / 'local_delivery.py', ROOT / 'generic_exe.py'}:
            import uuid
            self._workflow_cancel_file = OPERATION_STATE / ('cancel-' + uuid.uuid4().hex)
            command = list(command) + ['--cancel-file', str(self._workflow_cancel_file)]
            self._current_cancel_allowed = True
        # Check-only workflows deliberately produce no installer. Keep their
        # result distinct from a build with a missing output artifact.
        program = Path(str(command[1])).name if len(command) > 1 else ''
        self.operation_kind = ('source_check' if program == 'workflow.py' and '--check-only' in command else
                               'signed_package_review' if program == 'recovery_cli.py' and 'import-package' in command else
                               {'github_actions_import.py': 'actions_zip_import',
                                'actions_setup_review.py': 'actions_setup_review',
                                'signing_cli.py': 'local_sign',
                                'release_job_cli.py': 'managed_release_check'}.get(program))
        self._record_main_workflow = generic or program in {'workflow.py', 'local_delivery.py'}
        self._local_delivery_mode = program == 'local_delivery.py'
        self._local_delivery_build_only = self._local_delivery_mode and '--build-only' in command
        self._local_delivery_cleanup = self._local_delivery_mode and '--cleanup-source' in command
        self._candidate_draft_result = None
        self.operation_description = description
        self._workflow_stage_plan = tuple(workflow_stages or ())
        self.journal_stage_panel.hide()
        self._release_review_requested = '--release-review' in command
        self._local_source_receipt = None
        self._signing_evidence = None
        self._release_readiness = None
        self.operation_started_at = time.time()
        self.operation_description = description
        self.operation_log_lines = []
        self._summary_log_lines.clear()
        self._pending_log_lines.clear()
        self._log_flush_scheduled = False
        self.operation_output_dir = self._output_destination(self.operation_app)
        current_page = self.stage_stack.currentWidget()
        if current_page is not self.result_panel:
            self._operation_return_view = current_page, self.current_stage_title.text(), self.current_stage_hint.text()
        self.result_panel.setVisible(False)
        if current_page is self.result_panel:
            self._return_from_result()
        self.result_home_button.setVisible(False)
        self.work_surface.setVisible(True)
        self._update_workflow_visibility()
        self._update_primary_navigation_layout()
        self.stage_stack.setVisible(True)
        self._automatic_operation_active = self.usage_mode == 'automatic'
        if self._automatic_operation_active:
            self._reset_automatic_progress()
            self.automatic_action_grid.setVisible(True)
            self.automatic_progress_panel.setVisible(False)
            self._set_detail_log_visible(False)
            self.progress_status.setText('%0')
        else:
            self.automatic_progress_panel.setVisible(False)
            self.automatic_action_grid.setVisible(True)
        self.log.clear()
        start_line = 'Başlatılıyor: ' + description
        self.operation_log_lines.append(start_line)
        if not self._refresh_stage_journal():
            self._append_summary_log(start_line)
        if self.log_detail_visible:
            self.log.appendPlainText(start_line)
        self._set_operation_controls(False)
        self.operation_phase.setText('Başlatılıyor…')
        self.progress_stage_count.setText(f'0/{len(self._workflow_stage_plan)} aşama' if self._workflow_stage_plan else 'Hazırlanıyor')
        self.progress_operation_label.setText(description)
        self.operation_progress.setFormat('')
        self.operation_progress.setTextVisible(False)
        self.operation_progress.setRange(0, 100)
        self.operation_progress.setValue(0)
        self.operation_progress.setVisible(True)
        self.quick_status.setStyleSheet('')
        self.quick_status.setText('● İşlem sürüyor')
        self.quick_status.setToolTip(description)
        self._cancel_pending = False
        self._close_after_stop = False
        self._last_worker_activity = time.monotonic()
        self._idle_warning_issued = False
        self.cancel_button.setText('İşlemi durdur')
        self.cancel_button.setVisible(True)
        self.cancel_button.setEnabled(True)
        if not hasattr(self, '_operation_watchdog'):
            self._operation_watchdog = QTimer(self)
            self._operation_watchdog.setInterval(15000)
            self._operation_watchdog.timeout.connect(self._check_operation_activity)
        self._operation_watchdog.start()
        self.statusBar().clearMessage()  # Progress count is the persistent status text.
        self.thread = QThread(self)
        self.worker = PackageWorker(command)
        self.worker.extra_env = extra_env or {}
        self.worker.cancel_file = self._workflow_cancel_file
        self.worker.moveToThread(self.thread)
        self.thread.started.connect(self.worker.run)
        self.worker.line.connect(self._worker_line)
        self.worker.completed.connect(self._finished)
        self.worker.completed.connect(self.thread.quit)
        self.thread.finished.connect(self.worker.deleteLater)
        self.thread.finished.connect(self.thread.deleteLater)
        self.thread.finished.connect(self._clear_thread)
        self.thread.start()

    @Slot()
    def _cancel_safe_operation(self):
        if self.worker is None or self.thread is None:
            return
        if getattr(self, '_cancel_pending', False):
            self._confirm_force_stop()
            return
        if not getattr(self, '_current_cancel_allowed', False):
            choice = QMessageBox.question(
                self, 'Derleme veya kritik işlem sürüyor',
                'Bu işlem güvenli aşama sınırlarında durdurulamıyor. '
                'Zorla durdurmak eksik dosya veya yarım kalmış uzak işlem bırakabilir. '
                'Yalnızca bu uygulamanın başlattığı yerel alt süreçleri sonlandırmak istiyor musunuz?',
                QMessageBox.Yes | QMessageBox.No, QMessageBox.No)
            if choice == QMessageBox.Yes:
                return self._confirm_force_stop()
            return False
        try:
            self.worker.request_cancel()
        except OSError as exc:
            self._append_detailed_log('Durdurma kaydedilemedi: ' + str(exc))
            return False
        self._cancel_pending = True
        self.cancel_button.setText('Zorla sonlandır…')
        self._append_detailed_log('Durdurma istendi. Çalışan aşama bitene kadar bekleniyor; gerekirse onayla zorla sonlandırın.')
        self.operation_phase.setText('Durdurma bekleniyor…')
        return True

    def _confirm_force_stop(self):
        if self.worker is None:
            return False
        choice = QMessageBox.warning(
            self, 'Alt süreç ağacını sonlandır',
            'Bu işlem tarafından başlatılan tüm yerel alt süreçler zorla sonlandırılacak. '
            'Oluşmuş paket doğrulanmış kabul edilmeyecek. Devam edilsin mi?',
            QMessageBox.Yes | QMessageBox.No, QMessageBox.No)
        if choice != QMessageBox.Yes:
            return False
        self._cancel_pending = True
        self.cancel_button.setEnabled(False)
        self.cancel_button.setText('Sonlandırılıyor…')
        self._append_detailed_log('Kullanıcı onayıyla alt süreç ağacı zorla sonlandırılıyor.')
        # taskkill may block; run it OUTSIDE the Qt UI thread.
        threading.Thread(target=self._force_stop_background, daemon=True).start()
        return True

    def _force_stop_background(self):
        try:
            worker = self.worker
            if worker is not None:
                worker.force_stop()
        except (OSError, subprocess.TimeoutExpired) as exc:
            self._force_error = str(exc)
            worker = self.worker
            if worker is not None:
                worker.line.emit('HATA: Zorla sonlandırma başarısız: ' + str(exc))

    def _check_operation_activity(self):
        if self.thread is None or not self.thread.isRunning():
            self._operation_watchdog.stop()
            return
        silent_for = time.monotonic() - self._last_worker_activity
        if silent_for >= 120 and not self._idle_warning_issued:
            self._idle_warning_issued = True
            self.operation_log_lines.append(
                'UYARI: Son 120 saniyedir yeni çıktı yok. İşlem devam ediyor olabilir; '
                'Ayrıntılı günlükten inceleyebilir veya İşlemi durdur seçeneğini kullanabilirsiniz.')
            self.statusBar().showMessage('İşlemden 2 dakikadır çıktı alınamadı; durumu kontrol edin.')

    @Slot(str)
    def _worker_line(self, message):
        self._last_worker_activity = time.monotonic()
        self._idle_warning_issued = False
        self.operation_log_lines.append(message)
        if getattr(self, '_automatic_operation_active', False):
            self._record_automatic_progress(message)
        self._append_detailed_log(message)
        if message.startswith('CANDIDATE_DRAFT_VERIFIED='):
            try:
                candidate = json.loads(message.split('=', 1)[1])
                from common_job_workspace import validate
                from recovery_storage import read
                path, _ = validate(candidate['job'], self.operation_app)
                if (read(path / 'candidate-upload-verified.json') != candidate
                        or candidate.get('verified') is not True or candidate.get('draft') is not True
                        or candidate.get('published') is not False):
                    raise ValueError('Aday taslak kanıtı doğrulanamadı')
                self._candidate_draft_result = candidate
                self.operation_output_dir = path / 'output'
            except (ValueError, KeyError, OSError) as exc:
                self._append_detailed_log('Taslak sonuç kaydı okunamadı: ' + str(exc))
        if message.startswith('LOCAL_SOURCE_RECEIPT='):
            try:
                import json
                receipt = json.loads(message.split('=', 1)[1])
                if receipt.get('app') != self.operation_app or receipt.get('source_type') != 'local':
                    raise ValueError('Yerel kaynak kaydı uygulama profiliyle uyuşmuyor')
                self._local_source_receipt = receipt
                technologies = ', '.join(receipt.get('technology', {}).get('all', [])) or 'tanınmadı'
                self.operation_phase.setText('Yerel proje tanındı · ' + technologies)
                if self.usage_mode == 'automatic':
                    self.automatic_home_status.setText(
                        f'{receipt.get("application_name", self.operation_app)} · Yerel kaynak doğrulandı · {technologies}')
            except (ValueError, TypeError) as exc:
                self._local_source_receipt = None
                self._append_detailed_log('Yerel kaynak metadata doğrulanamadı: ' + str(exc))
        elif message.startswith('LOCAL_SOURCE_VERIFIED='):
            self.operation_phase.setText('Yerel kaynak kopyası doğrulandı')
        elif message.startswith('PACKAGE_REVIEW_STAGE='):
            stage = message.split('=', 1)[1]
            labels = {
                'found': 'Paket bulundu',
                'integrity': 'Dosya sağlamlığı doğrulanıyor',
                'integrity-verified': 'Dosya sağlamlığı doğrulandı',
                'signature': 'Güvenlik imzası kontrol ediliyor',
                'signature-check': 'Güvenlik imzası kontrol ediliyor',
                'previous-evidence': 'Önceki işlem kanıtları inceleniyor',
                'resume-sign': 'Doğrulanmış imza aşaması sürdürülüyor',
                'resume-verify': 'Devam edilen imza doğrulanıyor',
            }
            self.operation_phase.setText(labels.get(stage, 'Paket kanıtları kontrol ediliyor'))
        elif message.startswith('PACKAGE_REVIEW_STAGE='):
            stage = message.split('=', 1)[1]
            labels = {'found': 'Paket bulundu', 'integrity': 'Dosya sağlamlığı doğrulanıyor',
                      'integrity-verified': 'Dosya sağlamlığı doğrulandı',
                      'signature': 'Güvenlik imzası kontrol ediliyor',
                      'signature-check': 'Güvenlik imzası kontrol ediliyor',
                      'previous-evidence': 'Önceki işlem kanıtları inceleniyor'}
            self.operation_phase.setText(labels.get(stage, 'Paket kanıtları kontrol ediliyor'))
        elif message == 'SIGNING_STAGE=key-check':
            self.operation_phase.setText('Güvenlik anahtarı kontrol ediliyor')
        elif message.startswith('SIGNING_STAGE=key-verified:'):
            self.operation_phase.setText('Güvenlik anahtarı doğrulandı')
        elif message == 'SIGNING_STAGE=signing':
            self.operation_phase.setText('Kurulum dosyası imzalanıyor')
        elif message == 'SIGNING_STAGE=integrity-check':
            self.operation_phase.setText('Dosyanın sağlamlığı doğrulanıyor')
        elif message == 'SIGNING_STAGE=verified':
            self.operation_phase.setText('Güvenlik kontrolü tamamlandı')
        elif message.startswith('AUTO_SIGNING_EVIDENCE='):
            try:
                import json
                evidence = json.loads(message.split('=', 1)[1])
                if (evidence.get('app') != self.operation_app or evidence.get('status') != 'verified'
                        or evidence.get('published') is not False
                        or evidence.get('package_signature_verified') is not True
                        or evidence.get('manifest_signature_verified') is not True):
                    raise ValueError('İmza doğrulama sonucu uygulama profiliyle uyuşmuyor')
                self._signing_evidence = evidence
                self.operation_phase.setText('Güvenlik kontrolü tamamlandı')
            except (ValueError, TypeError) as exc:
                self._signing_evidence = None
                self._append_detailed_log('İmza kanıtı doğrulanamadı: ' + str(exc))
        elif message.startswith('AUTO_SIGNING_UNAVAILABLE='):
            try:
                import json
                evidence = json.loads(message.split('=', 1)[1])
                if (evidence.get('app') == self.operation_app
                    and evidence.get('status') in {'unsupported', 'skipped'}):
                    self._signing_evidence = evidence
                    self._append_detailed_log('İmza durumu: ' + str(evidence.get('reason') or 'desteklenmiyor'))
            except (ValueError, TypeError):
                self._signing_evidence = None
        elif (message.startswith('AUTO_RELEASE_READINESS=')
              and getattr(self, '_release_review_requested', False)):
            try:
                import json
                report = json.loads(message.split('=', 1)[1])
                required = {'identity', 'source', 'tests', 'build', 'artifact', 'signature',
                            'manifest', 'windows-test', 'target'}
                keys = {item.get('key') for item in report.get('checks', [])
                        if isinstance(item, dict)}
                if (report.get('schema') != 1 or report.get('app') != self.operation_app
                        or report.get('published') is not False
                        or report.get('publication_authorized') is not False
                        or keys != required
                        or type(report.get('ready_for_approval')) is not bool
                        or report.get('ready_for_approval') and
                        (report.get('reasons') or any(item.get('status') != 'verified'
                                                     for item in report['checks']))):
                    raise ValueError('Yayın öncesi raporu uygulama veya yetki profiliyle uyuşmuyor')
                self._release_readiness = report
                self.operation_phase.setText('Yayın öncesi kanıtlar değerlendirildi')
                if report.get('reasons'):
                    self._append_detailed_log('Yayın öncesi teknik ayrıntılar: ' +
                                              ' · '.join(map(str, report['reasons'])))
            except (ValueError, TypeError, AttributeError) as exc:
                self._release_readiness = None
                self._append_detailed_log('Yayın öncesi raporu doğrulanamadı: ' + str(exc))
        from operation_stages import stage_from_line
        phase = stage_from_line(message)
        if phase:
            self.operation_phase.setText(phase)
        import re
        explicit_progress = re.search(r'(?<!\d)(100|[1-9]?\d)\s*%', message)
        if explicit_progress and (message.startswith(('İlerleme:', 'Progress:', 'İndirme:'))):
            value = int(explicit_progress.group(1))
            self.operation_phase.setText(f'İşlem bildirimi: %{value} (uygulama tarafından raporlandı)')
        stage_match = re.fullmatch(r'\[(\d+)\]\s+(.+)', message.strip())
        if (stage_match or message.startswith(('FINAL_OUTPUT_VERIFIED=',
                                               'PACKAGE_REVIEW_STAGE=integrity-verified'))):
            self._refresh_stage_journal()
        if stage_match and self._workflow_stage_plan:
            number = int(stage_match.group(1))
            total = len(self._workflow_stage_plan)
            from operation_result_summary import stage_summary
            stages = stage_summary(self.operation_log_lines, None, self._workflow_stage_plan)
            current = next((stage for stage in stages if stage['number'] == number), None)
            if current:
                self.operation_phase.setText(current['title'])
                # Stage counter and percentage are updated centrally.
        match = re.fullmatch(r'VERSION_SUGGESTION=(\d+\.\d+\.\d+)', message)
        if match and self.operation_app == APPLICATIONS.get(self.app_choice.currentText()):
            self.version.setText(match.group(1))
        from release_session_bridge import job_from_worker_line, adopt_job
        created_job = job_from_worker_line(message)
        if created_job:
            try:
                self._release_session = adopt_job(self._release_session, created_job, self.operation_app)
                if getattr(self, '_local_delivery_mode', False):
                    self.operation_output_dir = Path(created_job) / 'output'
                if hasattr(self, 'recovery_panel'):
                    self.recovery_panel.job.setText(self._release_session['job'])
                if self.operation_app == SELF_APP:
                    return
                self.release_notice.setText('Yayın işi otomatik devralındı: ' +
                                            Path(created_job).name + ' · Her yayın adımı yeniden doğrulanır.')
                self._append_detailed_log('Yönetilen yayın işi seçildi; tekrar klasör aramanız gerekmiyor.')
            except (ValueError, OSError, KeyError) as exc:
                self._append_detailed_log('Yayın işi devralınamadı: ' + str(exc))

    @Slot(int)
    def _finished(self, result):
        if hasattr(self, '_operation_watchdog'):
            self._operation_watchdog.stop()
        self.cancel_button.setEnabled(False)
        self_archive = None
        if result == 0 and self.operation_app == 'generic-project':
            try:
                from generic_exe import verify_result
                line = next(line for line in reversed(self.operation_log_lines)
                            if line.startswith('FINAL_OUTPUT_VERIFIED='))
                package = verify_result(json.loads(line.split('=', 1)[1]))
                self_archive = str(package)
                self.operation_output_dir = package.parent
            except (OSError, ValueError, KeyError, StopIteration) as exc:
                result = 1
                self.operation_log_lines[:] = [line for line in self.operation_log_lines
                                              if not line.startswith('FINAL_OUTPUT_VERIFIED=')]
                self.operation_log_lines.append('Paket yeniden doğrulanamadı: ' + str(exc))
        if result == 0 and self.operation_app == SELF_APP and getattr(self, '_local_delivery_build_only', False):
            try:
                from common_job_workspace import validate, state
                from common_artifact_receipt import verify
                job, _ = validate(self._release_session.get('job') or '', SELF_APP)
                built = state(job)['steps']['build']
                package = job / 'output' / built['artifact']
                verify(package, built['receipt'])
                self_archive = str(package)
                self.operation_output_dir = package.parent
            except (OSError, ValueError, KeyError) as exc:
                result = 1
                self.operation_log_lines[:] = [line for line in self.operation_log_lines
                                              if not line.startswith('FINAL_OUTPUT_VERIFIED=')]
                self.operation_log_lines.append('Paket bütünlüğü yeniden doğrulanamadı: ' + str(exc))
        self._finish_automatic_progress(result)
        if hasattr(self, 'feedback'):
            self.feedback.finish(self.operation_app, result)
        if hasattr(self, 'recovery_panel'):
            self.recovery_panel.refresh_job_status()
        message = ('Tamamlandı' if result == 0 else 'Kullanıcı tarafından durduruldu' if result == 130 else f'Hata (kod {result})')
        if self.usage_mode == 'automatic':
            self.operation_progress.setRange(0, 100)
            self.operation_progress.setTextVisible(False)
            self.progress_status.setText('Tamamlandı' if result == 0 else
                                         'Durduruldu' if result == 130 else 'Başarısız')
            self.automatic_progress_panel.setVisible(False)
        else:
            self.progress_status.setText(message)
            self.operation_progress.setRange(0, 100)
        if not self._workflow_stage_plan:
            self.progress_stage_count.clear()
        self.operation_phase.setText(
            'Sonuç hazırlandı' if result == 0 else
            'İşlem durduruldu' if result == 130 else
            'Başarısız aşama')
        self.quick_status.setText('● Başarılı' if result == 0 else '● Durduruldu' if result == 130 else '● Hata')
        self.quick_status.setToolTip(message)
        if self._workflow_stage_plan:
            self.statusBar().clearMessage()
        else:
            self.statusBar().showMessage(message)
        if self.usage_mode != 'automatic' or self.log_detail_visible:
            self._append_detailed_log('')
        from operation_result_summary import (recent_artifact, result_text, stage_summary,
                              append_stage_summary, automatic_result_text)
        output_dir = getattr(self, 'operation_output_dir', self._output_destination(self.operation_app))
        artifact = self_archive or (recent_artifact(output_dir, getattr(self, 'operation_started_at', time.time()))
                    if result == 0 and self.operation_app != 'system-tools' else None)
        candidate = getattr(self, '_candidate_draft_result', None)
        if result == 0 and candidate:
            try:
                from common_job_workspace import validate, state
                from common_artifact_receipt import verify
                job, _ = validate(candidate['job'], self.operation_app)
                built = state(job)['steps']['build']
                checked = job / 'output' / built['artifact']
                verify(checked, built['receipt'])
                artifact = str(checked)
            except (OSError, ValueError, KeyError) as exc:
                self._append_detailed_log('Paket bütünlüğü yeniden doğrulanamadı: ' + str(exc))
        workflow_stages = getattr(self, '_workflow_stage_plan', ())
        stage_results = stage_summary(getattr(self, 'operation_log_lines', ()), result, workflow_stages)
        if getattr(self, '_release_review_requested', False) and (
            getattr(self, '_release_readiness', None) is None):
            from auto_release_readiness import blocked_report
            self._release_readiness = blocked_report(
            self.operation_app, '',
            'Paketleme/kanıt incelemesi tamamlanmadı; yayın uygunluğu doğrulanmadı.')
        # Main workflow results join the same persistent queue/history as queue-tab
        # operations.  Never execute any pending queued action here.
        if getattr(self, '_record_main_workflow', False):
            try:
                from common_operation_queue import OperationQueue
                from operation_history import OperationHistory
                queue = OperationQueue(self._queue_dialog.queue.path)
                is_source = getattr(self, 'operation_kind', None) == 'source_check'
                workspace_notice = next((line.split(': ', 1)[1] for line in self.operation_log_lines
                                         if line.startswith('Başarısız çalışma alanı yeniden deneme için korundu: ')), '')
                cleanup_status = next((line.split(';', 1)[0].split('=', 1)[1]
                                       for line in self.operation_log_lines
                                       if line.startswith('WORKSPACE_CLEANUP=')), '')
                cleanup_workspace = next((line.split('workspace path: ', 1)[1].split(';', 1)[0]
                                          for line in self.operation_log_lines
                                          if line.startswith('WORKSPACE_CLEANUP=')
                                          and 'workspace path: ' in line), '')
                source_commit = next((line.split(': ', 1)[1] for line in self.operation_log_lines
                                      if line.startswith('GitHub commit doğrulandı: ')), '')
                source_receipt = getattr(self, '_local_source_receipt', None)
                signing_evidence = getattr(self, '_signing_evidence', None)
                release_readiness = getattr(self, '_release_readiness', None)
                stage_detail = ' / '.join(f'{item["number"]}:{item["status"]}' for item in stage_results)
                details = []
                if workspace_notice:
                    details.append('Yeniden deneme alanı: ' + workspace_notice)
                elif cleanup_workspace:
                    details.append('Temizlik başarısız çalışma alanı: ' + cleanup_workspace)
                if cleanup_status:
                    details.append('Geçici çalışma alanı temizliği: ' + cleanup_status)
                if release_readiness:
                    details.append('Yayın onay hazırlığı: ' +
                                   ('hazır' if release_readiness.get('ready_for_approval') else 'kapalı'))
                    if release_readiness.get('reasons'):
                        details.append('Yayın engelleri: ' + '; '.join(release_readiness['reasons']))
                if source_commit:
                    details.append('Kaynak commit: ' + source_commit)
                if source_receipt:
                    details.append('Yerel kaynak: ' + ','.join(source_receipt.get('technology', {}).get('all', []))
                                   + ' · sha256 ' + source_receipt.get('source_sha256', '')[:12])
                if stage_detail:
                    details.append('Aşamalar: ' + stage_detail)
                candidate = getattr(self, '_candidate_draft_result', None)
                if candidate:
                    details.append('Doğrulanmış GitHub aday taslağı: ' + candidate['url'])
                queue_stages = (['source-and-version-check'] if is_source else
                                [f'workflow-stage-{item["number"]}' for item in stage_results] or
                                ['source-check', 'tests', 'package'])
                job_id = queue.record_external_result(
                    self.operation_app,
                    'main-source-check' if is_source else 'main-local-source-cleanup'
                    if getattr(self, '_local_delivery_cleanup', False) else 'main-local-candidate-build'
                    if getattr(self, '_local_delivery_build_only', False) else 'main-local-candidate-draft'
                    if getattr(self, '_local_delivery_mode', False) else 'main-local-test-package',
                    result == 0,
                    queue_stages,
                    detail=' · '.join(details) or ('Ana iş akışı tamamlandı' if result == 0 else 'Ana iş akışı başarısız'),
                    error=message, cancelled=result == 130,
                    source_evidence=source_receipt, signing_evidence=signing_evidence)
                if result == 0 and not is_source and artifact:
                    history = OperationHistory(queue.path)
                    history.record_file(job_id, artifact)
                    if signing_evidence and signing_evidence.get('status') == 'verified':
                        for file_path in signing_evidence.get('evidence_files', []):
                            history.record_file(job_id, file_path)
                self._queue_dialog.refresh()
                self._history_page_widget.refresh()
            except (OSError, ValueError, KeyError) as exc:
                self._append_detailed_log('İşlem geçmişine kanıt kaydedilemedi: ' + str(exc))
        # Results are recorded once in the bottom log; no duplicate top panel.
        signing_evidence = getattr(self, '_signing_evidence', None)
        release_readiness = getattr(self, '_release_readiness', None)
        if self.operation_app == 'system-tools':
            summary = '\n'.join(line for line in self.operation_log_lines if line.startswith(('[VAR]', '[EKSİK]')))
            if not summary:
                summary = 'Araç durumu alınamadı. Ayrıntılar için günlüğü büyütün.'
        elif self.usage_mode == 'automatic':
            summary = automatic_result_text(
                application=('Seçilen proje' if self.operation_app == 'generic-project' else self.app_choice.currentText()),
                version=('' if self.operation_app == 'generic-project' else
                         release_readiness.get('version') if release_readiness else
                         self.version.text().strip()),
                operation=getattr(self, 'operation_description', 'Otomatik işlem'),
                exit_code=result,
                messages=getattr(self, 'operation_log_lines', ()),
                artifact=artifact,
                signing_evidence=signing_evidence,
                release_readiness=release_readiness)
        else:
            summary = result_text(result, output_dir, artifact, getattr(self, 'operation_kind', None))
            summary = append_stage_summary(summary, getattr(self, 'operation_log_lines', ()), result,
                                          workflow_stages)
            if signing_evidence and signing_evidence.get('status') in {'unsupported', 'skipped'}:
                summary += '\n\nİmza: ' + str(signing_evidence.get('reason') or 'oluşturulmadı; paket imzasız adaydır.')
            elif signing_evidence and signing_evidence.get('status') == 'verified':
                summary += ('\n\nİmza ve updater manifesti bağımsız doğrulandı. '
                            'Bu sonuç Windows Authenticode imzası veya resmî yayın anlamına gelmez.')
            if release_readiness:
                from auto_release_readiness import format_report
                summary += '\n\n' + format_report(release_readiness)
        candidate = getattr(self, '_candidate_draft_result', None)
        if result == 0 and getattr(self, '_local_delivery_cleanup', False):
            summary = ('GitHub aday dosyaları yeniden indirilip doğrulandı.\n'
                       'Yalnız yönetilen işin geçici kaynak kopyası temizlendi.\n'
                       'Özgün proje, derlenen paket ve doğrulama kanıtları korundu. Resmî yayın yapılmadı.')
        if result == 0 and candidate:
            summary += ('\n\nGitHub aday taslağının dosyaları yeniden indirilip doğrulandı.\n'
                        + candidate['url'] + '\nBu TEST adayıdır; imza veya resmî yayın onayı değildir.')
        if result not in (0, 130) and self.operation_app == 'generic-project':
            messages = self.operation_log_lines
            reason = next((line.removeprefix('PAKET_HATASI=') for line in reversed(messages)
                           if line.startswith('PAKET_HATASI=')), '')
            if not reason:
                reason = next((line.strip() for line in reversed(messages) if line.strip()),
                              'Paketleme komutundan ayrıntı alınamadı.')
            summary = 'İşlemin durma nedeni: ' + reason + '\n\n' + summary
            if not self._workflow_stage_plan:
                self._append_summary_log(reason)
        if result not in (0, 130):
            for line in reversed(self.operation_log_lines):
                if self.operation_app == 'generic-project' and line.startswith('PROJECT_INPUT_REQUIRED='):
                    try:
                        request = json.loads(line.split('=', 1)[1])
                        from project_build_inputs import TEMPLATES
                        if request['filename'] in TEMPLATES.values():
                            self._required_project_file = request['filename']
                            self._required_project_fields = tuple(request.get('fields', ()))
                    except (ValueError, TypeError, KeyError):
                        pass
                    break
                if self.operation_app == 'ogretmen-asistani' and 'eksik genel yapılandırma:' in line:
                    self._required_project_file = '.env.local'
                    break
        if self._required_project_file:
            filename = self._required_project_file
            fields = getattr(self, '_required_project_fields', ())
            field_note = ('\nGerekli alanlar: ' + ', '.join(fields)) if fields else ''
            summary = (f'Bu proje için {filename} dosyası gerekli.{field_note}\n'
                       'Dosyayı seçerek tekrar deneyin. Dosya değerleri günlüğe yazılmaz.\n\n' + summary)
            self.result_input_button.setText(f'{filename} dosyasını seç ve tekrar dene')
            self.result_input_button.show()
        self.result_description.setPlainText(summary)
        self.result_heading.setText('İşlem sonucu' if result == 0 else
                        'İşlem durduruldu' if result == 130 else
                        'İşlem tamamlanamadı')
        self.result_folder_button.setVisible(result == 0 and artifact is not None)
        self.work_surface.show()
        self.stage_stack.show()
        self._update_workflow_visibility()
        if self.operation_app == 'system-tools':
            self.tools_report.setPlainText(summary)
            self._refresh_prechecks()
            if self.stage_stack.currentWidget() is not self.settings_page:
                self._settings_return_stage = self.stage_stack.currentIndex()
                self._settings_snapshot = self._settings_form_values()
                self._select_stage(self.stage_stack.indexOf(self.settings_page))
            self.settings_tabs.setCurrentWidget(self.tools_tab)
            self.automatic_progress_panel.hide()
        else:
            self.result_home_button.show()
            self.stage_stack.setCurrentWidget(self.result_panel)
            self.current_stage_title.setText('İşlem sonucu')
            self.current_stage_hint.setText('')
            for button, _ in self.stage_panels:
                button.setChecked(False)
        final_detail = message + '\n' + self.result_description.toPlainText()
        self.operation_log_lines.extend(('', final_detail))
        if not self._refresh_stage_journal(result):
            self._append_summary_log(message)
        if self.log_detail_visible:
            self._append_detailed_log('')
            self._append_detailed_log(final_detail)
            self._flush_detailed_log()
            cursor = self.log.textCursor()
            cursor.movePosition(QTextCursor.End)
            cursor.select(QTextCursor.BlockUnderCursor)
            fmt = QTextCharFormat()
            fmt.setForeground(QColor('#48d597' if result == 0 else '#f87171'))
            cursor.mergeCharFormat(fmt)
            self.log.setTextCursor(cursor)
            self.log.ensureCursorVisible()
        self.quick_status.setStyleSheet('color: #48d597;' if result == 0 else 'color: #f87171;')
        # Thread cleanup completes in _clear_thread. Keep all start buttons
        # locked until Qt has actually finished the worker thread.

    def _set_operation_controls(self, enabled):
        """One source of truth for buttons and project identity during a job."""
        if not enabled:
            self._operation_control_states = [
                (w, w.isEnabled()) for w in self.findChildren(QWidget)
                if isinstance(w, (QPushButton, QToolButton, QComboBox, QLineEdit, QCheckBox))
                and w is not self.cancel_button]
            for control, _ in self._operation_control_states:
                if control not in (self.detail_log_toggle, self.log_copy, self.log_clear, self.log_toggle):
                    control.setEnabled(False)
        names = (
            'go', 'sync_button', 'source_check_button', 'automate', 'tools_button', 'github_status_button', 'github_check_button', 'runner_button',
            'runner_ready_button', 'runner_plan_button', 'runner_bundle_button',
            'runner_stage_button', 'runner_install_button', 'runner_registration_button',
            'workflow_ready_button', 'workflow_policy_button', 'live_preflight_button',
            'job_plan_button', 'monitor_button', 'candidate_review_button',
            'candidate_bridge_button', 'candidate_sign_button', 'install_button',
        )
        for name in names:
            getattr(self, name).setEnabled(enabled)
        for name in ('automatic_github_source_button', 'automatic_local_source_button',
                     'automatic_source_browse'):
            if hasattr(self, name):
                getattr(self, name).setEnabled(enabled)
        if hasattr(self, 'automatic_action_grid'):
            self.automatic_action_grid.setEnabled(enabled)
        for name in ('app_choice', 'category_choice', 'local_mode_button', 'actions_mode_button'):
            getattr(self, name).setEnabled(enabled)
        if enabled:
            from catalog import APPLICATIONS as builtins
            custom = self.app_choice.currentText() not in APPLICATIONS or self.current_app() not in builtins.values()
            self.go.setEnabled(not custom)
            self.automate.setEnabled(True)
            self.source_check_button.setEnabled(not custom)
            for control, was_enabled in getattr(self, '_operation_control_states', []):
                control.setEnabled(was_enabled)
            self._operation_control_states = []

    @Slot()
    def _clear_thread(self):
        cancel_file = getattr(self, '_workflow_cancel_file', None)
        if cancel_file is not None:
            try:
                cancel_file.unlink(missing_ok=True)
            except OSError:
                pass
        self.thread = None
        self.worker = None
        self._current_cancel_allowed = False
        self._cancel_pending = False
        self.cancel_button.setText('İşlemi durdur')
        self.cancel_button.setVisible(False)
        self._set_operation_controls(True)
        if getattr(self, '_close_after_stop', False):
            self._close_after_stop = False
            QTimer.singleShot(0, self.close)

    def closeEvent(self, event):
        if self.thread is not None and self.thread.isRunning():
            dialog = QMessageBox(self)
            dialog.setWindowTitle('İşlem devam ediyor')
            dialog.setText('Paketleme veya test işlemi henüz bitmedi.')
            dialog.setInformativeText('Uygulamayı güvenle kapatmak için işlemi durdurmayı isteyin. '
                                      'Durdurulamayan işler için ayrıca onay gerekir.')
            stay = dialog.addButton('Çalışmaya devam et', QMessageBox.RejectRole)
            stop = dialog.addButton('Durdur ve kapat', QMessageBox.AcceptRole)
            dialog.setDefaultButton(stay)
            dialog.exec()
            if dialog.clickedButton() == stop and self._cancel_safe_operation():
                self._close_after_stop = True
            event.ignore()
            return
        super().closeEvent(event)

    def _toggle_theme(self):
        """Switch appearance without changing the saved default preference."""
        self.theme.setCurrentIndex(1 - self.theme.currentIndex())

    def _apply_theme(self):
        dark = self.theme.currentIndex() == 0
        self.theme_toggle.setText('')
        from visual_identity import icon as identity_icon
        self.theme_toggle.setIcon(identity_icon('sun', '#FBBF24' if dark else '#2563EB'))
        self.theme_toggle.setToolTip('Açık temaya geç' if dark else 'Koyu temaya geç')
        github_mark = ROOT / 'assets' / ('github-light.png' if dark else 'github-dark.png')
        self.github_login_button.setIcon(QIcon(str(github_mark)))
        self.github_source_button.setIcon(QIcon(str(github_mark)))
        if hasattr(self, 'automatic_github_source_button'):
            self.automatic_github_source_button.setIcon(QIcon(str(github_mark)))
        self.github_logo.setPixmap(QIcon(str(github_mark)).pixmap(19, 19))
        bg, surface, foreground, muted, accent, border, sidebar, hover = (
            ('#0d1421', '#161f2f', '#eff4fb', '#94a5bc', '#478fd7', '#2c394e', '#111b2c', '#253650') if dark else
            ('#f3f5f9', '#ffffff', '#19293b', '#64748b', '#266bb1', '#dfe5ed', '#ffffff', '#ebf2fa'))
        button_hover, button_press = ('#252c37', '#313945') if dark else ('#f1f2f4', '#e3e6ea')
        check_icon = (ROOT / 'assets' / 'checkbox_checked.png').as_posix()
        combo_arrow = (ROOT / 'assets' / ('combo-chevron-dark.png' if dark else 'combo-chevron-light.png')).as_posix()
        self.setStyleSheet(f'''
            QMainWindow, QWidget {{ background: {bg}; color: {foreground}; font-family: "Segoe UI"; font-size: 13px; }}
            QFrame#sidebar, QFrame#workSurface, QFrame#primaryNavigation {{ background: {surface}; border: 1px solid {border}; border-radius: 13px; }}
            QPushButton#primaryNavigationButton {{ text-align: left; padding: 8px 10px; border: 1px solid transparent; border-radius: 7px; background: transparent; color: {foreground}; }}
            QPushButton#compactNavigationButton {{ padding: 7px 13px; font-weight: 600; }}
            QPushButton#primaryNavigationButton:hover {{ background: {hover}; }}
            QPushButton#primaryNavigationButton:checked {{ background: {hover}; border-color: {accent}; font-weight: 600; }}
            QFrame#sidebar {{ background: {sidebar}; }}
            QTabWidget::pane {{ border: none; background: {surface}; }}
            QTabBar::tab {{ background: {sidebar}; color: {foreground};
                border: 1px solid {border}; border-radius: 8px; padding: 8px 12px; margin: 2px 4px 6px 0; }}
            QTabBar::tab:hover {{ background: {hover}; }}
            QTabBar::tab:selected {{ background: {hover}; border-color: {accent}; font-weight: 600; }}
            QWidget#stageContent {{ background: transparent; }}
            QScrollArea#stagePageScroll > QWidget > QWidget {{ background: transparent; }}
            QScrollArea#stagePageScroll {{ background: transparent; border: none; }}
            QScrollArea#sidebarScroll {{ background: transparent; border: none; }}
            QWidget#sidebarNavigation {{ background: transparent; }}
            QLabel {{ background: transparent; border: none; }}
            QCheckBox {{ background: transparent; border: none; spacing: 10px; padding: 6px 4px; }}
            QCheckBox::indicator {{ width: 18px; height: 18px; border: 1px solid {muted}; border-radius: 4px; background: {surface}; }}
            QCheckBox::indicator:unchecked:hover {{ border-color: {accent}; background: {hover}; }}
            QCheckBox::indicator:checked {{ border: 1px solid {accent}; background: {accent}; image: url("{check_icon}"); }}
            QCheckBox::indicator:disabled {{ border-color: {border}; background: {bg}; }}
            QCheckBox:disabled {{ color: {muted}; }}
            QLabel#installPathHint {{ background: {hover}; color: {muted}; border: 1px solid {border}; border-radius: 8px; padding: 12px 14px; }}
            QLabel#buildCapabilityHint {{ background: transparent; color: {muted}; padding: 3px 2px 8px 2px; }}
            QLabel#heading {{ font-size: 25px; font-weight: 700; }}
            QPushButton#themeToggleButton {{ background: {surface}; color: {foreground}; border: 1px solid {border}; border-radius: 9px; font-size: 21px; font-weight: 600; padding: 0px; }}
            QPushButton#themeToggleButton:hover {{ background: {button_hover}; }}
            QLabel#pageTitle {{ font-size: 20px; font-weight: 700; }}
            QLabel#subtitle {{ color: {muted}; font-size: 12px; }}
            QLabel#sectionEyebrow {{ color: {muted}; font-size: 11px; font-weight: 700; padding: 4px 8px; }}
            QLabel#environmentBadge {{ color: {accent}; font-size: 11px; font-weight: 700; padding: 9px 14px; background: {surface}; border: 1px solid {border}; border-radius: 9px; }}
            QLineEdit, QComboBox, QPlainTextEdit {{ background: {surface}; color: {foreground}; border: 1px solid {border}; border-radius: 7px; padding: 8px; selection-background-color: {accent}; }}
            QMenu {{ background: {surface}; color: {foreground}; border: 1px solid {border}; padding: 4px; }}
            QMenu::item {{ padding: 7px 12px; }}
            QMenu::item:selected {{ background: {accent}; color: white; }}
            QComboBox {{ combobox-popup: 0; }}
            QComboBoxPrivateContainer {{ background: {surface}; border: 1px solid {border}; }}
            QComboBox QAbstractItemView, QListView {{ background-color: {surface}; color: {foreground}; border: 1px solid {border}; selection-background-color: {accent}; selection-color: white; outline: none; }}
            QListView::item:selected {{ background: {accent}; color: white; }}
            QListView::item:disabled {{ color: {muted}; }}
            QComboBox::drop-down {{ subcontrol-origin: padding; subcontrol-position: top right; width: 28px; border: 0; border-top-right-radius: 7px; border-bottom-right-radius: 7px; background: {hover}; }}
            QComboBox::drop-down:hover {{ background: {border}; }}
            QComboBox::down-arrow {{ image: url("{combo_arrow}"); width: 13px; height: 9px; }}
            QComboBox QAbstractItemView::item {{ min-height: 30px; padding: 5px 8px; }}
            QComboBox QAbstractItemView::item:disabled {{ color: {muted}; }}
            QLineEdit:focus, QComboBox:focus, QPlainTextEdit:focus {{ border-color: {accent}; }}
            QPushButton, QToolButton {{ background: {surface}; color: {foreground}; border: 1px solid {border}; border-radius: 7px; font-weight: 600; padding: 10px 14px; }}
            QPushButton:hover:enabled, QToolButton:hover:enabled {{ background: {button_hover}; }}
            QPushButton:pressed:enabled, QToolButton:pressed:enabled {{ background: {button_press}; }}
            QPushButton:disabled, QToolButton:disabled {{ background: {bg}; color: {muted}; }}
            QPushButton#logStopButton {{ color: {'#ff9ca6' if dark else '#a72132'}; border: 1px solid {'#864457' if dark else '#efbdc5'}; padding: 6px 10px; font-size: 12px; }}
            QPushButton#logUtilityButton, QPushButton#logToggleButton {{ padding: 6px 10px; font-size: 12px; }}
            QPushButton#workflowModeButton {{ padding: 8px 10px; }}
            QPushButton#workflowModeButton:checked:enabled {{ background: {accent}; color: white; border: 1px solid {accent}; }}
            QLabel#automaticAppName {{ color: {foreground}; font-size: 15px; font-weight: 700; }}
            QPushButton#automaticActionCard {{ background: {surface}; color: {foreground}; border: 1px solid {border}; border-radius: 8px; text-align: left; padding: 11px 12px; }}
            QPushButton#automaticActionCard:hover:enabled {{ background: {button_hover}; }}
            QPushButton#automaticActionCard:disabled {{ background: {bg}; color: {muted}; border-color: {border}; }}
            QFrame#operationJournal {{ background: {surface}; border: 1px solid {border}; border-radius: 8px; }}
            QFrame#automaticProgressPanel, QPlainTextEdit#operationJournalText {{ background: {surface}; border: none; }}
            QFrame#journalStagePanel {{ background: {bg}; border: 1px solid {border}; border-radius: 8px; }}
            QLabel#journalStageHeading {{ color: {foreground}; font-size: 10px; font-weight: 700; padding: 0px 4px; }}
            QLabel#journalStageRow {{ color: {muted}; font-family: 'Segoe UI'; font-size: 11px; padding: 1px 6px; border: 1px solid transparent; border-radius: 4px; margin: 0; }}
            QLabel#journalStageRow[stageStatus='Tamamlandı'] {{ background: {'#122a21' if dark else '#e8f7ef'}; border-color: {'#1d4f3a' if dark else '#c4e8d3'}; color: {'#61d8a5' if dark else '#176443'}; font-weight: 700; }}
            QLabel#journalStageRow[stageStatus='Çalışıyor'] {{ background: {'#203954' if dark else '#dcecfb'}; border-color: {'#2f567c' if dark else '#b7d2ef'}; color: {foreground}; font-weight: 700; }}
            QLabel#journalStageRow[stageStatus='Başarısız'] {{ background: {'#492a35' if dark else '#fde9e9'}; border-color: {'#70404e' if dark else '#f4c4cb'}; color: {'#ff9ca6' if dark else '#a72132'}; font-weight: 700; }}
            QLabel#journalStageRow[stageStatus='Durduruldu'] {{ background: {'#3d3422' if dark else '#fff2db'}; border-color: {'#5d4d31' if dark else '#edd7a6'}; color: {'#ffd48a' if dark else '#8a5a12'}; font-weight: 700; }}
            QLabel#journalStageRow[stageStatus='Bekliyor'] {{ background: {'#111827' if dark else '#f5f7fa'}; border-color: {border}; color: {muted}; }}
            QLabel#journalStageRow[stageStatus='Atlandı'] {{ background: {'#171d28' if dark else '#f5f6f8'}; border-color: {border}; color: {muted}; }}
            QLabel#automaticProgressTitle {{ color: {foreground}; font-weight: 700; padding: 2px 4px; }}
            QLabel#automaticProgressRow {{ color: {muted}; padding: 1px 4px; font-size: 11px; }}
            QLabel#operationProgressApp {{ color: {foreground}; font-size: 13px; font-weight: 700; }}
            QLabel#operationProgressCount {{ color: {muted}; font-size: 11px; font-weight: 600; min-width: 110px; }}
            QLabel#operationProgressStatus {{ color: {accent}; font-size: 16px; font-weight: 800; min-width: 52px; }}
            QLabel#operationProgressStatus[progressState='failed'] {{ color: {'#ff8294' if dark else '#bb263d'}; }}
            QLabel#operationProgressStatus[progressState='finished'] {{ color: {'#4adea4' if dark else '#15764e'}; }}
            QProgressBar#operationProgress {{ background: {bg}; border: 1px solid {border}; border-radius: 5px; min-height: 9px; max-height: 10px; text-align: center; }}
            QProgressBar#operationProgress::chunk {{ background: {accent}; border-radius: 4px; }}
            QProgressBar#operationProgress[progressState='failed']::chunk {{ background: {'#c94156' if dark else '#dc3545'}; }}
            QProgressBar#operationProgress[progressState='finished']::chunk {{ background: {'#2bc48a' if dark else '#188b60'}; }}
            QPlainTextEdit#operationResultDescription {{ background: {surface}; color: {foreground}; border: none; padding: 2px; font-family: "Segoe UI"; font-size: 13px; }}
            QFrame#modeSwitch {{ background: transparent; border: none; }}
            QPushButton#stageHeader {{ text-align: left; padding: 12px 10px; background: {surface}; color: {foreground}; border-radius: 8px; border: 1px solid {border}; font-weight: 600; }}
            QPushButton#stageHeader:hover {{ color: {foreground}; background: {button_hover}; }}
            QPushButton#stageHeader:checked {{ color: {'#ffffff' if dark else '#103e70'}; background: {'#245384' if dark else '#c8e1fa'}; border: 1px solid {'#3779b7' if dark else '#90bce8'}; border-left: 5px solid {'#76c0ff' if dark else accent}; font-weight: 700; padding-left: 8px; }}
            QPushButton#stageHeader:checked:hover {{ background: {'#2c6195' if dark else '#b3d8f8'}; }}
            QPlainTextEdit {{ font-family: "Cascadia Mono", Consolas, monospace; font-size: 12px; }}
            QScrollBar:horizontal {{ height: 8px; background: transparent; border: none; }}
            QScrollBar::handle:horizontal {{ background: {border}; border: none; border-radius: 4px; min-width: 30px; }}
            QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal {{ width: 0; border: none; }}
            QScrollBar::add-page:horizontal, QScrollBar::sub-page:horizontal {{ background: transparent; }}
            QScrollBar:vertical {{ width: 8px; background: transparent; }}
            QScrollBar::handle:vertical {{ background: {border}; border-radius: 4px; min-height: 30px; }}
            QScrollBar::add-line, QScrollBar::sub-line {{ height: 0; }}
        ''')
        from visual_identity import apply as apply_identity
        apply_identity(self)

        for tabs in self.findChildren(QTabWidget):
            tabs.tabBar().setDrawBase(False)
        for combo in self.findChildren(QComboBox):
            view = combo.view()
            palette = view.palette()
            palette.setColor(QPalette.Window, QColor(surface))
            palette.setColor(QPalette.Base, QColor(surface))
            palette.setColor(QPalette.Text, QColor(foreground))
            for widget in (view, view.viewport(), view.parentWidget()):
                if widget is not None and widget is not self:
                    widget.setPalette(palette)
                    widget.setAutoFillBackground(True)


def main():
    app = QApplication(sys.argv)
    app.setApplicationName(APP_NAME)
    app.setApplicationDisplayName(APP_NAME)
    app.setStyle('Fusion')
    from instance_lock import acquire
    try:
        app.instance_lock = acquire(Path.home() / '.paketleme-merkezi.instance.lock')
    except (OSError, RuntimeError) as exc:
        QMessageBox.information(None, 'Çalışma alanı kullanılıyor', str(exc))
        return 1
    window = MainWindow()
    window.show()
    return app.exec()


def _frozen_smoke_test():
    """Exercise a frozen Qt startup without showing a window or modifying releases."""
    from visual_identity import LOGO
    if not LOGO.is_file():
        raise RuntimeError('Kurulu pakette uygulama logosu eksik: ' + str(LOGO))
    if not (ROOT / 'assets' / 'icons' / 'copy.svg').is_file():
        raise RuntimeError('Kurulu pakette ikon kaynakları eksik.')
    app = QApplication.instance() or QApplication([sys.argv[0]])
    app.setStyle('Fusion')
    window = MainWindow()
    if window.centralWidget() is None:
        raise RuntimeError('Ana arayüz oluşturulamadı.')
    window.deleteLater()
    return 0


if __name__ == '__main__':
    if len(sys.argv) > 1 and sys.argv[1] == '--pilotage-cli':
        from frozen_cli import dispatch_child
        raise SystemExit(dispatch_child(sys.argv[2:], ROOT))
    if len(sys.argv) > 1 and sys.argv[1] == '--pilotage-smoke-test':
        raise SystemExit(_frozen_smoke_test())
    raise SystemExit(main())
