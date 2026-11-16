"""PackPilot — non-publishing PySide6 desktop launcher."""
import json
import os
import subprocess
import sys
import time
from zipfile import BadZipFile
from pathlib import Path
from visual_identity import APP_NAME, TAGLINE, LOGO
from stage_status_label import JournalPhaseLabel, StageStatusLabel, OperationStatusLabel
from navigation_structure import NAVIGATION_GROUPS, group_for
from responsive_layout_rules import expert_card_columns, automatic_card_columns
from navigation_controller import NavigationControllerMixin
from workflow_label_rules import workflow_stage_labels
from theme_stylesheet import build_main_stylesheet

from PySide6.QtCore import QObject, QThread, Signal, Slot, Qt, QSize, QTimer, QEvent
from PySide6.QtGui import QPalette, QIcon, QKeySequence, QShortcut, QTextCursor, QTextCharFormat, QColor, QPixmap
from PySide6.QtWidgets import (QApplication, QMainWindow, QWidget, QVBoxLayout,
    QHBoxLayout, QLabel, QComboBox, QLineEdit, QPushButton, QFileDialog,
    QPlainTextEdit, QCheckBox, QMessageBox, QFrame, QGridLayout, QScrollArea, QSizePolicy, QStackedWidget, QListView, QInputDialog, QToolButton, QProgressBar, QDialog, QFormLayout, QDialogButtonBox, QTabWidget, QStyle, QMenu, QStackedLayout)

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
import weakref
import webbrowser
from build_recipes import KINDS
from tool_check import check_tools
from tool_install import PACKAGES, install_command
from signing_manager import inspect_key, enroll_key, key_status, generate_unique_key, SigningError
from signing_onboarding import provision_missing_key
from signing_key_directory import key_directory as configured_signing_directory, centralize_keys
from local_source_prepare import project_root_for_entry
from source_path_display import format_source_selection, SOURCE_PLACEHOLDER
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
        self.control = None
        self.measure_workload = False

    def request_cancel(self):
        """Cooperative request; never kill a running build automatically."""
        self.cancel_requested.set()
        if self.control is not None:
            try:
                self.control.request('cancel')
            except (OSError, ValueError) as exc:
                self.line.emit('İşlem kontrol iptali yazılamadı; mevcut iptal yolu kullanılacak: ' + str(exc))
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
            if self.measure_workload:
                from overall_progress import plan_workload
                self.line.emit('PACKAGING_WORKLOAD=' + json.dumps(plan_workload(self.command)))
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
            if os.name == 'nt':
                options['creationflags'] |= subprocess.CREATE_NO_WINDOW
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


class GitHubCheckWorker(QObject):
    """Perform gh authentication/network checks off Qt's GUI event loop."""
    finished = Signal(dict)

    @Slot()
    def run(self):
        try:
            self.finished.emit(connection_status())
        except Exception:
            # Do not disclose tokens or GitHub CLI stderr in UI/logs.
            self.finished.emit({'connected': False, 'account': None,
                                'message': 'GitHub bağlantısı kontrol edilemedi.'})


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


class AutomaticSourceDropField(ProjectSourceField):
    """Single, clickable source field that also accepts file or folder drops."""
    sourceDropped = Signal(str)
    sourcePickerRequested = Signal()

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton and self.isEnabled():
            self.sourcePickerRequested.emit()
            event.accept()
            return
        super().mousePressEvent(event)

    def dropEvent(self, event):
        selected = self.dropped_path(event.mimeData())
        if selected:
            self.sourceDropped.emit(selected)
            event.acceptProposedAction()
        else:
            event.ignore()


class AutomaticSourceDropPage(QWidget):
    """Accept local sources on the page background, not only the path field."""
    sourceDropped = Signal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setAcceptDrops(True)

    def dragEnterEvent(self, event):
        if ProjectSourceField.dropped_path(event.mimeData()):
            event.acceptProposedAction()
        else:
            event.ignore()

    def dragMoveEvent(self, event):
        self.dragEnterEvent(event)

    def dropEvent(self, event):
        selected = ProjectSourceField.dropped_path(event.mimeData())
        if selected:
            self.sourceDropped.emit(selected)
            event.acceptProposedAction()
        else:
            event.ignore()


class _ProjectInspectionSignals(QObject):
    """Deliver read-only source inspection to the Qt GUI thread."""
    completed = Signal(int, object, object, object)
    version_hint = Signal(int, str, object, str)


class MainWindow(NavigationControllerMixin, QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle(APP_NAME + ' r88 — Çalışma Alanı')
        self.resize(1180, 790)
        self.setMinimumSize(680, 480)
        self._responsive_grids = []
        self._advanced_group_grids = []
        self._expert_stage_sections = {}
        self._expert_profile_edits = {}
        self._profile_inspection_id = 0
        self._inspection_threads = set()
        self._inspection_threads_lock = threading.Lock()
        self._inspection_shutting_down = threading.Event()
        # Coalesce deferred close attempts: at most one Qt timer is pending.
        # A repeating singleShot from each closeEvent used to stack callbacks
        # while source previews or worker threads were still active.
        self._close_retry_timer = QTimer(self)
        self._close_retry_timer.setSingleShot(True)
        self._close_retry_timer.setInterval(350)
        self._close_retry_timer.timeout.connect(self.close)
        self._local_version_request_id = 0
        self._source_icon_cache = {}
        self._profile_inspection_signals = _ProjectInspectionSignals(self)
        self._profile_inspection_signals.completed.connect(self._on_profile_inspected)
        self._profile_inspection_signals.version_hint.connect(self._apply_local_version_hint)
        self._expert_profile_key = None
        self._expert_profile_busy = False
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
        layout.setContentsMargins(14, 12, 14, 2)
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
        self.brand_title = title
        title.setObjectName('heading')
        heading_copy.addWidget(title)
        subtitle = QLabel(TAGLINE)
        self.brand_subtitle = subtitle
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
        self.manual_mode_button = QPushButton('Uzman')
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
        self.github_status_button = QPushButton('Yenile')
        self.github_status_button.setObjectName('secondaryButton')
        self.github_status_button.setToolTip('GitHub bağlantısını ve Ana Sayfa bilgilerini yenile')
        self.github_status_button.clicked.connect(self._refresh_topbar)
        heading_row.addWidget(self.github_status_button)
        self.system_status_button = QPushButton('Sistem Durumu')
        self.system_status_button.setObjectName('secondaryButton')
        self.system_status_button.setToolTip('GitHub, gerekli araçlar ve güvenli güncelleme bilgileri')
        self.system_status_menu = QMenu(self.system_status_button)
        self.system_status_github_action = self.system_status_menu.addAction('GitHub: Kontrol edilmedi')
        self.system_status_github_action.setEnabled(False)
        self.system_status_menu.addSeparator()
        self.system_status_menu.addAction('Gerekli araçları incele', self._open_required_tools_settings)
        self.system_status_menu.addAction('GitHub bağlantı ayarları', lambda: self._navigation_activate_route('settings-github'))
        self.system_status_menu.addAction('Güncelleme durumunu aç', lambda: self._navigation_activate_route('settings-update'))
        self.system_status_button.setMenu(self.system_status_menu)
        heading_row.addWidget(self.system_status_button)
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
        # Automatic Mode honors the startup preference; Expert Mode keeps its
        # agreed Windows-first source selection when opened directly.
        startup_category = ('Chrome / Edge Eklentileri' if
                            self.usage_mode == 'automatic' and
                            self.config.get('default_start_category') == 'extensions'
                            else 'Windows Uygulamaları')
        startup_index = self.category_choice.findText(startup_category)
        if startup_index >= 0:
            self.category_choice.setCurrentIndex(startup_index)
        self.category_choice.currentTextChanged.connect(self._changed_category)
        self.category_choice_label = QLabel('Kategori')
        # The category selector is owned by Expert Mode > Kaynak Yönetimi.
        # It is inserted into the stage form below; do not show it on Home.
        self.category_choice_label.hide()
        self.app_choice = QComboBox()
        self.app_choice.currentTextChanged.connect(self._changed_app)
        self.app_choice_label = QLabel('Uygulama')
        # Retain the canonical app selector and model for existing handlers.
        # The stage-specific combo mirrors it without duplicating the top bar.
        self.app_choice_label.hide()
        self.app_choice.hide()
        self.tools_check_button = QPushButton('Gerekli araçları kontrol et')
        self.tools_check_button.setToolTip('Python, Inno Setup ve diğer derleme araçlarını kontrol et.')
        self.tools_check_button.clicked.connect(self._check_tools)
        self.tools_check_button.hide()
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
        self.pause_button = QPushButton('Duraklat')
        self.pause_button.setToolTip('Çalışan adım bitsin; sonraki güvenli aşama sınırında bekle.')
        self.pause_button.hide()
        self.pause_button.clicked.connect(self._toggle_operation_pause)
        self._control_timer = QTimer(self)
        self._control_timer.setInterval(250)
        self._control_timer.timeout.connect(self._refresh_operation_control)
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
        self.result_status_hint = QLabel('Kaynak, test, paket, imza ve yayın durumu ayrı ayrı doğrulanır.')
        self.result_status_hint.setObjectName('operationResultStatusHint')
        self.result_status_hint.setWordWrap(True)
        result_layout.addWidget(self.result_status_hint)
        self.result_description = QPlainTextEdit()
        self.result_description.setReadOnly(True)
        self.result_description.setMinimumHeight(132)
        self.result_description.setObjectName('operationResultDescription')
        result_layout.addWidget(self.result_description)
        self.result_actions = QGridLayout()
        self.result_actions.setHorizontalSpacing(8)
        self.result_actions.setVerticalSpacing(6)
        self.result_folder_button = QPushButton('Paket klasörünü aç')
        self.result_folder_button.clicked.connect(lambda: self._open_output(self.operation_output_dir))
        self.result_actions.addWidget(self.result_folder_button, 0, 0)
        self.result_copy_button = QPushButton('Sonuç raporunu kopyala')
        self.result_copy_button.clicked.connect(
            lambda: QApplication.clipboard().setText(self.result_description.toPlainText()))
        self.result_actions.addWidget(self.result_copy_button, 0, 1)
        self.result_input_button = QPushButton('Yapılandırma dosyasını seç ve tekrar dene')
        self.result_input_button.clicked.connect(self._retry_with_project_input)
        self.result_input_button.hide()
        self.result_actions.addWidget(self.result_input_button, 1, 0)
        self.result_ready_package_button = QPushButton('Kanıtları doğrula ve taslağa devam et…')
        self.result_ready_package_button.clicked.connect(self._resume_ready_package)
        self.result_ready_package_button.hide()
        self.result_actions.addWidget(self.result_ready_package_button, 1, 1)
        self.result_release_preparation = QPushButton('Bu paketle yayına hazırlan')
        self.result_release_preparation.clicked.connect(self._open_release_preparation)
        self.result_release_preparation.hide()
        self.result_actions.addWidget(self.result_release_preparation, 2, 0)
        self.result_windows_test = QPushButton('Bu paketle Windows testine geç')
        self.result_windows_test.clicked.connect(self._open_result_windows_test)
        self.result_windows_test.hide()
        self.result_actions.addWidget(self.result_windows_test, 2, 1)
        result_layout.addLayout(self.result_actions)
        self._release_preparation_context = {}
        self._release_preparation_running = None
        self.result_support_button = QPushButton('Destek raporu kaydet…')
        self.result_support_button.setToolTip('Ham günlük, dosya yolları veya anahtarlar aktarılmaz.')
        self.result_support_button.clicked.connect(self._save_support_report)
        result_layout.addWidget(self.result_support_button)
        self._ready_package_pending = None
        self.result_home_button = QPushButton('← Ana Sayfaya dön')
        self.result_home_button.setObjectName('secondaryButton')
        self.result_home_button.clicked.connect(self._open_dashboard)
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
        self.github_account_row = github_account_row
        for button in (self.github_login_button, self.github_check_button):
            button.setMinimumWidth(0)
            button.setMaximumWidth(230)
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
        self.suggest_version_button = QPushButton('Sürüm öner')
        self.suggest_version_button.clicked.connect(self._suggest_version)
        version_actions = QHBoxLayout()
        version_actions.addWidget(self.version, 1)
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
        self.build_advanced_toggle = QPushButton('Derleme araçları ve çıktı konumu')
        self.build_advanced_toggle.setObjectName('buildAdvancedToggle')
        self.build_advanced_toggle.setProperty('disclosureBase', 'Derleme araçları ve çıktı konumu')
        self.build_advanced_toggle.setProperty('disclosureShow', 'Derleme araçları ve çıktı konumu')
        self.build_advanced_toggle.setProperty('disclosureHide', 'Derleme araçlarını ve çıktı konumunu gizle')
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
        self.install_path_hint = QLabel('Windows Setup varsayılanı: C:\\Program Files\\<Uygulama Adı>  ·  Kullanıcı değiştirebilir.\nKurulum şablonu, simge, metaveri ve Inno Setup derleyicisi ortak paketleme motorunda doğrulanır.')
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
        self.go.clicked.connect(self._check_expert_source)
        primary_buttons.append(self.go)
        self.sync_button = QPushButton('Dosyaları GitHub’dan al')
        self.sync_button.clicked.connect(self._sync)
        primary_buttons.append(self.sync_button)
        self.playlist_review = QCheckBox('Playlist Studio: inceleme dalıyla Windows Setup TESTİ (yayın yok)')
        self.playlist_review.setObjectName('playlistReviewMode')
        self.playlist_review.setChecked(False)
        build_form.addWidget(self.playlist_review)
        self.source_check_button = QPushButton('Dosyaları al ve kontrol et')
        self.source_check_button.clicked.connect(self._check_registered_source)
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
        from action_layout import ActionGridLayout
        signing_tools = ActionGridLayout()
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
        self.generate_key_button = generate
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
        # Six permanent main entries. All sub-destinations live in the SAME
        # horizontal tab strip above the work area (never in the left sidebar).
        self.nested_nav_buttons = {}
        self.nested_nav_frames = {}
        self.compact_submenus = {}
        primary_handlers = {
            'home': self._open_dashboard,
            'automatic': lambda: self._set_usage_mode('automatic'),
            'manual': lambda: self._open_expert_section('expert-source'),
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
        update_layout.setContentsMargins(9, 8, 9, 8)
        update_layout.setSpacing(3)
        update_header = QHBoxLayout()
        update_header.setContentsMargins(0, 0, 0, 0)
        update_header.setSpacing(9)
        # Brand mark is deliberately small: the footer stays compact at 800x600.
        self.sidebar_brand_icon = QLabel(self.sidebar_update_frame)
        self.sidebar_brand_icon.setObjectName('sidebarBrandIcon')
        self.sidebar_brand_icon.setFixedSize(30, 30)
        self.sidebar_brand_icon.setAlignment(Qt.AlignCenter)
        brand_image = ROOT / 'assets' / 'packpilot-logo.png'
        if brand_image.is_file():
            self.sidebar_brand_icon.setPixmap(QPixmap(str(brand_image)).scaled(
                26, 26, Qt.KeepAspectRatio, Qt.SmoothTransformation))
        update_header.addWidget(self.sidebar_brand_icon)
        brand_text = QVBoxLayout()
        brand_text.setContentsMargins(0, 0, 0, 0)
        brand_text.setSpacing(0)
        self.sidebar_brand_name = QLabel('PackPilot')
        self.sidebar_brand_name.setObjectName('sidebarBrandName')
        brand_text.addWidget(self.sidebar_brand_name)
        self.sidebar_version_label = QLabel('PackPilot · v' + self._installed_version())
        self.sidebar_version_label.setObjectName('sidebarVersionLabel')
        self.sidebar_version_label.setText('Sürüm ' + self._installed_version())
        brand_text.addWidget(self.sidebar_version_label)
        update_header.addLayout(brand_text, 1)
        # A compact, accessible icon button replaces the full-width control.
        self.sidebar_update_button = QPushButton('')
        self.sidebar_update_button.setObjectName('sidebarUpdateButton')
        self.sidebar_update_button.setFixedSize(30, 30)
        self.sidebar_update_button.setCursor(Qt.PointingHandCursor)
        self.sidebar_update_button.setToolTip('Güncellemeleri güvenli biçimde denetle')
        self.sidebar_update_button.setAccessibleName('Güncellemeleri denetle')
        self.sidebar_update_button.clicked.connect(self._check_updates_from_sidebar)
        update_header.addWidget(self.sidebar_update_button)
        update_layout.addLayout(update_header)
        # The detailed status stays in the tooltip: no multiline footer text.
        self.sidebar_update_status = QLabel('')
        self.sidebar_update_status.hide()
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
        # Eylemler işlem sırasına göre; her ana aşamanın altında ilişkili araçlar.
        self._add_stage(self.sidebar_layout, '1  ·  Hazırlık ve gerekli araçlar',
                        [], expanded=True)
        source_form.addWidget(self._source_section_title('KAYNAK İŞLEMLERİ'))
        source_actions = QGridLayout()
        source_actions.setHorizontalSpacing(10)
        source_actions.setVerticalSpacing(8)
        for index, action in enumerate((self.sync_button, self.go)):
            action.setObjectName('actionButton' if index == 0 else 'secondaryButton')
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
            button.setMinimumWidth(0)
            button.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
            review_grid.addWidget(button, 0, index)
        self.pr_merge_candidate_button = QPushButton('Birleşen dosyalardan test paketi hazırla')
        self.pr_merge_candidate_button.setObjectName('secondaryButton')
        self.pr_merge_candidate_button.setToolTip('CI başarılı ve taslak olmayan PR; onaylı birleştirme sonrası güncel main kaynağından testli aday hazırlar. Yayın yapmaz.')
        self.pr_merge_candidate_button.clicked.connect(self._merge_pr_and_prepare_candidate)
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
        self._add_stage(self.sidebar_layout, '3  ·  GitHub Runner kurulumu', [])
        self._add_stage(self.sidebar_layout, '4  ·  Derleme ve test paketleme',
                        [self.automate, *runner_buttons, *github_buttons[:3]], extra=build_form)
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
        # Internal panel index 7; visible order is defined by STAGES.
        self._add_stage(self.sidebar_layout, 'Paket Yapılandırması', [])
        self._install_expert_actions()
        from expert_stage_layout import finish_stages
        finish_stages(self)
        # Precheck targets stage 5's Advanced and Details layouts.
        # These sections only exist after finish_stages() creates all stage pages.
        self._install_precheck_panel()
        from expert_stage_layout import organize_advanced_tools
        organize_advanced_tools(self)
        self.recovery_back_button = QPushButton('← Ana Sayfaya dön')
        self.recovery_back_button.setObjectName('secondaryButton')
        self.recovery_back_button.setMaximumWidth(220)
        self.recovery_back_button.clicked.connect(self._close_recovery)
        self.recovery_panel.layout().insertWidget(0, self.recovery_back_button)
        self.recovery_back_button.hide()  # Unified header owns navigation.
        self.stage_stack.addWidget(self.recovery_panel)
        self.stage_titles.append('Projeler ve yerel işler')
        self.stage_hints.append('Projeleri ve yerel işleri buradan yönetin. Yayın işlemleri ayrıca onay gerektirir.')
        self.stage_panels.append((self.recovery_button, self.recovery_panel))
        self._build_settings_page(setup_row)
        self._install_integrated_tool_pages()
        self.home_page = self._build_automatic_home()
        self.home_page_index = self.stage_stack.addWidget(self.home_page)
        from home_dashboard import HomeDashboard
        self.dashboard_page = HomeDashboard(self, ProjectSourceField)
        self.dashboard_page.prepare.connect(self._dashboard_prepare_source)
        self.dashboard_page_index = self.stage_stack.addWidget(self.dashboard_page)
        self.stage_stack.addWidget(self.result_panel)
        from release_center_panel import ReleaseCenterPanel
        self.release_center_panel = ReleaseCenterPanel(
            self, Path.home() / '.package-pilotage' / 'release-center.json')
        self.release_center_index = self.stage_stack.addWidget(self.release_center_panel)
        self.release_center_panel.tabs.tabBar().hide()
        self.recovery_panel.tabs.tabBar().hide()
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
        self.progress_stage_count = QLabel('Hazırlanıyor')
        self.progress_stage_count.setObjectName('operationProgressCount')
        self.progress_status = OperationStatusLabel('Bekliyor')
        self.progress_status.setObjectName('operationProgressStatus')
        self.operation_progress.setMinimumWidth(140)
        self.operation_progress.setMaximumWidth(16777215)
        self.operation_progress.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self.operation_progress.setMaximumHeight(12)
        progress_layout = self.automatic_progress_panel.layout()
        progress_identity = QHBoxLayout()
        progress_identity.setSpacing(10)
        progress_identity.addWidget(self.progress_app_label)
        progress_identity.addWidget(self.progress_operation_label, 1)
        self.progress_operation_label.hide()
        progress_heading = QVBoxLayout()
        progress_heading.setContentsMargins(0, 1, 0, 0)
        progress_heading.setSpacing(4)
        progress_title_row = QHBoxLayout()
        self.progress_phase_title = JournalPhaseLabel('Kaynak dosyaları hazırlanıyor')
        self.progress_phase_title.setObjectName('progressPhaseTitle')
        self.progress_phase_title.setTextFormat(Qt.PlainText)
        self.progress_phase_title.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        progress_title_row.addWidget(self.progress_phase_title, 1)
        progress_title_row.addWidget(self.progress_stage_count, 0, Qt.AlignRight)
        progress_title_row.addWidget(self.progress_status, 0, Qt.AlignRight)
        progress_heading.addLayout(progress_title_row)
        progress_heading.addWidget(self.operation_progress)
        self.operation_phase.hide()
        # Stage count replaces the redundant 'İşlem çalışıyor...' status text.
        self.statusBar().hide()
        self.progress_stage_count.hide()
        self.progress_status.hide()
        self.progress_phase_title.hide()
        progress_layout.insertLayout(0, progress_identity)
        # Place numerical completion below stage rows, never above them.
        self._journal_progress_heading = progress_heading
        self.log_title = QLabel('İŞLEM GÜNLÜĞÜ')
        self.log_title.setObjectName('sectionEyebrow')
        self.log_title.setContentsMargins(0, 0, 0, 0)
        self.log_title.setStyleSheet('padding: 0 4px; margin: 0;')
        self.log_title.setFixedHeight(16)
        journal_header = QHBoxLayout()
        journal_header.addWidget(self.log_title)
        journal_header.addStretch(1)
        self.journal_reveal = QPushButton('Günlüğü göster')
        self.journal_reveal.setObjectName('journalRevealButton')
        self.journal_reveal.setProperty('buttonRole', 'compact')
        # Match the utility controls, not full-size 44px action buttons.
        self.journal_reveal.setFixedHeight(36)
        self.journal_reveal.clicked.connect(self._toggle_journal_panel)
        self.journal_reveal.hide()
        # The reveal button belongs below the journal so its position never
        # jumps from the top to the bottom when diagnostics are expanded.
        layout.setSpacing(4)
        log_footer = QHBoxLayout()
        self.detail_log_toggle = QPushButton('Ayrıntılı Günlüğü Göster')
        self.detail_log_toggle.setObjectName('secondaryButton')
        self.detail_log_toggle.setCheckable(True)
        self.detail_log_toggle.setChecked(False)
        self.detail_log_toggle.toggled.connect(self._set_detail_log_visible)
        log_footer.addWidget(self.detail_log_toggle)
        # The result belongs to this journal, never to the home-page stack.
        self.journal_report_button = QPushButton('İşlem Raporu')
        self.journal_report_button.setObjectName('logUtilityButton')
        self.journal_report_button.setFixedHeight(36)
        self.journal_report_button.setVisible(False)
        self.journal_report_button.clicked.connect(self._toggle_journal_report)
        log_footer.addWidget(self.journal_report_button)
        self.journal_save_report = QPushButton('Raporu Kaydet')
        self.journal_save_report.setObjectName('logUtilityButton')
        self.journal_save_report.setFixedHeight(36)
        self.journal_save_report.setVisible(False)
        self.journal_save_report.clicked.connect(self._save_journal_report)
        log_footer.addWidget(self.journal_save_report)
        self._journal_report_open = False
        self._journal_report_ready = False
        log_footer.addStretch(1)
        self.log_copy = QPushButton('Kopyala')
        self.log_copy.setIcon(QIcon(str(ROOT / 'assets' / 'icons' / 'copy.svg')))
        self.log_copy.setIconSize(QSize(16, 16))
        self.log_copy.setObjectName('logUtilityButton')
        self.log_copy.setFixedHeight(36)
        self.log_copy.setToolTip('Günlüğün tamamını panoya kopyala')
        self.log_copy.clicked.connect(self._copy_log)
        log_footer.addWidget(self.log_copy)
        self.log_clear = QPushButton('Temizle')
        self.log_clear.setObjectName('logUtilityButton')
        self.log_clear.setFixedHeight(36)
        self.log_clear.setToolTip('Yalnızca ekrandaki günlüğü temizle; dosyalara dokunmaz')
        self.log_clear.clicked.connect(self._clear_log)
        log_footer.addWidget(self.log_clear)
        self.log_filter = QComboBox()
        self.log_filter.setObjectName('journalLogFilter')
        self.log_filter.setToolTip('Günlük görünümünü seç; ham teknik kayıtlar silinmez')
        self.log_filter.addItem('Önemli olaylar', 'important')
        self.log_filter.addItem('Hatalar', 'errors')
        self.log_filter.addItem('Tüm teknik kayıtlar', 'all')
        self.log_filter.setMinimumWidth(134)
        self.log_filter.setMaximumWidth(180)
        self.log_filter.setFixedHeight(36)
        self.log_filter.currentIndexChanged.connect(self._render_filtered_log)
        self.log_filter.hide()
        log_footer.addWidget(self.log_filter)
        self.log_toggle = QPushButton('Ayrıntılı günlük')
        self.log_toggle.setObjectName('logToggleButton')
        self.log_toggle.setFixedHeight(36)
        self.log_toggle.setToolTip('Teknik kayıtları ana işlem alanında aç veya kapat (Ctrl+L)')
        self.log_toggle.clicked.connect(self._toggle_log_height)
        # Both journal controls share the same bottom-right toggle row.
        # Keeping the details button out of the journal footer prevents an
        # additional empty footer strip when the journal is collapsed.
        self.cancel_button.setObjectName('logStopButton')
        self.pause_button.setObjectName('logPauseButton')
        for button in (self.pause_button, self.cancel_button):
            button.setFixedHeight(36)
            button.setSizePolicy(QSizePolicy.Fixed, QSizePolicy.Fixed)
        journal = QFrame()
        journal.setObjectName('operationJournal')
        # Preserve the idle footprint while allowing the visible stage rows
        # and progress footer to take their full height during an operation.
        journal.setFixedHeight(176)
        journal.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        journal_layout = QVBoxLayout(journal)
        journal_layout.setContentsMargins(6, 2, 6, 2)
        journal_layout.setSpacing(1)
        journal_layout.addLayout(journal_header)
        layout.addWidget(journal)
        journal_toggle_row = QHBoxLayout()
        journal_toggle_row.setContentsMargins(0, 0, 0, 0)
        journal_toggle_row.setSpacing(8)
        journal_toggle_row.addStretch(1)
        journal_toggle_row.addWidget(self.pause_button)
        journal_toggle_row.addWidget(self.cancel_button)
        journal_toggle_row.addWidget(self.log_toggle)
        journal_toggle_row.addWidget(self.journal_reveal)
        layout.addLayout(journal_toggle_row)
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
        # One visibility state for every menu. Logs still collect while hidden.
        self._journal_open = self.config.get('journal_start_visible') is True
        self._journal_cleanup_generation = 0
        self._journal_auto_hide_ms = 30_000
        self.log_copy.setVisible(False)
        self.log_clear.setVisible(False)
        self.log_toggle.setVisible(False)
        self.journal_stage_panel = QFrame(journal)
        self.journal_stage_panel.setObjectName('journalStagePanel')
        stage_layout = QVBoxLayout(self.journal_stage_panel)
        stage_layout.setContentsMargins(5, 2, 5, 2)
        stage_layout.setSpacing(0)
        self.journal_stage_panel.setMinimumHeight(0)
        self.journal_stage_heading = QLabel('İş akışı · Aşamalar')
        self.journal_stage_heading.setObjectName('journalStageHeading')
        self.journal_stage_heading.setFixedHeight(14)
        stage_layout.addWidget(self.journal_stage_heading)
        self.journal_stage_heading.hide()
        self.journal_stage_rows = []
        for index in range(5):
            line = StageStatusLabel()
            line.setObjectName('journalStageRow')
            line.setWordWrap(False)
            line.setFixedHeight(22)
            line.setProperty('stageStatus', 'Bekliyor')
            stage_layout.addWidget(line)
            self.journal_stage_rows.append(line)
        self.journal_stage_panel.hide()
        self.journal_stage_scroll = QScrollArea(journal)
        self.journal_stage_scroll.setObjectName('journalStageScroll')
        self.journal_stage_scroll.setWidgetResizable(True)
        self.journal_stage_scroll.setFrameShape(QFrame.NoFrame)
        self.journal_stage_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.journal_stage_scroll.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.journal_stage_scroll.setFixedHeight(118)
        self.journal_stage_scroll.setWidget(self.journal_stage_panel)
        # A fixed viewport keeps the main menus stable while stages scroll.
        # Footer buttons stay to the right; progress is bottom-right.
        journal_body = QVBoxLayout()
        journal_body.setContentsMargins(0, 0, 0, 0)
        journal_body.setSpacing(8)
        journal_left = QVBoxLayout()
        journal_left.setContentsMargins(0, 0, 0, 0)
        journal_left.setSpacing(0)
        journal_left.addWidget(self.journal_stage_scroll)
        self.journal_report_view = QPlainTextEdit(journal)
        self.journal_report_view.setObjectName('journalReportView')
        self.journal_report_view.setReadOnly(True)
        self.journal_report_view.setFixedHeight(118)
        self.journal_report_view.setVisible(False)
        journal_left.addWidget(self.journal_report_view)
        journal_body.addLayout(journal_left, 1)
        journal_layout.addLayout(journal_body)
        # Technical details expand here on the same main-workflow page.
        journal_layout.addWidget(self.log)
        self.progress_estimate_hint = QLabel('Tahmini ilerleme · tüm işlem')
        self.progress_estimate_hint.setObjectName('progressEstimateHint')
        self.progress_estimate_hint.hide()
        compact_footer = QHBoxLayout()
        compact_footer.setSpacing(12)
        progress_column = QVBoxLayout()
        progress_column.setSpacing(2)
        progress_column.addLayout(self._journal_progress_heading)
        progress_column.addWidget(self.progress_estimate_hint)
        compact_footer.addLayout(progress_column, 1)
        compact_footer.addLayout(log_footer, 0)
        journal_layout.addLayout(compact_footer)
        self._log_shortcut = QShortcut(QKeySequence('Ctrl+L'), self)
        self._log_shortcut.activated.connect(self._toggle_log_height)
        self._stage_shortcuts = []
        for stage_number in range(1, 9):
            shortcut = QShortcut(QKeySequence(f'Ctrl+{stage_number}'), self)
            shortcut.activated.connect(lambda index=stage_number - 1: self._navigation_activate_route(
                NAVIGATION_GROUPS[2][2][index][0]))
            self._stage_shortcuts.append(shortcut)
        self.statusBar().showMessage('Hazır')
        self.stage_stack.currentChanged.connect(self._update_workflow_visibility)
        self._changed_category(self.category_choice.currentText())
        self._apply_theme()
        self._set_execution_mode(self.execution_mode)
        self._set_usage_mode(self.usage_mode, persist=False)
        self._reflow_action_buttons()
        QTimer.singleShot(0, self._update_primary_navigation_layout)
        self._refresh_button_presentation()

        self._dashboard_timer = QTimer(self)
        self._dashboard_timer.setInterval(500)
        self._dashboard_timer.timeout.connect(self.dashboard_page.refresh_runtime)
        self._dashboard_timer.start()
        self._open_dashboard()

    def _open_release_center(self, checked=False):
        try:
            self.release_center_panel.refresh()
            self.release_center_panel.show_home()
        except (ValueError, OSError) as exc:
            QMessageBox.warning(self, 'Yayın Merkezi', str(exc))
            return
        self.result_panel.hide()
        self.work_surface.show()
        self.stage_stack.show()
        self.stage_stack.setCurrentIndex(self.release_center_index)
        self.sidebar.hide()
        self.current_stage_title.hide()  # The page owns its title.
        self.current_stage_hint.hide()
        self._mark_primary_navigation('release-center', route='publish-home')
        self.section_tabs_scroll.hide()  # Release Center uses its own task chooser.
        self._enable_navigation_controls()

    def _open_dashboard(self, checked=False):
        if not hasattr(self, 'dashboard_page'):
            return
        self.result_panel.hide()
        self.work_surface.show()
        self.stage_stack.show()
        self.stage_stack.setCurrentWidget(self.dashboard_page)
        self.sidebar.hide()
        self.current_stage_title.setText('Ana Sayfa')
        self.current_stage_title.hide()  # Shared navigation already has the page heading.
        self.current_stage_hint.hide()
        self._mark_primary_navigation('home', route='home-overview')
        self.dashboard_page.refresh()
        self._enable_navigation_controls()

    def _dashboard_prepare_source(self, source):
        if self.thread is not None:
            return
        self._project_package_source_pending = source or None
        self._open_generic_package()

    def _enable_navigation_controls(self):
        for name in ('settings_button', 'theme_toggle', 'github_status_button', 'tools_check_button'):
            if hasattr(self, name):
                getattr(self, name).setEnabled(True)
        for button in self.primary_nav_buttons.values():
            button.setEnabled(True)
        self.compact_navigation_button.setEnabled(True)
        if hasattr(self, 'workflow_stage_choice'):
            self.workflow_stage_choice.setEnabled(True)
        for action in self.compact_nav_actions.values():
            action.setEnabled(True)
        for button in self.findChildren(QPushButton):
            if button.property('navigationOnly') or button.text() == '← Ana Sayfaya dön':
                button.setEnabled(button.property('navigationAvailable') is not False)
        if getattr(self, '_expert_stage_sections', None) and hasattr(self, 'expert_profile_inputs'):
            from expert_stage_gate import evidence
            state = evidence(self)
            for section in self._expert_stage_sections.values():
                next_button = section.get('next_stage_button')
                if next_button is not None:
                    next_button.setEnabled(bool(state.get(section['route'], False)
                                                and self.thread is None))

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

    def _lock_page_during_job(self, page):
        if self.thread is None:
            return
        states = getattr(self, '_operation_control_states', [])
        known = {id(widget) for widget, _ in states}
        for widget in page.findChildren(QWidget):
            if isinstance(widget, (QPushButton, QToolButton, QComboBox, QLineEdit, QCheckBox)):
                if widget.property('navigationOnly'):
                    continue
                if id(widget) not in known:
                    states.append((widget, widget.isEnabled()))
                widget.setEnabled(False)
        self._operation_control_states = states
        self._enable_navigation_controls()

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
        picker_layout.addWidget(self.automatic_source_browse)
        source_row.addWidget(self.automatic_local_picker, 1, 0, 1, 3)
        # One visible selector. Its menu offers files/archives and folders.
        # The source field is also a drag-and-drop target.
        source_row.setColumnStretch(1, 1)
        source_row.setColumnStretch(2, 1)
        self.automatic_source_grid = source_row
        layout.addLayout(source_row)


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
        github_details_layout.addWidget(automatic_identity_card)

        # The target version belongs to the job, so keep it accessible in both
        # GitHub and local modes even when the catalog selectors are hidden.
        self.automatic_target_version_row = QWidget(content)
        target_version_layout = QVBoxLayout(self.automatic_target_version_row)
        target_version_layout.setContentsMargins(0, 0, 0, 0)
        target_version_layout.addLayout(version_row)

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
        self.automatic_job_layout = QGridLayout()
        self.automatic_job_layout.setContentsMargins(0, 0, 0, 0)
        self.automatic_job_layout.setSpacing(8)
        self.automatic_job_layout.addWidget(self.automatic_target_version_row, 0, 0)
        self.automatic_job_layout.addWidget(self.automatic_action_grid, 1, 0)
        layout.addLayout(self.automatic_job_layout)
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

    def _refresh_automatic_home(self):
        if not hasattr(self, 'automatic_app_name'):
            return
        name = self.app_choice.currentText()
        app = APPLICATIONS.get(name)
        local_path = self._local_source_entries.get(app) or self._local_source_folders.get(app, '')
        local_ready = self.source_mode == 'computer' and bool(local_path)
        self.automatic_app_name.setText(name if app else Path(local_path).name if local_ready else 'Henüz uygulama seçilmedi')
        index = self.app_choice.currentIndex()
        icon = self.app_choice.itemIcon(index) if index >= 0 else QIcon()
        self.automatic_app_icon.setPixmap(icon.pixmap(32, 32) if app else QPixmap())
        version = self.version.text().strip() if app else ''
        self.automatic_home_status.setText(
            'Kaynak: ' + ('Yerel kaynak' if self.source_mode == 'computer' else 'GitHub')
            + ('  ·  Sürüm: ' + (version or 'Seçilmedi') if app else ''))
        self._refresh_automatic_local_profile()
        release_card = self.automatic_action_cards.get('Yeni sürüm hazırla')
        if release_card:
            if local_ready and not app and not self._automatic_local_release_app:
                release_card.setProperty('cardTitle', 'Paketi hazırla')
                release_card.setProperty('cardHint', 'Kaynağı doğrula, test et ve Windows Setup oluştur.')
            else:
                release_card.setProperty('cardTitle', 'Hazırla ve yayımla')
                release_card.setProperty('cardHint', 'Son yayın onayınızı bekler.')
            allowed = (bool(app) and (self.source_mode == 'github' or app in VERIFIED_BUILD)) or local_ready
            release_card.setEnabled(allowed)
            release_card.setToolTip(
                'Kayıtsız yerel kaynak, önce genel paketleyicide doğrulanır; GitHub taslağı için uygulama/depo eşleşmesi gerekir.' if local_ready and not app and not self._automatic_local_release_app else
                'Önce uygulama seçin.' if not (app or self._automatic_local_release_app) else
                'Bu proje için doğrulanmış derleme tarifi gerekli.' if not allowed else
                'Kaynağı alır, test eder, derler, paketler, imzalar ve taslağı doğrular. Gerçek yayın ayrı son onayınızı gerektirir.')
        build_card = self.automatic_action_cards.get('Kurulum dosyası oluştur')
        if build_card:
            build_card.setEnabled(True)
            build_card.setToolTip('Bir kaynak seçin. Derleme yöntemi proje dosyalarından belirlenir.')
        review_card = self.automatic_action_cards.get('Hazır paketi kontrol et')
        if review_card:
            review_card.setEnabled(bool(app))
            review_card.setToolTip(
                'Önce uygulama/eklenti seçin.' if not app else
                'Var olan imza ve güncelleme kanıtını doğrula; yeniden derleme yapma.')
        self.automatic_suggest_version_button.setVisible(bool(app))
        self.automatic_suggest_version_button.setEnabled(bool(app) and self.thread is None)
        self.automatic_github_source_button.setEnabled(self.thread is None)
        self.automatic_github_source_button.setChecked(self.source_mode == 'github')
        self.automatic_local_source_button.setChecked(self.source_mode == 'computer')
        self.automatic_source_path.setText(Path(local_path).name if local_path else '')
        local = self.source_mode == 'computer'
        self.automatic_github_details.setVisible(not local)
        self.automatic_local_profile_card.setVisible(local_ready)
        self.automatic_local_picker.setVisible(local)
        self.automatic_source_path.setToolTip(local_path or 'Dosya veya klasör seçmek için Kaynak dosyası seç düğmesine tıklayın; sürükleyip bırakabilirsiniz.')
        self._refresh_pending_release_button()
        self._refresh_pending_build_button()
        self._reflow_automatic_cards()

    def _refresh_automatic_local_profile(self):
        """Reuse Expert Mode's read-only source inspection; no GUI-thread scan."""
        if not hasattr(self, 'automatic_local_profile_values'):
            return
        context = self._expert_profile_context()
        is_local = self.source_mode == 'computer'
        raw = context[2] if is_local else ''
        pending = bool(getattr(self, '_expert_source_pending', False))
        valid = (raw and context == getattr(self, '_expert_profile_key', None)
                 and not pending and not getattr(self, '_expert_source_error', False))
        if not raw:
            message = 'Yerel dosya, arşiv veya klasör seçin.'
        elif pending or context != getattr(self, '_expert_profile_key', None):
            message = 'Kaynak bilgileri güvenli biçimde okunuyor…'
        elif not valid:
            message = 'Kaynak bilgileri okunamadı; kaynağı ve erişim izinlerini kontrol edin.'
        else:
            message = ''
        self.automatic_local_profile_status.setText(message)
        self.automatic_local_profile_status.setVisible(bool(message))
        self.automatic_local_details_toggle.setVisible(bool(valid))
        if not valid:
            self.automatic_local_details_toggle.setChecked(False)
        self.automatic_local_source_location.setText(raw)
        self.automatic_local_source_location.setToolTip(raw)
        # Source facts must come from the untouched inspection result, not
        # from editable packaging identity (target version, publisher, name).
        detected = getattr(self, '_expert_source_detected_profile', {}) if valid else {}
        from release_from_result import registered_release_app
        from github_sync import repositories
        app = registered_release_app(detected.get('url'), detected.get('app_id')) if detected else None
        self._automatic_local_release_app = app
        repository = repositories().get(app)
        self.automatic_local_release_target.setText('GitHub projesi · ' + repository if repository else '')
        self.automatic_local_release_target.setVisible(bool(repository))
        for key, label in self.automatic_local_profile_values.items():
            value = str(detected.get(key, '') or '').strip()
            label.setText(value if value else '—')
            label.setToolTip(value)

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
        # A source-only test has two workflow steps, not the eight phases
        # in the full automatic packaging pipeline.
        if getattr(self, 'operation_kind', None) == 'source_test' and self._workflow_stage_plan:
            total = len(self._workflow_stage_plan)
            stages = getattr(self, '_current_journal_stages', ())
            completed = sum(row.get('status') == 'Tamamlandı' for row in stages)
            self.progress_stage_count.setText(f'Aşama {min(completed + 1, total)} / {total}')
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

    def _toggle_journal_report(self):
        """Switch between stages and the stored report inside the fixed journal."""
        if not getattr(self, '_journal_report_ready', False):
            return
        self._journal_report_open = not self._journal_report_open
        self._journal_open = True
        if self._journal_report_open and self.log_detail_visible:
            self._set_detail_log_visible(False)
        self._update_compact_journal()

    def _save_journal_report(self):
        """Save only the already sanitized, user-facing result summary."""
        if not getattr(self, '_journal_report_ready', False):
            return
        target, _ = QFileDialog.getSaveFileName(
            self, 'İşlem raporunu kaydet', 'PackPilot-Islem-Raporu.txt', 'Metin (*.txt)')
        if not target:
            return
        try:
            Path(target).write_text(self.journal_report_view.toPlainText(), encoding='utf-8')
        except OSError as exc:
            QMessageBox.warning(self, 'Rapor kaydedilemedi', str(exc))

    def _toggle_journal_panel(self):
        """Show or hide the complete journal, without discarding its records."""
        self._journal_open = not getattr(self, '_journal_open', False)
        if not self._journal_open and self.log_detail_visible:
            self._set_detail_log_visible(False)
        else:
            self._update_compact_journal()

    def _set_detail_log_visible(self, visible):
        """Expand diagnostics in place. Never create a separate window or duplicate the stages."""
        self.log_detail_visible = bool(visible)
        if visible:
            self._journal_open = True
        self.log_title.setVisible(True)
        self.detail_log_toggle.hide()
        self.log.setVisible(bool(visible) or (self.usage_mode == 'manual' and not bool(getattr(self, '_current_journal_stages', ()))))
        self.log_filter.setVisible(bool(visible))
        detail_height = self.journal_stage_scroll.height() if getattr(self, '_current_journal_stages', ()) else 52
        self.log.setFixedHeight(detail_height if visible else 52)
        compact_stages = not visible and bool(getattr(self, '_current_journal_stages', ()))
        self.journal_stage_panel.setVisible(compact_stages)
        self.journal_stage_scroll.setVisible(compact_stages)
        self.log_copy.setVisible(bool(visible))
        self.log_toggle.setVisible(bool(visible))
        self.log_toggle.setText('Ayrıntıları gizle' if visible else 'Ayrıntılı günlük')
        self.log_clear.setVisible(bool(visible) and self.usage_mode == 'manual')
        self._pending_log_lines.clear()
        if visible:
            self._render_filtered_log()
        elif self.usage_mode == 'manual':
            self.log.setPlainText('\n'.join(self._summary_log_lines))
        else:
            self.log.clear()
        self._update_compact_journal()

    def _sync_journal_height(self):
        journal = self.log.parentWidget()
        stages = getattr(self, '_current_journal_stages', ())
        if not stages:
            journal.setFixedHeight(176)
            return
        # Keep the approved 202px maximum; a short 1–3 stage run no longer
        # leaves an empty black viewport beneath its only active row.
        journal.setFixedHeight(min(202, max(140, 114 + 22 * min(len(stages), 5))))

    def _update_compact_journal(self):
        """All menus share one initially closed journal; active work opens it."""
        if not hasattr(self, 'log'):
            return
        opened = bool(getattr(self, '_journal_open', False))
        detail = bool(getattr(self, 'log_detail_visible', False)) and opened
        journal = self.log.parentWidget()
        journal.setVisible(opened)
        self.log_title.setVisible(opened)
        self.journal_reveal.setVisible(True)
        self.journal_reveal.setText('Günlüğü gizle' if opened else 'Günlüğü göster')
        stages = bool(getattr(self, '_current_journal_stages', ()))
        self._sync_journal_height()
        report_open = bool(getattr(self, '_journal_report_open', False) and
                           getattr(self, '_journal_report_ready', False) and opened)
        self.journal_report_view.setVisible(report_open)
        self.journal_report_button.setVisible(opened and self._journal_report_ready)
        self.journal_report_button.setText('Aşamalara Dön' if report_open else 'İşlem Raporu')
        self.journal_save_report.setVisible(report_open)
        self.log.setVisible(opened and not report_open and (detail or not stages))
        self.journal_stage_scroll.setVisible(opened and not report_open and not detail and stages)
        self.journal_stage_panel.setVisible(opened and not report_open and not detail and stages)
        self.log_filter.setVisible(detail)
        self.log_copy.setVisible(detail)
        self.log_clear.setVisible(detail and self.usage_mode == 'manual')
        self.log_toggle.setVisible(opened)
        self.log_toggle.setText('Ayrıntıları gizle' if detail else 'Ayrıntılı günlük')

    def _schedule_journal_auto_hide(self):
        """Collapse transient journal UI 30 seconds after completion; keep evidence."""
        self._journal_cleanup_generation += 1
        generation = self._journal_cleanup_generation
        QTimer.singleShot(self._journal_auto_hide_ms, self,
                          lambda: self._expire_completed_journal(generation))

    def _expire_completed_journal(self, generation):
        if generation != self._journal_cleanup_generation:
            return  # A new job started or another completion superseded this timer.
        if self.thread is not None or getattr(self, '_overall_progress', None) is not None:
            return  # Never clear progress during a live worker.
        if getattr(self, '_required_project_file', None):
            return  # A required-input prompt must remain visible until resolved.
        if getattr(self, '_journal_report_open', False):
            # Do not dismiss a report the user is actively inspecting.
            QTimer.singleShot(self._journal_auto_hide_ms, self,
                              lambda: self._expire_completed_journal(generation))
            return
        self._journal_open = False
        self.log_detail_visible = False
        self._current_journal_stages = ()
        self._summary_log_lines.clear()
        for row in self.journal_stage_rows:
            row.clear()
            row.hide()
        self.log.clear()  # Presentation only: operation_log_lines and report survive.
        self.progress_status.clear()
        self.progress_phase_title.clear()
        self.progress_stage_count.clear()
        self.operation_progress.setValue(0)
        self._update_compact_journal()

    def _render_filtered_log(self, *_args):
        if not getattr(self, 'log_detail_visible', False):
            return
        from journal_diagnostics import visible_log
        view = self.log_filter.currentData() or 'important'
        self._set_colored_log(visible_log(getattr(self, 'operation_log_lines', ()), view))
        bar = self.log.verticalScrollBar()
        bar.setValue(bar.maximum())

    def _append_colored_log(self, lines):
        """Color event state in the detailed view without changing raw log evidence."""
        from journal_log_style import line_style
        cursor = self.log.textCursor()
        cursor.movePosition(QTextCursor.End)
        for line in lines:
            if not self.log.document().isEmpty():
                cursor.insertText('\n')
            color, bold = line_style(line)
            formatting = QTextCharFormat()
            if color:
                formatting.setForeground(QColor(color))
            formatting.setFontWeight(700 if bold else 400)
            cursor.insertText(str(line), formatting)
        self.log.setTextCursor(cursor)

    def _set_colored_log(self, text):
        self.log.clear()
        if text:
            self._append_colored_log(str(text).splitlines())

    def _append_summary_log(self, message):
        self._summary_log_lines.append(message)
        if not self.log_detail_visible and self.log.isVisible():
            self.log.appendPlainText(message)
            self.log.verticalScrollBar().setValue(self.log.verticalScrollBar().maximum())

    def _refresh_stage_journal(self, result=None):
        from journal_presentation import stage_summary_line
        from operation_result_summary import stage_summary
        plan = self._workflow_stage_plan
        stages = stage_summary(self.operation_log_lines, result, plan,
                               preserve_titles=getattr(self, 'operation_kind', None) == 'universal_release_review')
        self._current_journal_stages = stages
        from expert_stage_layout import refresh_build_context
        refresh_build_context(self)
        self._sync_journal_height()
        if not stages:
            self.journal_stage_scroll.hide()
            return False
        # In automatic mode one compact stage list REPLACES the old text log.
        compact = not self.log_detail_visible
        report_open = bool(getattr(self, '_journal_report_open', False))
        self.journal_stage_panel.setVisible(compact and not report_open)
        self.journal_stage_scroll.setVisible(compact and not report_open)
        self.log.setVisible(not compact and not report_open)
        while len(self.journal_stage_rows) < len(stages):
            line = StageStatusLabel()
            line.setObjectName('journalStageRow')
            line.setWordWrap(True)
            self.journal_stage_panel.layout().addWidget(line)
            self.journal_stage_rows.append(line)
        # Render all stages into a fixed-height scroll viewport. Keep the active
        # step on screen without changing the outer journal's dimensions.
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
            if stage['number'] == 4 and getattr(self,'_packaging_technology',''):
                title += ' · ' + self._packaging_technology
            row.setText(f"{stage['number']:02d}  {title}")
            row.setProperty('stageNumber', stage['number'])
            row.setProperty('stageTitle', title)
            row.setAccessibleName(f"{title} · {state}")
            row.setToolTip(f"{stage['number']}. {title} — {state}")
            self._set_journal_stage_percent(row, state, stage['number'])
            row.setProperty('stageStatus', state)
            row.setProperty('idleWarning', bool(getattr(self, '_idle_warning_issued', False) and state == 'Çalışıyor'))
            row.style().unpolish(row)
            row.style().polish(row)
            row.show()
        # Keep the journal viewport exactly the same size in every operation.
        # Additional stages scroll inside it without resizing the outer journal.
        # Fit visible rows within the existing 118px viewport; never enlarge the panel.
        self.journal_stage_scroll.setFixedHeight(min(118, max(28, 8 + 22 * len(stages))))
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
            self._summary_log_lines.append(stage_summary_line(number, title, stage['status']))
        if not self.log_detail_visible and self.usage_mode != 'automatic':
            self.log.setPlainText('\n'.join(self._summary_log_lines))
        self._set_stage_percentage(completed, count, result)
        return True

    def _set_journal_stage_percent(self, row, state, number):
        from journal_presentation import stage_percentage_label
        model = getattr(self, '_overall_progress', None)
        measured_stage = (model.stage + 1, model.stage_percent()) if model is not None else getattr(
            self, '_final_stage_percent', (None, None))
        label = stage_percentage_label(state, number, measured_stage)
        row.setProperty('stagePercent', label)
        row.setAccessibleName(f"{row.property('stageTitle')} · {label} · {state}")
        row.update()

    def _render_overall_progress(self):
        model = getattr(self, '_overall_progress', None)
        if model is None:
            return
        self.operation_progress.setRange(0, 100)
        self.operation_progress.setValue(model.percent())
        for row, stage in zip(self.journal_stage_rows, getattr(self, '_current_journal_stages', ())):
            self._set_journal_stage_percent(row, stage['status'], stage['number'])
        self.operation_progress.setVisible(True)
        self.progress_phase_title.show()
        self.progress_status.show()
        titles = ('Kaynak hazırlanıyor', 'Proje inceleniyor', 'Hazırlık ve testler', 'Derleme ve testler', 'Son kontroller')
        stages = getattr(self, '_current_journal_stages', [])
        active = next((stage for stage in stages if stage['status'] == 'Çalışıyor'), None)
        self.progress_phase_title.setText(active['title'] if active else titles[model.stage])
        self.progress_status.setText(f'%{model.percent()}')
        self.progress_status.setProperty('statusBadge', False)
        complete = sum(stage['status'] == 'Tamamlandı' for stage in getattr(self, '_current_journal_stages', []))
        self.progress_stage_count.setText(f'Aşama {min(model.stage + 1, 5)} / 5')
        self.progress_estimate_hint.setText(
            f'İşlem devam ediyor · ' + (getattr(self, '_build_milestone_label', '') or 'Doğrulanmış derleme adımı bekleniyor')
            if model.stage == 3 else
            f'Tamamlanan aşama: {complete}/5 · İşlem devam ediyor')
        self.progress_estimate_hint.setVisible(True)
        self.progress_status.setToolTip('')

    def _set_stage_percentage(self, completed, total, result=None):
        """Represent confirmed completed stages, never a speculative compiler percentage."""
        measured = getattr(self, '_measured_progress', None)
        self.progress_status.show()
        if result is None and getattr(self, '_overall_progress', None) is not None:
            self._render_overall_progress()
            return
        if result is None and measured is not None:
            return
        self.operation_progress.setRange(0, 100 if result is not None else 0)
        self.operation_progress.setVisible(result is not None)
        self.operation_progress.setValue(100 if result == 0 else getattr(self, '_final_overall_percent', 0))
        self.operation_progress.setTextVisible(False)
        self.progress_stage_count.setText(f'{completed}/{total} tamamlandı')
        self.progress_stage_count.setVisible(True)
        self.progress_status.setText('Tamamlandı' if result == 0 else 'Durduruldu' if result == 130 else 'Tamamlanamadı' if result is not None
                                     else 'İşlem devam ediyor…')
        self.progress_status.setToolTip('')
        state = ('failed' if result not in (None, 0, 130) else
                 'cancelled' if result == 130 else
                 'finished' if result == 0 else 'active')
        self.operation_progress.setProperty('progressState', state)
        self.progress_status.setProperty('progressState', state)
        self.progress_status.setProperty('statusBadge', result is not None)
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
        from journal_diagnostics import journal_visible
        view = self.log_filter.currentData() or 'important'
        batch = [line for line in self._pending_log_lines if journal_visible(line, view)]
        self._pending_log_lines.clear()
        if batch:
            # Replace the initial no-events notice when first real event arrives.
            if self.log.toPlainText() in ('Henüz hata kaydı yok.',
                                          'Henüz görüntülenecek önemli olay yok.'):
                self.log.clear()
            self._append_colored_log(batch)
            self.log.verticalScrollBar().setValue(self.log.verticalScrollBar().maximum())

    def _record_automatic_progress(self, message):
        import re
        # The source-owned build command can run for minutes without emitting
        # PACKAGING_PROGRESS. Count only completed compiler milestones, never
        # elapsed time or raw number of log lines.
        model = getattr(self, '_overall_progress', None)
        if model is not None and model.stage == 3 and not message.startswith('PACKAGING_PROGRESS='):
            from build_log_progress import BuildLogMilestones
            tracker = getattr(self, '_build_log_milestones', None)
            if tracker is None:
                tracker = BuildLogMilestones()
                self._build_log_milestones = tracker
            observed = tracker.accept(message)
            if observed is not None:
                fraction, label = observed
                model.observe({'phase': 'compiler-milestones', 'completed': round(fraction * 1000),
                               'total': 1000, 'unit': 'steps',
                               'work_offset': 0, 'work_share': 1})
                self._build_milestone_label = label
                self._render_overall_progress()
        if message.startswith('[1]'):
            self._build_log_milestones = None
            self._build_milestone_label = ''
        if not hasattr(self, '_automatic_progress_active'):
            self._reset_automatic_progress()
        if message.startswith('PACKAGING_WORKLOAD=') and getattr(self, '_overall_progress', None) is not None:
            from overall_progress import OverallProgress
            self._overall_progress = OverallProgress(plan=json.loads(message.split('=', 1)[1]))
            self._render_overall_progress()
            return
        if message.startswith('SOURCE_RESOURCE_AUDIT=') and getattr(self, '_overall_progress', None) is not None:
            try:
                self._overall_progress.workload(json.loads(message.split('=', 1)[1]))
                self._render_overall_progress()
            except (ValueError, TypeError, AttributeError):
                pass
        if message.startswith('PACKAGING_PROGRESS='):
            from packaging_contract import validate_progress
            try:
                measured = validate_progress(json.loads(message.split('=', 1)[1]))
            except (ValueError, TypeError, KeyError):
                return
            if measured.get('phase') == 'cleanup' and getattr(self, '_overall_progress', None) is not None:
                return
            self._measured_progress = measured
            if getattr(self, '_overall_progress', None) is not None:
                self._overall_progress.observe(measured)
                self._render_overall_progress()
                return
            percent = measured['percent']
            if (getattr(self, '_expert_test_only', False) and measured['phase'] == 'project-tests'
                    and percent is not None):
                self._final_stage_percent = (2, min(99, percent))
                for row in self.journal_stage_rows:
                    if row.property('stageNumber') == 2:
                        self._set_journal_stage_percent(row, row.property('stageStatus'), 2)
                self.progress_phase_title.setText('Proje testleri')
                self.progress_phase_title.show()
                self.progress_status.show()
            self.operation_progress.setRange(0, 100 if percent is not None else 0)
            self.operation_progress.setVisible(percent is not None)
            if percent is not None:
                self.operation_progress.setValue(percent)
            phase_name = {
                'source-preparation': 'Kaynak dosyaları hazırlanıyor',
                'source-copy': 'Kaynak dosyaları kopyalanıyor',
                'project-tests': 'Proje testleri çalıştırılıyor',
                'technology-build': 'Uygulama derleniyor',
                'cleanup': 'Geçici dosyalar temizleniyor',
            }.get(measured.get('phase'))
            if phase_name and getattr(self, '_overall_progress', None) is None:
                self.progress_phase_title.setText(phase_name)
            self.progress_status.setText(f'%{percent}' if percent is not None else '')
            self.progress_status.setVisible(percent is not None)
            if percent is not None:
                self.progress_estimate_hint.setText(
                    f"Doğrulanan iş: {measured['completed']}/{measured['total']} {measured['unit']}")
                self.progress_estimate_hint.show()
            return
        stage = re.fullmatch(r'\[(\d+)\]\s+(.+)', message.strip())
        if stage:
            if getattr(self, '_overall_progress', None) is not None:
                self._overall_progress.enter(int(stage.group(1)))
                self._render_overall_progress()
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
                self._measured_progress = None
                self.operation_progress.setRange(0, 0)
                self.operation_progress.setTextVisible(False)
                self.operation_progress.setVisible(getattr(self, '_overall_progress', None) is not None)
                self.progress_phase_title.setText(stage.group(2).strip().rstrip('.') + '…')
                self.progress_status.setText('')
                self.progress_status.hide()
                if getattr(self, '_overall_progress', None) is not None:
                    self._render_overall_progress()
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
        elif message.startswith('WORKSPACE_CLEANUP_DETAIL='):
            try:
                detail = json.loads(message.split('=', 1)[1])
                self._cleanup_detail = detail
                self._set_automatic_progress('cleanup', 'Başarısız · ' + str(detail.get('code')))
                self.automatic_progress_rows['cleanup'][1].setToolTip(
                    str(detail.get('failed_path')) + '\n' + str(detail.get('reason')))
            except (ValueError, TypeError, KeyError):
                pass
        elif message.startswith('WORKSPACE_CLEANUP='):
            if message == 'WORKSPACE_CLEANUP=completed':
                self._cleanup_detail = None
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
        model = getattr(self, '_overall_progress', None)
        self._final_overall_percent = model.percent() if model is not None else 0
        if model is not None:
            self._final_stage_percent = (model.stage + 1, model.stage_percent())
            self._overall_progress_timer.stop()
            durations = model.finish(result == 0)
            if durations:
                self.config.setdefault('packaging_duration_profiles', {})[self._overall_profile_key] = durations
                self._save_config()
            self._overall_progress = None
        self.progress_estimate_hint.hide()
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
                self._set_automatic_progress(key, 'Atlandı' if result == 0 else
                                             'Başlamadı · işlem durduruldu' if result == 130 else
                                             'Başlamadı · önceki aşama başarısız')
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

    def _remember_automatic_target(self, value):
        self._automatic_target = (self._expert_profile_context(), value.strip())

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
        self.brand_title.setVisible(self.width() >= 1000)
        self.brand_subtitle.setVisible(self.width() >= 1000)
        self.github_status.setVisible(self.width() >= 900)

    def _refresh_button_presentation(self):
        from visual_identity import apply as apply_identity
        from action_layout import standardize_buttons
        apply_identity(self)
        standardize_buttons(self)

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
                if action in ('test', 'build'):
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
        # No legacy job or actions tab is constructed in RecoveryPanel.
        # All expert controls are bound here to its existing validated handlers.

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
        self._update_compact_journal()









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
            profile_form = QFormLayout(profile_card)
            profile_form.setContentsMargins(0, 0, 0, 0)
            profile_form.setHorizontalSpacing(12)
            profile_form.setVerticalSpacing(12)
            profile_form.setLabelAlignment(Qt.AlignLeft | Qt.AlignVCenter)
            profile_form.setFormAlignment(Qt.AlignLeft | Qt.AlignTop)
            profile_form.setFieldGrowthPolicy(QFormLayout.FieldsStayAtSizeHint)
            profile_note = QLabel('Algılanan bilgiler öneridir; eksik olanları düzenleyebilirsiniz. Doğrulama test veya derleme kanıtı değildir.')
            profile_note.setWordWrap(True)
            profile_note.setObjectName('expertProfileHelp')
            advanced_profile_card = QWidget()
            advanced_profile_card.setObjectName('expertProjectAdvancedProfile')
            advanced_profile_form = QFormLayout(advanced_profile_card)
            advanced_profile_form.setContentsMargins(0, 0, 0, 0)
            advanced_profile_form.setHorizontalSpacing(12)
            advanced_profile_form.setVerticalSpacing(12)
            advanced_profile_form.setLabelAlignment(Qt.AlignLeft | Qt.AlignVCenter)
            advanced_profile_form.setFormAlignment(Qt.AlignLeft | Qt.AlignTop)
            advanced_profile_form.setFieldGrowthPolicy(QFormLayout.FieldsStayAtSizeHint)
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
                caption.setFixedWidth(240)
                field.setFixedSize(520, 44)
                field.setSizePolicy(QSizePolicy.Fixed, QSizePolicy.Fixed)
                # Keep five essential editable rows visible without pushing the
                # primary action beneath the scroll. Secondary metadata remains
                # editable in the stage's Advanced tools (same bound widgets).
                form = profile_form if key in ('name', 'technology', 'entry', 'recipe', 'version') else advanced_profile_form
                form.addRow(caption, field)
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
            extra_toggle_row = QHBoxLayout()
            extra_toggle_row.setContentsMargins(0, 0, 0, 0)
            extra_toggle_row.setSpacing(12)
            extra_toggle_row.addSpacing(252)  # 240 px labels + 12 px form gap
            extra_toggle = QPushButton('Ek Bilgiler  ▾')
            extra_toggle.setObjectName('expertProfileExtraToggle')
            extra_toggle.setProperty('navigationOnly', True)
            extra_toggle.setProperty('buttonRole', 'compact')
            extra_toggle.setCheckable(True)
            extra_toggle.setFixedSize(520, 44)
            extra_toggle.setToolTip('Yayıncı, uygulama simgesi, uygulama kimliği ve proje adresi')
            extra_toggle_row.addWidget(extra_toggle)
            extra_toggle_row.addStretch(1)
            config_section['field_layout'].addLayout(extra_toggle_row)
            extra_details = QWidget()
            extra_details.setObjectName('expertProfileExtraDetails')
            extra_details_row = QHBoxLayout(extra_details)
            extra_details_row.setContentsMargins(0, 0, 0, 0)
            extra_details_row.setSpacing(0)
            extra_details_row.addWidget(advanced_profile_card)
            extra_details_row.addStretch(1)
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
            expert_source_layout.addWidget(category_caption, 0, 0)
            expert_source_layout.addWidget(self.category_choice, 0, 1)
            self.expert_category_caption = category_caption

            app_caption = QLabel('Katalog kaydı (isteğe bağlı)')
            app_caption.setObjectName('expertSourceFieldLabel')
            self.expert_app_selection = QComboBox()
            self.expert_app_selection.setObjectName('expertSourceApplicationChoice')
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
            expert_source_layout.addWidget(app_caption, 1, 0)
            expert_source_layout.addWidget(app_choice_frame, 1, 1)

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
            expert_source_layout.addWidget(source_caption, 2, 0)
            choice_group.setFixedWidth(source_mode_width)
            choice_group.setFixedHeight(44)
            expert_source_layout.addWidget(choice_group, 2, 1)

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
            self.expert_source_path = AutomaticSourceDropField()
            self.expert_source_path.setObjectName('expertSourceDropField')
            self.expert_source_path.setReadOnly(True)
            self.expert_source_path.setFixedSize(source_control_width, 44)
            self.expert_source_path.setAcceptDrops(True)
            self.expert_source_path.setPlaceholderText(SOURCE_PLACEHOLDER)
            self.expert_source_path.setCursor(Qt.PointingHandCursor)
            self.expert_source_path.setToolTip('Dosya, ZIP/RAR/7z veya klasör seçmek için tıklayın ya da buraya sürükleyin')
            self.expert_source_path.sourcePickerRequested.connect(
                lambda: self._choose_unified_local_source(independent=True))
            self.expert_source_path.sourceDropped.connect(self._accept_expert_local_source)
            self.expert_source_local_group = self.expert_source_path
            source_area_layout.addWidget(self.expert_source_path)
            self.expert_source_area_stack = source_area_layout
            source_area.setFixedWidth(source_control_width)
            source_area.setFixedHeight(44)
            expert_source_layout.addWidget(source_area_label, 3, 0)
            expert_source_layout.addWidget(source_area, 3, 1)
            self.expert_source_panel = expert_source
            source_details.insertWidget(0, expert_source)
        self.workflow_header.hide()
        for button in (self.github_source_button, self.local_source_button, self.local_mode_button, self.actions_mode_button):
            button.hide()
        for button, _ in self.stage_panels[:7]:
            button.hide()
        labels = self._workflow_stage_labels(self.category_choice.currentText() == 'Chrome / Edge Eklentileri')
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
        self.workflow_execution_choice.setVisible(self.category_choice.currentText() != 'Chrome / Edge Eklentileri')
        # The expert stage is already selected by the shared horizontal tabs.
        self.workflow_stage_choice.hide()
        for label in self.workflow_toolbar_labels:
            label.setVisible(label.text() != 'Aşama' and self.workflow_toolbar.width() >= 700
                             and (label.text() != 'Çalıştırma' or self.workflow_execution_choice.isVisible()))
        self.nav_scroll.setFixedHeight(44)
        self._fit_workflow_height()

    def _fit_workflow_height(self):
        margins = self.sidebar.layout().contentsMargins()
        height = margins.top() + margins.bottom() + self.nav_scroll.height() + 4
        if not self.workflow_header.isHidden():
            height += self.workflow_header.sizeHint().height() + self.sidebar.layout().spacing()
        # Source selection now lives in the stage body, not the sidebar.
        self.sidebar.setFixedHeight(height)
        self.work_surface.layout().invalidate()
        self.work_surface.layout().activate()

    def _update_workflow_visibility(self, *_):
        workflow_pages = [page for _, page in self.stage_panels[:7]]
        page = self.stage_stack.currentWidget()
        if isinstance(page, QScrollArea):
            page = page.widget()
        visible = getattr(self, '_busy_view_mode', self.usage_mode) == 'manual' and page in workflow_pages
        self.sidebar.hide()  # Expert controls belong to the selected page.
        self.source_label.hide()
        self.execution_label.hide()
        self.mode_summary.hide()
        self.mode_switch.setToolTip(self.mode_summary.text())
        self.recovery_button.hide()
        self._reflow_workflow_steps()

    def _navigate_primary_section(self, key, page_index):
        self.stage_stack.setCurrentIndex(page_index)
        self._mark_primary_navigation(key)
        return True

    def _set_usage_mode(self, mode, *, persist=True):
        if mode == 'manual' and persist and hasattr(self, 'expert_action_pages'):
            self._open_expert_overview()
            return
        if mode not in ('automatic', 'manual'):
            raise ValueError('Bilinmeyen kullanım modu')
        if self.thread is not None:
            self._busy_view_mode = mode
            if mode == 'automatic':
                self.stage_stack.setCurrentWidget(self.home_page)
            else:
                self._select_stage(0)
            self._mark_primary_navigation(mode)
            self.current_stage_title.setText('Otomatik Mod' if mode == 'automatic' else 'Hazırlık')
            self._update_workflow_visibility()
            self._enable_navigation_controls()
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
                                  'java-package-candidate':'Java uygulaması'}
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
                    'java': 'Java', 'browser-extension': 'Tarayıcı eklentisi',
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
        from output_paths import desktop_path
        destination = desktop_path()
        destination = (destination if destination.is_dir() else Path.home()) / 'Package-Pilotage-Ciktilar'
        output = QLineEdit(str(destination))
        output.setProperty('automaticOutputFolder', str(destination))
        output_row = QHBoxLayout()
        output_row.addWidget(output)
        output_pick = QPushButton('Değiştir…')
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

    def _start_expert_stage_package(self, checked=False, *, automatic=False):
        """Stage 5 packages the Stage 1 source with Stage 2/4 settings.

        Never open the retired generic information dialog, and never launch
        on a format-change event. The existing generic_exe backend remains the
        authority for inspection, tests, build, package hashes and validation.
        """
        if self.thread is not None:
            QMessageBox.information(self, 'PackPilot', 'Devam eden işlem tamamlanmalı.')
            return
        if not self._expert_execution_ready():
            return
        context = self._expert_profile_context()
        values = {key: field.text().strip() for key, field in self.expert_profile_inputs.items()}
        from expert_project_profile import validation_problems
        from source_package_adapter import supported_customization_adapter
        detected = getattr(self, '_expert_source_detected_profile', {})
        adapter = supported_customization_adapter(detected)
        issues = validation_problems(
            context, values,
            local_exists=(Path(context[2]).expanduser().exists()
                          if context[2] and context[1] == 'computer' else True),
            payload_recipe=adapter == 'inno-payload',
            source_version_locked=detected.get('_version_editable') is False)
        if issues:
            QMessageBox.warning(self, 'Paketleme bilgileri eksik',
                                'Proje Yapılandırması aşamasında tamamlayın:\n\n' +
                                '\n'.join('• ' + item for item in issues))
            return
        from package_customization_panel import load
        from package_customization_rules import validate_settings
        from generic_windows_setup import valid_version
        # The project profile contains the read-only source version. Never
        # use it as the requested release version, even when the recipe declares
        # a syntactically valid release number.
        package_values = (self.package_customization_read()
                          if hasattr(self, 'package_customization_read') else {})
        target_version = str(package_values.get('version') or '').strip()
        verified = getattr(self, '_expert_package_customization_verified', None)
        if not valid_version(target_version) or not (isinstance(verified, tuple) and
                len(verified) == 2 and verified[0] == context and
                verified[1] == package_values):
            QMessageBox.warning(self, 'Hedef sürüm doğrulanmadı',
                'Paket Yapılandırması bölümünde hedef sürümü elle girip Kaydet ve doğrula seçin.')
            return
        # Package identity is authoritative for the deliverable; project/source
        # metadata remains read-only and unchanged.
        values['name'] = str(package_values.get('name') or values['name']).strip()
        values['publisher'] = str(package_values.get('publisher') or values['publisher']).strip()
        unsupported = validate_settings(load(self), adapter=adapter)
        if unsupported:
            QMessageBox.warning(self, 'Paket yapılandırması',
                'Seçilen seçenekler mevcut derleme tarifine uygulanamıyor. Paket Yapılandırması aşamasında varsayılanlara dönün veya desteklenen ayarları seçin:\n\n' + '\n'.join(unsupported))
            return
        windows_suite = getattr(self, '_expert_source_composite', False)
        source_path = context[2]
        section = self._expert_stage_sections[4]
        fmt = section['package_format_choice']
        folder = self.expert_package_output_folder
        output_path = folder.text().strip()
        if not output_path:
            QMessageBox.warning(self, 'Çıktı klasörü', 'Paket klasörünü seçin.')
            return
        # A valid source-bound Test Merkezi receipt is required by the backend;
        # navigation stays unrestricted, and build-time artifact checks remain separate.
        preview = (f"Uygulama: {values['name']}\nHedef sürüm: {target_version}\n"
                   f"Kaynak: {source_path}\nÇıktı biçimi: {fmt.currentText()}\n"
                   f"Hedef: {output_path}\n\n"
                   'Kaynak testleri önceki Test Merkezi kanıtından doğrulanır; '
                   'derleme ve paket kontrolleri ayrıca çalışır. '
                   'Bu işlem imza veya GitHub yayını yapmaz.\n\n'
                   + ('Kapcatch Windows tarifi çalıştırılır. Proje bağımlılıkları geçici çalışma alanına indirilir.\n\n'
                      if windows_suite else '')
                   + 'Paketi hazırlamak için onaylıyor musunuz?')
        if not automatic and QMessageBox.question(self, 'Paketleme ön izlemesi', preview,
                                QMessageBox.Yes | QMessageBox.No,
                                QMessageBox.No) != QMessageBox.Yes:
            return
        def field(text):
            return QLineEdit(str(text or ''))
        source = field(source_path)
        source.setProperty('managedAutomatic', False)
        source.setProperty('expertSourceMode', context[1])
        source.setProperty('expectedCommit', self._expert_source_commit)
        source.setProperty('windowsSuite', windows_suite)
        # generic_exe --entry is a Python entry override, not Electron main.js.
        technology = values['technology'].lower()
        entry = field(values['entry'] if 'python' in technology and not windows_suite else '')
        native_name = getattr(self, '_expert_native_name', '')
        name = field(native_name if not getattr(self, '_expert_approved_setup', None) and native_name and values['name'] == self._expert_display_name
                     else values['name'])
        version = field(target_version)
        publisher = field(values['publisher'])
        is_extension = values['technology'] == 'Tarayıcı eklentisi'
        icon = field('' if is_extension or windows_suite else values['icon'])
        windowed = QCheckBox() if is_extension or windows_suite else self.expert_build_windowed
        url = field(values['url'])
        app_id = field(values['app_id'])
        recipe = QComboBox()
        # The CLI --recipe selector expects a concrete .NET project path.
        # Electron/Node script hints belong to Stage 2 and must not be passed
        # as an unrelated .NET recipe override.
        recipe_path = values['recipe'] if values['recipe'].lower().endswith(
            ('.csproj', '.fsproj', '.vbproj')) else ''
        recipe.addItem('Kaynakta algılanan .NET projesi' if recipe_path else 'Otomatik seçim', recipe_path)
        self._start_generic_package(
            source, entry, name, folder, windowed, fmt,
            version, publisher, icon, recipe, url, app_id,
            None if windows_suite else self.expert_package_license, self.expert_build_tools,
            require_test_evidence=True)

    def _start_generic_package(self, source, entry, name, output, windowed,
                               package_format, version, publisher, icon_path, recipe_choice=None,
                               project_url=None, persistent_id=None, license_path=None, allow_tools=None,
                               require_test_evidence=False):
        if self.thread is not None:
            return
        # The generic entry point and Automatic Mode also honour package intent.
        # Never silently discard an unsupported installer override.
        from package_customization_panel import load
        from package_customization_rules import validate_settings
        from source_package_adapter import supported_customization_adapter
        adapter = supported_customization_adapter(getattr(self, '_expert_source_detected_profile', {}))
        rejected = validate_settings(load(self), adapter=adapter if require_test_evidence else 'inno')
        if rejected:
            QMessageBox.warning(self, 'Paket yapılandırması',
                'Seçili uygulamanın paket tercihlerinden bazıları bu derleme motorunda henüz uygulanamıyor.\n'
                'Önce Paket Yapılandırması aşamasında bu değerleri varsayılana alın:\n\n'
                + '\n'.join(rejected))
            return
        from generic_exe import package_name, repository

        raw = source.text().strip()
        if not raw:
            QMessageBox.warning(self, 'Kaynak gerekli', 'Bir dosya, klasör veya GitHub deposu seç.')
            return
        mode = source.property('expertSourceMode')
        local = mode == 'computer' or (mode != 'github' and Path(raw).expanduser().exists())
        if local:
            source_args = ['--source', raw]
        else:
            try:
                source_args = ['--github', repository(raw)]
            except ValueError as exc:
                QMessageBox.warning(self, 'Kaynak bulunamadı', str(exc))
                return
        # Preview is advisory; backend repeats the validation in its isolated source copy.
        selected_recipe = recipe_choice.currentData() if recipe_choice is not None else None
        windows_suite = source.property('windowsSuite')
        custom_recipe = None
        if local and Path(raw).is_dir() and not windows_suite and package_format.currentData() in ('setup', 'auto'):
            try:
                from project_roots import resolve_project_root
                from source_windows_recipe import discover
                custom_recipe = discover(resolve_project_root(Path(raw).resolve()))
            except (OSError, ValueError) as exc:
                QMessageBox.warning(self, 'Windows derleme tarifi', str(exc))
                return
        if local and not (windows_suite or custom_recipe):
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
        if destination and destination == output.property('automaticOutputFolder'):
            try:
                from package_output_folder import ensure_output_folder
                ensure_output_folder(destination, raw)
            except (OSError, ValueError) as exc:
                QMessageBox.warning(self, 'Çıktı klasörü oluşturulamadı', str(exc))
                return
        if not destination or not Path(destination).expanduser().is_dir():
            QMessageBox.warning(self, 'Paket klasörü gerekli', 'Var olan bir çıktı klasörü seç.')
            return
        try:
            filename = package_name(name.text())
        except ValueError as exc:
            QMessageBox.warning(self, 'Paket adı', str(exc))
            return
        if local and Path(raw).is_dir() and not (windows_suite or custom_recipe or adapter == 'inno-payload'):
            try:
                from packaging_contract import identity
                identity(Path(raw), filename, version.text() or '0.0.0', publisher.text(),
                         project_url=project_url.text().strip() if project_url is not None else '',
                         app_id=persistent_id.text().strip() if persistent_id is not None else '',
                         license_file=license_path.text().strip() or None if license_path is not None else None)
            except (OSError, ValueError) as exc:
                QMessageBox.warning(self, 'Proje kimliği gerekli', str(exc))
                return
        command = [sys.executable, str(ROOT / 'generic_exe.py'), *source_args,
                   '--name', filename, '--output', destination, '--authorized',
                   '--use-suite-source-identity',
                   '--package-format', package_format.currentData(),
                   '--version', version.text().strip(), '--publisher', publisher.text().strip()]
        # A precise, non-secret installer preference contract is validated in
        # the isolated source work copy before expensive project tests/builds.
        from package_customization_panel import load as load_package_profile
        from package_customization_rules import DEFAULTS
        request = load_package_profile(self)
        selected = {key: request[key] for key in DEFAULTS
                    if key in request and request[key] != DEFAULTS[key]}
        if selected:
            command.extend(['--customization-json', json.dumps(selected, ensure_ascii=False)])
        approved_setup = getattr(self, '_expert_approved_setup', None)
        if require_test_evidence and approved_setup:
            command.extend(['--approved-setup', str(approved_setup[1]),
                            '--approved-setup-sha256', approved_setup[2]])
        # An explicit first-use enrollment prompt is shared by every source project.
        # Do not rely on the catalog or on an application-specific build recipe.
        if local and package_format.currentData() in ('setup', 'auto'):
            try:
                from source_signing_bridge import needs_public_key, signing_app_id, bound_public_hex
                if needs_public_key(raw):
                    signing_app = signing_app_id(filename)
                    current = key_status(SIGNING_SETTINGS, signing_app)
                    if current is None:
                        answer = QMessageBox.question(
                            self, 'Ed25519 imza anahtarı gerekli',
                            f'{filename} kaynağında güncelleme doğrulaması için açık anahtar eksik.\n\n'
                            'Bu uygulamaya özel yeni Ed25519 anahtar çifti güvenli yerel dizinde oluşturulsun mu?\n'
                            'Özel anahtar kaynak klasörüne veya GitHub’a kopyalanmaz.\n'
                            'Açık anahtar yalnız geçici paketleme kopyasına aktarılır.\n\n'
                            'Mevcut kurulu sürümlerin güven anahtarı otomatik değiştirilmez; '
                            'güvenli güncelleme geçişi doğrulanmadan yayın yapılmaz.',
                            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                            QMessageBox.StandardButton.No)
                        if answer != QMessageBox.StandardButton.Yes:
                            return
                        current, created = provision_missing_key(SIGNING_SETTINGS, signing_app)
                        if created:
                            self._refresh_signing_status()
                    # Fail early on unavailable or altered local private material.
                    bound_public_hex(SIGNING_SETTINGS, signing_app)
                    command.extend(['--signing-config', str(SIGNING_SETTINGS),
                                    '--signing-app', signing_app])
            except (OSError, ValueError, SigningError, BadZipFile) as exc:
                QMessageBox.warning(self, 'Ed25519 imza ön kontrolü', str(exc))
                return
        if require_test_evidence:
            command.append('--require-test-evidence')
        if source.property('expectedCommit'):
            command.extend(['--expected-commit', source.property('expectedCommit')])
        if package_format.currentData() == 'setup' or source.property('managedAutomatic') or windows_suite or custom_recipe:
            command.extend(['--managed-jobs', str(Path.home() / '.package-pilotage' / 'Jobs')])
        else:
            command.extend(['--source-recipe-jobs', str(Path.home() / '.package-pilotage' / 'Jobs')])
        for option, field in (('--project-url', project_url), ('--app-id', persistent_id),
                              ('--license-file', license_path)):
            if field is not None and field.text().strip():
                command.extend([option, field.text().strip()])
        if entry.text().strip() and not windows_suite:
            command.extend(['--entry', entry.text().strip()])
        if selected_recipe and not windows_suite:
            command.extend(['--recipe', selected_recipe])
        if windowed.isChecked() and not windows_suite:
            command.append('--window')
        if allow_tools is not None:
            approved = allow_tools.isChecked()
            if approved:
                command.append('--allow-build-tool-downloads')
            self.config['allow_temporary_build_tools'] = approved
            self._save_config()
        if icon_path.text().strip() and not windows_suite:
            command.extend(['--icon', icon_path.text().strip()])
        self._launch(command, 'Proje türünü tanı ve paket hazırla',
                     workflow_stages=['Kaynağı hazırla', 'Proje türünü tanı',
                                      'Bağımlılıkları ve testleri çalıştır', 'Paketi oluştur', 'Paketi doğrula'])

    def _automatic_build(self):
        self._start_automatic_stages(release=False)

    def _start_automatic_stages(self, *, release, target_version='', setup=False, reuse_test=False):
        if self.thread is not None or getattr(self, '_automatic_stages', None):
            return
        context = self._expert_profile_context()
        if not context[2]:
            QMessageBox.warning(self, 'Kaynak gerekli', 'Önce bir kaynak seçin.')
            return
        self._automatic_stages = {
            'context': context, 'phase': 'source', 'release': release,
            'version': target_version, 'setup': setup, 'reuse_test': reuse_test,
        }
        target_context, version = getattr(self, '_automatic_target', (None, ''))
        if not target_version and target_context == context:
            self._automatic_stages['version'] = version
        self._remember_automatic_build(self._automatic_stages)
        self._check_expert_source()

    def _remember_automatic_build(self, pending):
        saved = {key: pending[key] for key in ('version', 'release', 'setup')}
        saved['context'] = list(pending['context'])
        self.config['pending_automatic_build'] = saved
        self._save_config()
        self._refresh_pending_build_button()

    def _refresh_pending_build_button(self):
        pending = self.config.get('pending_automatic_build')
        self.automatic_resume_build.setVisible(isinstance(pending, dict))
        if isinstance(pending, dict):
            matches = pending.get('context') == list(self._expert_profile_context())
            self.automatic_resume_build.setEnabled(matches and self.thread is None)
            self.automatic_resume_build.setToolTip(
                'Doğrulanmış kaynak testleri yeniden kullanılabilir.' if matches
                else 'Devam etmek için bekleyen işin kaynağını yeniden seçin.')

    def _resume_automatic_build(self):
        pending = self.config.get('pending_automatic_build')
        if isinstance(pending, dict) and pending.get('context') == list(self._expert_profile_context()):
            self._start_automatic_stages(release=bool(pending.get('release')),
                                         target_version=pending.get('version', ''),
                                         setup=bool(pending.get('setup')), reuse_test=True)

    def _automatic_source_ready(self, context):
        pending = getattr(self, '_automatic_stages', None)
        if not pending or pending['phase'] != 'source' or pending['context'] != context:
            return
        self._automatic_stages = None
        if not self._expert_execution_ready():
            return
        if not self._validate_expert_configuration():
            self._open_expert_section('expert-config')
            return
        from package_customization_panel import load
        from package_customization_rules import validate_settings
        from source_package_adapter import supported_customization_adapter
        profile = self._expert_source_detected_profile
        adapter = supported_customization_adapter(profile)
        settings = load(self)
        problems = validate_settings(settings, adapter=adapter)
        if problems:
            QMessageBox.warning(self, 'Desteklenmeyen paket seçenekleri', '\n'.join(problems))
            return
        from package_output_folder import ensure_output_folder
        folder = self.expert_package_output_folder
        target = settings.get('output') or folder.property('automaticOutputFolder')
        try:
            if target == folder.property('automaticOutputFolder'):
                ensure_output_folder(target, context[2])
        except (OSError, ValueError) as exc:
            QMessageBox.warning(self, 'Çıktı klasörü oluşturulamadı', str(exc))
            return
        folder.setText(target)
        version = (pending['version'] or settings.get('version') or profile.get('version')
                   or self.version.text().strip())
        if not version:
            self._open_expert_section('expert-customize')
            self.package_customization_focus_version()
            return
        self.package_customization_prepare_automatic(version, target)
        if not self._expert_package_customization_verified:
            self._open_expert_section('expert-customize')
            return
        pending['version'] = self.version.text().strip()
        self._remember_automatic_build(pending)
        pending['phase'] = 'test'
        self._automatic_stages = pending
        self._run_expert_action('test')
        if self.thread is None:
            self._automatic_stages = None

    def _continue_automatic_build(self, pending):
        context = pending['context']
        if context != self._expert_profile_context() or self._expert_last_test not in (
                (context, self._expert_source_commit, 0),
                (context, self._expert_source_commit, 'compiled-test-required')):
            return
        pending['phase'] = 'build'
        self._automatic_stages = pending
        if pending.get('setup'):
            formats = self._expert_stage_sections[4]['package_format_choice']
            formats.setCurrentIndex(formats.findData('setup'))
        self._start_expert_stage_package(automatic=True)
        if self.thread is None:
            self._automatic_stages = None

    def _automatic_import_package(self):
        if self.thread is not None:
            return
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
        self._ready_package_pending = {'app': self.current_app(), 'artifact': artifact,
                                      'version': self.version.text().strip(), 'command': tuple(command)}
        self._launch(command, 'Hazır paketin receipt, SHA-256, Ed25519 ve updater manifest doğrulaması',
                     workflow_stages=['Paket bulundu', 'Dosya sağlamlığı doğrulanıyor',
                                      'Güvenlik imzası kontrol ediliyor',
                                      'Önceki işlem kanıtları inceleniyor'])

    def _resume_ready_package(self):
        if self.thread is not None:
            return
        pending = self._ready_package_pending
        if not pending:
            return
        if APPLICATIONS.get(self.app_choice.currentText()) != pending['app']:
            QMessageBox.warning(self, 'Uygulama seçimi değişti',
                                'Hazır paketi aynı uygulama seçiliyken yeniden inceleyin.')
            return
        version = pending['version'] or self.version.text().strip()
        try:
            from common_release_layout import layout
            destination = layout(pending['app'], version)
        except (OSError, ValueError) as exc:
            QMessageBox.warning(self, 'Paket sürümü gerekli', str(exc))
            return
        key = self._release_public_key()
        if not key:
            return
        question = (f"{pending['app']} {version}\nPaket: {pending['artifact']}\n"
                    f'Taslak hedefi: {destination.release_repository} / {destination.tag}\n\n'
                    'Kaynak, test, paket ve imza kanıtları yeniden doğrulanacak. '
                    'Aynı pakete ait tek bir doğrulanmış iş varsa ortak akış sürdürülecek; '
                    'eksik kanıtlar başarılı sayılmayacak. Gerekiyorsa kayıtlı anahtarla imzalanacak '
                    've gerçek GitHub taslağına dosyalar yüklenecek.\n\n'
                    'Resmî yayın yapılmaz; yayın için ayrıca açık onay gerekir. Devam edilsin mi?')
        if QMessageBox.question(self, 'Hazır paketten GitHub taslağına devam onayı', question,
                QMessageBox.Yes | QMessageBox.No, QMessageBox.No) != QMessageBox.Yes:
            return
        self._launch([sys.executable, str(ROOT / 'ready_package_pipeline.py'),
            '--artifact', pending['artifact'], '--app', pending['app'],
            '--expected-version', version, '--jobs', str(ROOT / 'Jobs'),
            '--config', str(SIGNING_SETTINGS), '--trusted-key', key, '--approve-draft'],
            'Hazır paket → kaynak/test/imza kanıtları → ortak GitHub taslak akışı',
            workflow_stages=['Hazır paketi eşleştir', 'Kaynak ve test kanıtlarını doğrula',
                             'İmza ve taslak dosyalarını doğrula'])

    def _open_release_preparation(self, *, automatic=False, automatic_app=None, resume=None):
        from release_preparation_dialog import open_preparation
        open_preparation(self, ROOT, SIGNING_SETTINGS, CATEGORIES,
                         automatic=automatic, automatic_app=automatic_app, resume=resume)

    def _refresh_pending_release_button(self):
        from pending_release import candidates
        pending = candidates(self.config)
        button = self.automatic_resume_release
        button.setVisible(bool(pending))
        button.setToolTip(f'{len(pending)} bekleyen yayın' if pending else '')

    def _resume_pending_release(self):
        from pending_release import candidates, label
        pending = candidates(self.config)
        if not pending or self.thread is not None:
            return
        index = 0
        if len(pending) > 1:
            labels = [label(item) for item in pending]
            selected, ok = QInputDialog.getItem(self, 'Yayına devam et', 'Bekleyen Setup',
                                                labels, 0, False)
            if not ok:
                return
            index = labels.index(selected)
        candidate = pending[index]
        if not Path(candidate['artifact']).is_file():
            filename, _ = QFileDialog.getOpenFileName(
                self, 'Taşınan Setup dosyasını yeniden seç', str(Path.home()), 'Windows Setup (*.exe)')
            if not filename:
                return
            candidate = {**candidate, 'artifact': filename}
        self._open_release_preparation(resume=candidate)

    def _offer_automatic_release_preparation(self, context, artifact):
        if (self.thread is not None or context != self._expert_profile_context()
                or artifact != self._release_preparation_context.get('artifact')):
            return
        app = context[0] or getattr(self, '_automatic_local_release_app', None)
        self._open_release_preparation(automatic=True, automatic_app=app)

    def _automatic_history(self):
        self._set_usage_mode('automatic')
        self.result_panel.setVisible(False)
        self._open_history_page(automatic=True)

    def _history_back(self):
        self._automatic_history_return = False
        self._open_dashboard()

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
        publisher_body = QWidget()
        publisher_layout = QVBoxLayout(publisher_body)
        publisher_layout.setContentsMargins(12, 14, 12, 12)
        publisher_layout.setSpacing(10)
        publisher_title = QLabel('Geliştirici profili')
        publisher_title.setObjectName('releaseChooserHeading')
        publisher_layout.addWidget(publisher_title)
        publisher_hint = QLabel('Windows yayıncı adını ilgili depo veya kendi depoların için açıkça kaydet.')
        publisher_hint.setObjectName('releaseChooserSubtitle')
        publisher_hint.setWordWrap(True)
        publisher_layout.addWidget(publisher_hint)
        self.settings_publisher_name = QLineEdit()
        self.settings_publisher_name.setObjectName('settingsPublisherName')
        self.settings_publisher_name.setMaxLength(80)
        self.settings_publisher_name.setPlaceholderText('Örn. mburakharput')
        publisher_layout.addWidget(QLabel('Windows yayıncısı · Seçili depo'))
        publisher_layout.addWidget(self.settings_publisher_name)
        publisher_buttons = QGridLayout()
        publisher_buttons.setHorizontalSpacing(8)
        publisher_buttons.setVerticalSpacing(8)
        repo_button = QPushButton('Bu depo için kaydet')
        owner_button = QPushButton('Hesabımın tüm depolarında kullan')
        repo_button.clicked.connect(lambda: self._save_settings_publisher(False))
        owner_button.clicked.connect(lambda: self._save_settings_publisher(True))
        repo_button.setMinimumHeight(44)
        owner_button.setMinimumHeight(44)
        repo_button.setMinimumWidth(0)
        owner_button.setMinimumWidth(0)
        repo_button.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        owner_button.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        publisher_buttons.addWidget(repo_button, 0, 0)
        publisher_buttons.addWidget(owner_button, 1, 0)
        publisher_layout.addLayout(publisher_buttons)
        info = QLabel('Yayıncı bilgisi yalnızca onayla kaydedilir. AppId ve imza anahtarları değiştirilmez.')
        info.setWordWrap(True)
        publisher_layout.addWidget(info)
        publisher_layout.addSpacing(10)
        signing_folder_title = QLabel('Ed25519 imza anahtarları · Ortak klasör')
        signing_folder_title.setObjectName('releaseChooserHeading')
        publisher_layout.addWidget(signing_folder_title)
        signing_folder_help = QLabel('Tüm uygulamaların anahtarları aynı konumda tutulur. Klasörü değiştirirken mevcut kayıtlar parmak iziyle doğrulanarak taşınır.')
        signing_folder_help.setWordWrap(True)
        publisher_layout.addWidget(signing_folder_help)
        signing_folder_row = QHBoxLayout()
        self.settings_key_directory = QLineEdit(str(configured_signing_directory(SIGNING_SETTINGS)))
        self.settings_key_directory.setReadOnly(True)
        self.settings_key_directory.setObjectName('settingsKeyDirectory')
        self.settings_key_directory.setToolTip('Özel anahtarlar için yerel, eşitlenmeyen bir dizin tercih edin.')
        signing_folder_row.addWidget(self.settings_key_directory, 1)
        choose_keys_folder = QPushButton('Klasör seç ve taşı…')
        choose_keys_folder.setObjectName('secondaryButton')
        choose_keys_folder.clicked.connect(self._choose_signing_directory)
        choose_keys_folder.setMinimumHeight(44)
        choose_keys_folder.setMinimumWidth(0)
        signing_folder_row.addWidget(choose_keys_folder)
        publisher_layout.addLayout(signing_folder_row)
        publisher_layout.addStretch(1)
        publisher_page.setWidget(publisher_body)
        tabs.addTab(publisher_page, 'Geliştirici Profili')

        tools_scroll = QScrollArea()
        tools_scroll.setWidgetResizable(True)
        tools_scroll.setFrameShape(QFrame.NoFrame)
        tools_body = QWidget()
        tools_layout = QVBoxLayout(tools_body)
        tools_layout.setContentsMargins(12, 14, 12, 12)
        tools_layout.setSpacing(10)
        tools_title = QLabel('Gerekli araçlar')
        tools_title.setObjectName('releaseChooserHeading')
        tools_layout.addWidget(tools_title)
        tools_intro = QLabel('Python, Git, Inno Setup ve diğer araçların durumunu kontrol edin.')
        tools_intro.setWordWrap(True)
        tools_layout.addWidget(tools_intro)
        python_button = QPushButton('Derleme Python’unu seç…')
        python_button.clicked.connect(self._choose_build_python)
        self.build_python_label = QLabel(self.config.get('build_python') or 'Python otomatik seçilecek.')
        self.build_python_label.setWordWrap(True)
        tools_layout.addWidget(self.build_python_label)
        tools_layout.addWidget(python_button)
        tools_layout.addWidget(self.tools_button)
        tools_layout.addLayout(setup_row)
        self.tools_report = QPlainTextEdit()
        self.tools_report.setReadOnly(True)
        self.tools_report.setPlaceholderText('Araç durumunu görmek için kontrolü başlatın. Sonuçlar burada görünür.')
        tools_layout.addWidget(self.tools_report, 1)
        self.tools_tab = tools_scroll
        tools_scroll.setWidget(tools_body)
        tabs.addTab(tools_scroll, 'Gerekli Araçlar')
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

    def _open_settings(self):
        if self.stage_stack.currentWidget() is self.settings_page:
            self._mark_primary_navigation('settings')
            return
        self.settings_theme.setCurrentIndex(self.theme.currentIndex())
        self.settings_mode.setCurrentIndex(1 if self.config.get('default_execution_mode') == 'actions' else 0)
        self.settings_start_category.setCurrentIndex(1 if self.config.get('default_start_category') == 'extensions' else 0)
        self.settings_journal_visibility.setCurrentIndex(1 if self.config.get('journal_start_visible') is True else 0)
        self.settings_window_layout.setCurrentIndex(0 if self.config.get('window_layout', 'wide') == 'compact' else 1)
        self._refresh_publisher_profile()
        self.settings_key_directory.setText(str(configured_signing_directory(SIGNING_SETTINGS)))
        self.settings_publisher_name.setText(self.publisher_name.text())
        if hasattr(self, 'package_global_defaults_refresh'):
            self.package_global_defaults_refresh()
        self._settings_snapshot = self._settings_form_values()
        self._settings_return_stage = self.stage_stack.currentIndex()
        self._select_stage(self.stage_stack.indexOf(self.settings_page))
        self._mark_primary_navigation('settings')

    def _settings_form_values(self):
        return (
            self.settings_theme.currentIndex(),
            self.settings_mode.currentData(),
            self.settings_start_category.currentData(),
            self.settings_journal_visibility.currentData(),
            self.settings_window_layout.currentData(),
            self.settings_publisher_name.text(),
        )

    def _close_settings(self):
        if self.stage_stack.currentWidget() is not self.settings_page:
            return
        if self._settings_form_values() != getattr(self, '_settings_snapshot', None):
            answer = QMessageBox.question(
                self, 'Kaydedilmemiş ayarlar',
                'Kaydedilmemiş değişiklikler var. Kaydetmeden Ana Sayfaya dönülsün mü?',
                QMessageBox.Yes | QMessageBox.No, QMessageBox.No,
            )
            if answer != QMessageBox.Yes:
                return
        return_stage = getattr(self, '_settings_return_stage', 0)
        if return_stage < 0 or return_stage >= len(self.stage_panels) or self.stage_panels[return_stage][1] is self.settings_page:
            return_stage = 0
        self._open_dashboard()

    def _open_required_tools_settings(self):
        """Hazırlık ekranından Ayarlar > Gerekli Araçlar sekmesine git."""
        self._open_settings()
        if self.stage_stack.currentWidget() is self.settings_page:
            self.settings_tabs.setCurrentWidget(self.tools_tab)

    def _choose_build_python(self):
        if self.thread is not None:
            return
        filename, _ = QFileDialog.getOpenFileName(
            self, 'Derleme için Python yorumlayıcısını seç', self.config.get('build_python', ''),
            'Python yorumlayıcısı (python.exe pythonw.exe);;Çalıştırılabilir dosyalar (*.exe)')
        if filename:
            self.config['build_python'] = filename
            self.build_python_label.setText(filename)
            self._save_config()

    def _save_settings_publisher(self, owner_wide=False):
        self.publisher_name.setText(self.settings_publisher_name.text())
        if owner_wide:
            self._save_owner_publisher_profile()
        else:
            self._save_publisher_profile()
        self.settings_publisher_name.setText(self.publisher_name.text())
        self._settings_snapshot = self._settings_form_values()

    def _choose_signing_directory(self):
        if self.thread is not None:
            QMessageBox.warning(self, 'İşlem sürüyor', 'İmza anahtarları işlem sürerken taşınamaz.')
            return
        chosen = QFileDialog.getExistingDirectory(
            self, 'Tüm uygulamaların Ed25519 anahtarları için ortak klasör',
            str(configured_signing_directory(SIGNING_SETTINGS).parent))
        if not chosen:
            return
        location = Path(chosen).expanduser()
        if location.resolve() == configured_signing_directory(SIGNING_SETTINGS).resolve():
            return
        notice = ('Kayıtlı tüm imza anahtarları parmak izleri kontrol edilerek yeni klasöre taşınacak.\n'
                  'Özel anahtarlar GitHub veya kaynak ZIP dosyasına aktarılmayacak.\n'
                  'OneDrive/bulut ile eşitlenen klasörleri seçmeyin.\n\n'
                  + str(location) + '\n\nDevam edilsin mi?')
        if QMessageBox.question(self, 'İmza anahtarlarını merkezileştir', notice,
                QMessageBox.Yes | QMessageBox.No, QMessageBox.No) != QMessageBox.Yes:
            return
        try:
            result = centralize_keys(SIGNING_SETTINGS, location)
            self.settings_key_directory.setText(result['directory'])
            self._refresh_signing_status()
            message = f"Ortak anahtar klasörü ayarlandı. {result['moved']} anahtar taşındı."
            if result['remnants']:
                message += '\nEski dosyalardan bazıları silinemedi; yerlerini elle kontrol edin:\n' + '\n'.join(result['remnants'])
            QMessageBox.information(self, 'Anahtar konumu güncellendi', message)
        except (SigningError, OSError, ValueError) as exc:
            QMessageBox.warning(self, 'Anahtar taşıma başarısız', str(exc))

    def _save_settings(self):
        if self.thread is not None:
            QMessageBox.information(self, 'İşlem sürüyor', 'Ayarları değiştirmeden önce işlemin bitmesini bekleyin.')
            return
        self.config['theme'] = 'light' if self.settings_theme.currentIndex() else 'dark'
        self.config['default_execution_mode'] = self.settings_mode.currentData()
        self.config['default_start_category'] = self.settings_start_category.currentData()
        self.config['journal_start_visible'] = bool(self.settings_journal_visibility.currentData())
        self.config.pop('log_height', None)  # Retire the obsolete 88/200 px preference.
        self.config['window_layout'] = self.settings_window_layout.currentData()
        self._save_config()
        self._settings_snapshot = self._settings_form_values()
        self.theme.setCurrentIndex(self.settings_theme.currentIndex())
        self._journal_open = self.config['journal_start_visible']
        self._update_compact_journal()
        self.resize(*( (900, 640) if self.settings_window_layout.currentData() == 'compact' else (1280, 850) ))
        self.statusBar().showMessage('Ayarlar kaydedildi. Başlangıç iş akışı ve kategorisi sonraki açılışta uygulanır.')

    def _open_recovery(self, *, mark_navigation=True):
        if mark_navigation:
            self._mark_primary_navigation('projects')
        self._return_stage = self.stage_stack.currentIndex() if self.stage_stack.currentIndex() != 7 else getattr(self, '_return_stage', 0)
        self._select_stage(7)

    def _close_recovery(self):
        self._open_dashboard()

    def saved_profile_ids(self):
        # A fresh installation has no saved profile preference yet. Present
        # the built-in catalog across Automatic, Expert and Release Center.
        # An explicit [] means the user removed/disabled all built-ins: never
        # silently restore entries they deliberately removed.
        from catalog import APPLICATIONS as BUILTIN_APPLICATIONS
        if 'saved_project_profiles' not in self.config:
            return set(BUILTIN_APPLICATIONS.values())
        configured = self.config.get('saved_project_profiles')
        return {SELF_APP if item == 'package-pilotage' else item
                for item in configured if isinstance(item, str)} if isinstance(configured, list) else set()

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

    def selected_application_id(self):
        return APPLICATIONS.get(self.app_choice.currentText())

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
        # Reuse the job selected in the project manager, if it belongs to this app.
        # Invalid/stale entries do not bypass the managed ownership check.
        if hasattr(self, 'recovery_panel') and hasattr(self.recovery_panel, 'job'):
            candidate = self.recovery_panel.job.text().strip()
            if candidate:
                from release_session_bridge import adopt_job
                try:
                    validate(candidate, app=app, version=self.version.text().strip() or None)
                    self._release_session = adopt_job(session, candidate, app)
                    self.release_notice.setText('Yönetilen yayın işi otomatik seçildi: ' + Path(candidate).name)
                    return self._release_session['job']
                except (ValueError, OSError, KeyError) as exc:
                    session.update(job=None, trusted_key=None)
                    QMessageBox.warning(self, 'İş seçimi geçersiz', str(exc))
                    return None
        if session['app'] == app and session['job']:
            try:
                validate(session['job'], app=app, version=self.version.text().strip() or None)
                return session['job']
            except (ValueError, OSError, KeyError):
                session.update(job=None, trusted_key=None)
        job = QFileDialog.getExistingDirectory(self, 'Yönetilen yayın işi seç: Jobs/job-... (Setup klasörü değil)', str(Path.home()))
        if not job:
            return None
        try:
            validate(job, app=app, version=self.version.text().strip() or None)
        except (ValueError, OSError, KeyError) as exc:
            QMessageBox.warning(self, 'Geçersiz yayın işi', str(exc) + '\n\nBu işlem yalnızca sahiplik kayıtları olan Jobs/job-... klasörlerini kabul eder; rundows/tekrar-002 paket çıktı klasörüdür.')
            return None
        session.update(app=app, job=job, trusted_key=None)
        self.recovery_panel.job.setText(job)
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

    def _automatic_prepare_publish(self):
        self._start_automatic_stages(release=True)

    def _prepare_full_draft(self):
        if not self._require_application():
            return
        """Generate, sign and verify a fresh GitHub draft, never publish it."""
        app = self.current_app()
        source_args = []
        source_label = 'GitHub main'
        if self.source_mode != 'github':
            raw = self._local_source_entries.get(app) or self._local_source_folders.get(app)
            if not raw:
                self._choose_local_source()
                raw = self._local_source_entries.get(app) or self._local_source_folders.get(app)
            if not raw:
                return
            try:
                from draft_source_selection import describe, choose
                selection = describe(raw)
                explicit = None
                if not selection['entrypoint'] and len(selection['candidates']) > 1:
                    explicit, accepted = QInputDialog.getItem(self, 'Başlangıç dosyası',
                        'Paketlenecek uygulamanın başlangıç dosyasını seçin:',
                        selection['candidates'], 0, False)
                    if not accepted:
                        return
                entry = choose(selection, explicit)
                source_args = ['--source', selection['source'], '--entrypoint', entry]
                source_label = selection['source']
            except (OSError, ValueError, BadZipFile) as exc:
                QMessageBox.warning(self, 'Kaynak seçimi gerekli', str(exc))
                return
        version = self.version.text().strip()
        if not version:
            QMessageBox.warning(self, 'Sürüm gerekli', 'Önce yayın sürümünü girin.')
            return
        from release_flow import kind_for
        if kind_for(app) == 'source-zip':
            # The source-archive candidate is not a Windows Setup. Open the
            # verified desktop builder instead of signing a ZIP as a PE file.
            # A source-only candidate needs a genuine Windows Setup build.
            # Keep the automatic navigation context and open the existing build
            # form immediately; never route through Release Center or show a
            # redundant acknowledgement dialog. The form still requires user
            # input and all existing build/security gates remain enforced.
            if source_args and len(source_args) >= 2:
                self._project_package_source_pending = source_args[1]
            self._return_to_automatic_home()
            self._open_generic_package(automatic=True, initial_format='setup',
                                       release_source=False, release_version=version)
            return
        try:
            from signing_manager import key_status
            from common_release_layout import layout
            from common_updater_compatibility import required_assets
            required_assets(app, version)
            if not key_status(SIGNING_SETTINGS, app):
                answer = QMessageBox.question(
                    self, 'Ed25519 imza anahtarı gerekli',
                    'Seçilen uygulama için Ed25519 imza anahtarı kayıtlı değil.\n\n'
                    'Güvenli yerel dizinde yeni bir uygulama anahtarı oluşturulsun mu?\n'
                    'Özel anahtar GitHub’a yüklenmez. Yeni anahtar, eski güncelleyicinin '
                    'güvendiği anahtarın yerine kendiliğinden geçmez.\n\n'
                    'İptal ederseniz derleme veya yayın başlatılmayacak.',
                    QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                    QMessageBox.StandardButton.No)
                if answer != QMessageBox.StandardButton.Yes:
                    return
                record, created = provision_missing_key(SIGNING_SETTINGS, app)
                if created:
                    self._refresh_signing_status()
                    QMessageBox.information(self, 'İmza anahtarı oluşturuldu',
                        'Ed25519 açık anahtar parmak izi:\n' + record['fingerprint'] +
                        '\n\nBağımsız güvenilir açık anahtarı ayrıca eşleştirin. '
                        'Anahtar geçişi onaylanmadan resmî yayın yapılmaz.')
            destination = layout(app, version)
        except (ValueError, OSError, KeyError, SigningError) as exc:
            QMessageBox.warning(self, 'Güvenli taslak engellendi', str(exc))
            return
        trusted = self._release_public_key()
        if not trusted:
            return
        question = (f'{app} {version} için kaynak yeni iş klasörüne alınacak: {source_label}\n'
                    'Testler çalışacak, Setup üretilecek ve Ed25519 imzası doğrulanacak.\n'
                    f'Taslak hedefi: {destination.release_repository} / {destination.tag}\n\n'
                    'Başarılıysa GERÇEK GitHub taslağı oluşturulacak ve dosyalar yüklenip doğrulanacak. '
                    'Taslak dosyaları erişilebilir olabilir. PR birleştirilmez; RESMÎ YAYIN YAPILMAZ.\n\n'
                    'Bütün bu işlemlere onay veriyor musunuz?')
        if QMessageBox.question(self, 'Test → İmzala → GitHub taslağı ONAYI', question,
                                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                                QMessageBox.StandardButton.No) != QMessageBox.StandardButton.Yes:
            return
        self._launch([sys.executable, str(ROOT / 'automatic_draft_pipeline.py'),
                      '--app', app, '--version', version,
                      '--config', str(SIGNING_SETTINGS), '--trusted-key', trusted,
                      '--approve-draft', *source_args],
                     'Seçilen kaynak → Test → Setup → Ed25519 → taslak → uzak doğrulama')

    def _prepare_local_draft(self):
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
            destination = layout(app, version)
            if app not in VERIFIED_BUILD:
                raise ValueError('Bu proje için doğrulanmış derleme tarifi yok')
        except ValueError as exc:
            QMessageBox.warning(self, 'Yerel taslak engellendi', str(exc))
            return
        source = args[args.index('--local-source') + 1]
        entry = args[args.index('--local-entrypoint') + 1]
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
            return self._open_generic_package()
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
            from managed_job_evidence import require_candidate
            require_candidate(path, app=owner['app'])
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
        self._launch([sys.executable, str(ROOT / 'automatic_draft_pipeline.py'),
                      '--job', str(path), '--app', owner['app'],
                      '--version', owner['version'],
                      '--config', str(SIGNING_SETTINGS), '--trusted-key', key,
                      '--approve-draft'],
                     'Ed25519 imzala → GitHub taslağı → uzak dosyaları doğrula')

    def _inspect_release_job(self):
        if not self._require_application():
            return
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
        from release_preparation_dialog import ask_publication_approval, publication_windows_test_args
        typed, first_release = ask_publication_approval(self, exact_approval)
        if not typed:
            QMessageBox.information(self, 'Yayın iptal edildi', 'Tam yayın onayı girilmedi; yayın yapılmadı.')
            return
        context = self._release_preparation_context
        if context.get('artifact_sha256') != saved['plan']['receipt']['sha256']:
            context = {}
        test_args = publication_windows_test_args(self, context, typed)
        if test_args is None:
            return
        self._launch([sys.executable, str(ROOT / 'release_job_cli.py'), 'publish', '--job', job,
            '--app', self.current_app(), '--trusted-key', key, '--approval', typed,
            *(['--first-release'] if first_release else []), *test_args],
            'Onaylı GitHub yayını')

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

    def _expert_profile_context(self):
        from expert_project_profile import context_key
        app = APPLICATIONS.get(self.app_choice.currentText())
        from github_sync import repositories
        if self.source_mode == 'computer':
            raw = (self._local_source_entries.get(app) or self._local_source_folders.get(app) or '')
        else:
            raw = getattr(self, '_expert_direct_repository', '') if not app else repositories().get(app, '')
        return context_key(app, self.source_mode, raw)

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

    def _expert_execution_ready(self):
        if self.thread is not None:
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
        if action not in ('test', 'build'):
            return self.recovery_panel.run(action)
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
        self._expert_test_context = (context, self._expert_source_commit)
        self._expert_last_test = None
        automatic = getattr(self, '_automatic_stages', None)
        preflight = ['--preflight-build'] if automatic and automatic['phase'] == 'test' else []
        if preflight and automatic.get('reuse_test'):
            preflight.append('--reuse-test-evidence')
        self._launch([sys.executable, str(ROOT / 'generic_exe.py'), *source, '--test-only', '--authorized', *preflight],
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

    @Slot(int, object, object, object)
    def _on_profile_inspected(self, request_id, context, detected, icon_path):
        """Update widgets only for the currently selected source; never from a worker."""
        if request_id != self._profile_inspection_id or context != self._expert_profile_context():
            return
        from expert_project_profile import merge_edits
        inspection_error = detected.get('_inspection_error', '')
        if hasattr(self, 'expert_profile_inspection_warning'):
            hint = ('Depo bilgileri alınamadı: ' + inspection_error
                    if inspection_error and context[1] == 'github' else
                    'Kaynak bilgileri okunamadı: ' + inspection_error
                    if inspection_error else '')
            self.expert_profile_inspection_warning.setText(hint)
            self.expert_profile_inspection_warning.setVisible(bool(hint))
        # All applications receive the same rich, read-only identity preview.
        # A catalog display name must never replace a technical repository ID.
        from rich_project_identity import normalize_preview
        detected = normalize_preview(detected, context[0], context[1], context[2])
        # Immutable source-inspection snapshot for the Source Management card.
        # Saved package identity must never replace the declared ZIP version.
        self._expert_source_detected_profile = dict(detected)
        edits = {key: value for key, value in self._expert_profile_edits.get(context, {}).items()
                 if key != 'version'}
        values = merge_edits(detected, edits)
        # Project Configuration reflects source facts, not the intended release.
        values['version'] = detected.get('version', '')
        # Rehydrate user-approved package identity when reopening a saved
        # standalone source; inspection hints must not overwrite saved choices.
        from package_customization_panel import _app_id as package_profile_id
        key = package_profile_id(self)
        saved_profiles = self.config.get('package_profiles', {})
        saved_identity = saved_profiles.get(key, {}) if isinstance(saved_profiles, dict) else {}
        if isinstance(saved_identity, dict):
            for identity_key in ('name', 'publisher'):
                if identity_key not in edits and isinstance(saved_identity.get(identity_key), str) and saved_identity[identity_key].strip():
                    values[identity_key] = saved_identity[identity_key].strip()
        self._expert_profile_busy = True
        try:
            for key, widget in self.expert_profile_inputs.items():
                widget.setText(values[key])
            from source_identity_version import display_version
            source_version = self.expert_profile_inputs['version']
            source_version.setPlaceholderText(display_version(detected, error=bool(inspection_error)))
            source_version.setToolTip('Hedef sürüm Paket Yapılandırması’nda seçilir.')
        finally:
            self._expert_profile_busy = False
        self._source_icon_cache.clear()
        if icon_path:
            self._source_icon_cache[context] = icon_path
        self._expert_native_name = detected.get('_native_name', '')
        self._expert_display_name = detected.get('name', '')
        self._expert_detected_profile = dict(values)
        for key in ('_discovered_build_plan', '_discovered_test_plan', '_build_recipe_label', '_recipe_warning'):
            if key in detected:
                self._expert_detected_profile[key] = detected[key]
        # Preserve display-only GitHub release information separately from the
        # declared source version; it must never alter packaging fields.
        self._expert_detected_profile['_release_version'] = detected.get('_release_version', '')
        self._expert_source_commit = detected.get('_commit', '')
        self._expert_source_composite = bool(detected.get('_composite'))
        self._expert_source_pending = False
        self._expert_source_error = bool(inspection_error)
        if hasattr(self, 'package_customization_version_refresh'):
            self.package_customization_version_refresh()
        if getattr(self, '_expert_source_check_requested', None) == context:
            self._expert_source_check_requested = None
            if not inspection_error and (context[1] != 'github' or self._expert_source_commit):
                self._expert_source_checked_context = context
                self._expert_source_checked_commit = self._expert_source_commit
        from expert_stage_layout import refresh_context
        refresh_context(self)
        self._refresh_automatic_home()
        self._automatic_source_ready(context)

    def _refresh_expert_profile(self, *, force=False):
        if not hasattr(self, 'expert_profile_inputs'):
            return
        from expert_project_profile import FIELD_NAMES, merge_edits, inspect_profile
        context = self._expert_profile_context()
        if context == self._expert_profile_key and not force:
            return
        self._expert_profile_key = context
        automatic = getattr(self, '_automatic_stages', None)
        if automatic and automatic['context'] != context:
            self._automatic_stages = None
        if getattr(self, '_expert_source_check_requested', None) != context:
            self._expert_source_check_requested = None
        self._expert_source_checked_context = None
        self._expert_source_checked_commit = None
        self._source_icon_cache.clear()
        self._expert_source_commit = ''
        self._expert_native_name = ''
        self._expert_display_name = ''
        self._expert_source_composite = False
        self._expert_last_test = None
        self._expert_configuration_checked_context = None
        self._expert_configuration_checked_values = None
        self._expert_build_verified_context = None
        self._expert_sign_verified_context = None
        self._expert_package_customization_verified = None
        self._expert_package_approval_commit = None
        self._expert_approved_setup = None
        if hasattr(self, 'expert_configuration_result'):
            self.expert_configuration_result.hide()
        self._expert_source_pending = bool(context[2])
        self._expert_source_error = False
        self._profile_inspection_id += 1
        request_id = self._profile_inspection_id
        # Show saved edits immediately. Deep project scanning is NEVER performed
        # in the GUI event loop, even for large local folders (e.g. MediaSist).
        current = merge_edits({key: '' for key in FIELD_NAMES},
                              {key: value for key, value in self._expert_profile_edits.get(context, {}).items()
                               if key != 'version'})
        self._expert_profile_busy = True
        try:
            for key, widget in self.expert_profile_inputs.items():
                widget.setText(current[key])
            self.expert_profile_inputs['version'].setPlaceholderText('Kaynak inceleniyor…' if context[2] else '')
        finally:
            self._expert_profile_busy = False
        self._expert_detected_profile = dict(current)
        # Prevent stale source metadata appearing while a new ZIP is inspected.
        self._expert_source_detected_profile = {}
        if hasattr(self, 'package_customization_version_refresh'):
            self.package_customization_version_refresh()
        if hasattr(self, 'expert_profile_inspection_warning'):
            self.expert_profile_inspection_warning.hide()
        from expert_stage_layout import refresh_context
        refresh_context(self)
        if not context[2]:
            return

        # Only weak references cross the Python-thread/Qt ownership boundary.
        # The host can be destroyed by Qt test teardown without closeEvent.
        signals_ref = weakref.ref(self._profile_inspection_signals)
        shutdown = self._inspection_shutting_down
        threads = self._inspection_threads
        threads_lock = self._inspection_threads_lock

        def inspect_in_background():
            try:
                try:
                    detected = inspect_profile(context[2], mode=context[1], include_icon=True)
                except (OSError, ValueError, RuntimeError, BadZipFile):
                    detected = {key: '' for key in FIELD_NAMES}
                    # Do not report untrusted URLs or credentials in warnings.
                    detected['_inspection_error'] = (
                        'GitHub bağlantısı veya depo erişimi kontrol edilmeli.'
                        if context[1] == 'github' else
                        'Kaynak okunamadı; dosya türünü ve izinlerini kontrol edin.')
                if not shutdown.is_set():
                    signals = signals_ref()
                    if signals is not None and not shutdown.is_set():
                        try:
                            # QObject may have been deleted between weakref and emit.
                            signals.completed.emit(
                                request_id, context, detected,
                                detected.pop('_icon_bytes', None))
                        except RuntimeError as exc:
                            if 'deleted' not in str(exc).lower():
                                raise
            finally:
                with threads_lock:
                    threads.discard(threading.current_thread())

        worker = threading.Thread(target=inspect_in_background, daemon=True,
                                  name='packpilot-source-inspection')
        with threads_lock:
            if self._inspection_shutting_down.is_set():
                return
            threads.add(worker)
            worker.start()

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

    def _set_local_self_version(self, folder):
        try:
            self.version.setText((folder / 'VERSION.txt').read_text(encoding='utf-8').strip())
        except (OSError, ValueError):
            self.version.clear()

    def _request_local_version_hint(self, selected, app):
        """Inspect untrusted source metadata off the GUI thread; reject stale results."""
        self._local_version_request_id += 1
        request_id = self._local_version_request_id
        # Preserve an explicitly chosen target version across source changes.

        signals_ref = weakref.ref(self._profile_inspection_signals)
        shutdown = self._inspection_shutting_down
        threads = self._inspection_threads
        threads_lock = self._inspection_threads_lock

        def inspect():
            try:
                try:
                    from source_version_hint import preview_version
                    version = preview_version(selected)
                except (OSError, ValueError, KeyError, TypeError, BadZipFile):
                    version = ''
                if not shutdown.is_set():
                    signals = signals_ref()
                    if signals is not None and not shutdown.is_set():
                        try:
                            signals.version_hint.emit(
                                request_id, str(selected), app, version)
                        except RuntimeError as exc:
                            if 'deleted' not in str(exc).lower():
                                raise
            finally:
                with threads_lock:
                    threads.discard(threading.current_thread())

        worker = threading.Thread(target=inspect, daemon=True,
                                  name='packpilot-local-version-preview')
        with threads_lock:
            if shutdown.is_set():
                return
            threads.add(worker)
            worker.start()

    def _apply_local_version_hint(self, request_id, selected, app, version):
        if request_id != self._local_version_request_id or self.thread is not None:
            return
        if APPLICATIONS.get(self.app_choice.currentText()) != app:
            return
        if (self._local_source_entries.get(app) != selected and
                self._local_source_folders.get(app) != selected):
            return
        # User-entered values take precedence over asynchronous suggestions.
        if version and not self.version.text().strip():
            self.version.setText(version)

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

    def _show_automatic_source_menu(self):
        """Backward-compatible entry point; no longer shows a separate menu."""
        self._choose_unified_local_source()

    def _accept_automatic_local_source(self, selected, *, independent=False):
        """Validate before changing app-scoped state; never unpack untrusted drops here."""
        if self.thread is not None:
            return False
        try:
            from local_source_prepare import _path_has_link_component
            from archive_source import is_source_archive
            path = Path(selected).expanduser().absolute()
            if not path.exists() or _path_has_link_component(path):
                raise ValueError('Kaynak mevcut olmalı ve sembolik bağlantı içermemeli')
            if path.is_dir():
                source, entrypoint = path, path
            elif path.is_file():
                if is_source_archive(path):
                    source, entrypoint = path, path
                else:
                    source, entrypoint = project_root_for_entry(path), path
            else:
                raise ValueError('Yalnız proje dosyası, arşiv veya klasör seçilebilir')
        except (OSError, ValueError) as exc:
            QMessageBox.warning(self, 'Yerel kaynak', 'Seçilen kaynak kullanılamıyor: ' + str(exc))
            return False
        if (independent or getattr(self, 'usage_mode', '') == 'automatic') and self.selected_application_id():
            target_version = self.version.text().strip()
            self.app_choice.setCurrentIndex(0)
            # _changed_app resets the previous app's release context. Keep the
            # manually selected job version independent of catalog selection.
            if target_version and getattr(self, 'usage_mode', '') == 'automatic':
                self.version.setText(target_version)
        app = APPLICATIONS.get(self.app_choice.currentText())
        self._local_source_folders[app] = str(source)
        self._local_source_entries[app] = str(entrypoint)
        self._set_source_mode('computer')
        self._request_local_version_hint(str(entrypoint), app)
        self._update_category_workflow()
        if hasattr(self, '_expert_stage_sections'):
            from expert_stage_layout import refresh_source_identity
            refresh_source_identity(self)
        return True

    def _choose_local_folder(self):
        if self.thread is not None:
            return
        selected = QFileDialog.getExistingDirectory(self, 'Kaynak klasörünü seç', str(Path.home()))
        if selected:
            self._accept_automatic_local_source(selected)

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
        return workflow_stage_labels(extension, self.execution_mode)

    def _install_precheck_panel(self):
        """Dört okunaklı durum kartı; yalnızca ön kontrol bilgisi gösterir."""
        page = self.stage_stack.widget(0)
        panel = page.widget()
        content = self._expert_stage_sections[4]['advanced']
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
        # Compact, read-only packaging preparation summary in the main stage.
        # Detailed checks remain in the packaging stage's Advanced tools.
        self.precheck_compact_summary = QLabel('Paketleme hazırlık durumu · Henüz kontrol edilmedi')
        self.precheck_compact_summary.setObjectName('packagePrecheckCompactSummary')
        self.precheck_compact_summary.setWordWrap(True)
        self._expert_stage_sections[4]['details'].insertWidget(0, self.precheck_compact_summary)

    def _set_precheck(self, key, detail, state):
        """Durum açıklaması ve etiketi aynı doğrulanmış veriye dayanır."""
        self.precheck_labels[key].setText(detail)
        badge = self.precheck_badges[key]
        badge.setText(state)
        if hasattr(self, 'precheck_compact_summary') and len(self.precheck_badges) == 4:
            readiness = ' · '.join(
                label + ': ' + self.precheck_badges[key].text()
                for key, label in (('tools', 'Araçlar'), ('config', 'Paketleme')))
            self.precheck_compact_summary.setText('Paketleme hazırlık durumu · ' + readiness)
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
        from expert_stage_layout import create_stage
        create_stage(self, layout, title, controls, extra=extra, note=note)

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
        from journal_actions import toggle_detail_log
        toggle_detail_log(self)

    def _reflow_action_buttons(self):
        """Keep full captions readable; each action group adapts independently."""
        if not hasattr(self, 'stage_stack'):
            return
        available = max(1, self.stage_stack.width() - 60)
        for grid, buttons in self._responsive_grids:
            from action_layout import ACTION_WIDTH, GAP
            max_columns = 2 if grid.property('expertAdvancedActionGrid') else 4
            columns = max(1, min(max_columns, (available + GAP) // (ACTION_WIDTH + GAP)))
            for button in buttons:
                grid.removeWidget(button)
            for index, button in enumerate(buttons):
                grid.addWidget(button, index // columns, index % columns)
            grid.setAlignment(Qt.AlignLeft | Qt.AlignTop)
            grid.setColumnStretch(0, 0)
            grid.setColumnStretch(1, 0)
        from expert_stage_layout import reflow_advanced_group_grids
        reflow_advanced_group_grids(self)
        for section in getattr(self, '_expert_stage_sections', {}).values():
            primary = section['primary']
            primary.invalidate()
            primary.parentWidget().setMinimumHeight(44)
            primary.parentWidget().setMaximumHeight(16777215)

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

    def _reflow_automatic_cards(self):
        if not hasattr(self, 'automatic_action_layout') or not hasattr(self, 'home_page'):
            return
        viewport = self.home_page.viewport()
        width = max(320, viewport.width() - 24)
        # Preserve the approved 520px field on roomy screens, but never let
        # 800x600 windows crop the category/application selectors horizontally.
        selector_width = max(180, min(520, (width - 12) // 2 if width >= 740 else width))
        self._reflow_automatic_selectors(width)
        for selector in (self.automatic_category_choice, self.automatic_app_selection):
            if selector.width() != selector_width:
                selector.setFixedWidth(selector_width)
        self._reflow_automatic_source_controls()
        # Only the 800x600 accessibility layout may collapse secondary text.
        # A 900x640 compact window must retain the approved full content even
        # when its scroll viewport happens to be as short as 445px.
        compact_height = (self.width() <= 810 and self.height() <= 610
                          and viewport.height() <= 445)
        if getattr(self, '_automatic_height_compact', None) != compact_height:
            self._automatic_height_compact = compact_height
            self.automatic_explanation.setVisible(not compact_height)
            self.automatic_source_heading.setVisible(not compact_height)
            self.automatic_source_label.setVisible(not compact_height)
            for detail in (self.automatic_app_icon, self.automatic_app_name,
                           self.automatic_home_status):
                detail.setVisible(not compact_height)
            self.automatic_home_layout.setSpacing(4 if compact_height else 9)
            self.automatic_identity_layout.setContentsMargins(
                10 if compact_height else 14,
                4 if compact_height else 10,
                10 if compact_height else 14,
                4 if compact_height else 10,
            )
            self.automatic_identity_layout.setSpacing(2 if compact_height else 8)
            self.automatic_selection_grid.setVerticalSpacing(4 if compact_height else 12)
            self.automatic_source_grid.setVerticalSpacing(3 if compact_height else 6)
            self.automatic_action_layout.setContentsMargins(0, 0, 0, 0)
            self.automatic_home_layout.invalidate()
        columns = automatic_card_columns(width)
        from PySide6.QtGui import QFontMetrics
        visible_buttons = [button for button in self.automatic_action_cards.values() if not button.isHidden()]
        effective_columns = 1 if len(visible_buttons) <= 1 else columns
        inline_action = width >= 720 and len(visible_buttons) == 1
        if getattr(self, '_automatic_action_inline', None) != inline_action:
            self._automatic_action_inline = inline_action
            self.automatic_job_layout.removeWidget(self.automatic_action_grid)
            self.automatic_job_layout.addWidget(
                self.automatic_action_grid, 0 if inline_action else 1,
                1 if inline_action else 0, 1, 1, Qt.AlignRight if inline_action else Qt.AlignLeft)
            self.automatic_job_layout.setColumnStretch(0, 1)
        available = max(120, (width - 56) // max(1, effective_columns) - 62)
        for button in self.automatic_action_cards.values():
            metrics = QFontMetrics(button.font())
            hint = metrics.elidedText(button.property('cardHint') or '', Qt.ElideRight, available)
            title = button.property('cardTitle') or ''
            button.setText(title if button is self.automatic_action_cards['Yeni sürüm hazırla'] else title + '\n' + hint)
        if getattr(self, '_automatic_action_columns', None) == effective_columns:
            if effective_columns == 1 and visible_buttons:
                visible_buttons[0].setMaximumWidth(min(max(360, width // 2), 520))
            return
        self._automatic_action_columns = effective_columns
        for button in self.automatic_action_cards.values():
            self.automatic_action_layout.removeWidget(button)
            button.setMaximumWidth(16777215)
        for index, button in enumerate(visible_buttons):
            if effective_columns == 1:
                button.setMaximumWidth(min(max(360, width // 2), 520))
            self.automatic_action_layout.addWidget(button, index // effective_columns, index % effective_columns)
        self.automatic_action_layout.activate()
        self.automatic_action_grid.updateGeometry()

    def _reflow_automatic_selectors(self, width):
        grid = self.automatic_selection_grid
        controls = (self.automatic_category_label, self.automatic_category_choice,
                    self.automatic_app_label, self.automatic_app_selection)
        compact = width < 740
        if getattr(self, '_automatic_selectors_compact', None) == compact:
            return
        self._automatic_selectors_compact = compact
        for widget in controls:
            grid.removeWidget(widget)
        if compact:
            grid.addWidget(self.automatic_category_label, 0, 0)
            grid.addWidget(self.automatic_category_choice, 1, 0)
            grid.addWidget(self.automatic_app_label, 2, 0)
            grid.addWidget(self.automatic_app_selection, 3, 0)
            grid.setColumnStretch(0, 1)
            grid.setColumnStretch(1, 0)
        else:
            grid.addWidget(self.automatic_category_label, 0, 0)
            grid.addWidget(self.automatic_category_choice, 1, 0)
            grid.addWidget(self.automatic_app_label, 0, 1)
            grid.addWidget(self.automatic_app_selection, 1, 1)
            grid.setColumnStretch(0, 1)
            grid.setColumnStretch(1, 1)
        grid.activate()

    def _reflow_automatic_source_controls(self):
        """Keep the source-mode pair full-width and aligned at every viewport size."""
        if not hasattr(self, 'automatic_source_grid'):
            return
        grid = self.automatic_source_grid
        label = self.automatic_source_label
        widgets = (
            label,
            self.automatic_github_source_button,
            self.automatic_local_source_button,
            self.automatic_local_picker,
        )
        for widget in widgets:
            grid.removeWidget(widget)
        # The caption must not occupy a third grid column: it previously
        # shifted both source buttons to the right on desktop widths.
        grid.addWidget(label, 0, 0, 1, 2)
        grid.addWidget(self.automatic_github_source_button, 1, 0)
        grid.addWidget(self.automatic_local_source_button, 1, 1)
        if self.source_mode == 'computer':
            grid.addWidget(self.automatic_local_picker, 2, 0, 1, 2)
        grid.setColumnStretch(0, 1)
        grid.setColumnStretch(1, 1)
        grid.setColumnStretch(2, 0)
        grid.activate()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._update_primary_navigation_layout()
        self._reflow_action_buttons()
        self._reflow_automatic_cards()
        self._reflow_expert_stage_cards()
        self._reflow_workflow_steps()
        self._update_compact_journal()
        QTimer.singleShot(0, self, self._reflow_action_buttons)

    def _select_stage(self, index):
        self.stage_stack.setCurrentIndex(index)
        current_page = self.stage_stack.currentWidget()
        if hasattr(current_page, 'verticalScrollBar'):
            current_page.verticalScrollBar().setValue(0)
        for position, (button, _) in enumerate(self.stage_panels):
            button.setChecked(position == index)
        if index < 8:
            self.nav_scroll.ensureWidgetVisible(self.stage_panels[index][0])
        self.current_stage_title.setText(self.stage_titles[index])
        self.current_stage_hint.setText(self.stage_hints[index])
        if index == 1 and self.source_mode == 'computer':
            self.current_stage_hint.setText('Yerel projenin ana dosyasını seçin. Kaynak kopyası, test, paketleme ve GitHub yüklemesi ayrı doğrulanır; özgün dosyalar korunur.')
        self._reflow_workflow_steps()
        self._enable_navigation_controls()
        from expert_stage_layout import refresh_context
        refresh_context(self)

    def _load_config(self):
        # Keep the injectable main.CONFIG_PATH boundary for existing integrations.
        from config_persistence import read_preferences
        return read_preferences(CONFIG_PATH)

    def _save_config(self):
        from config_persistence import save_preferences
        try:
            save_preferences(CONFIG_PATH, self.config)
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
        if hasattr(self, 'release_center_panel'):
            self.release_center_panel.sync_application(None)
        self.source.clear()
        self.version.clear()
        self._refresh_automatic_home()
        self._update_category_workflow()

    def _changed_app(self, name):
        if self.thread is not None:
            return
        if name not in APPLICATIONS:
            # Clearing the shared app selector must invalidate *all* app-scoped
            # release and source state, not only the visible Release Center row.
            self._release_session.update(app=None, job=None, trusted_key=None)
            self.source.clear()
            self.version.clear()
            if hasattr(self, 'release_center_panel'):
                self.release_center_panel.sync_application(None)
            self._update_category_workflow()
            return
        # Never carry a different application's release job or signing trust over.
        if self._release_session.get('app') != APPLICATIONS[name]:
            self._release_session.update(app=None, job=None, trusted_key=None)
        app = APPLICATIONS[name]
        if hasattr(self, 'release_center_panel'):
            self.release_center_panel.sync_application(app)
        self.source.setText(REPOSITORIES.get(app, ''))
        self.version.clear()
        if app == SELF_APP:
            self._local_source_folders.setdefault(app, str(ROOT))
            self._local_source_entries.setdefault(app, str(ROOT / 'main.py'))
            if self.source_mode == 'computer':
                self._set_local_self_version(Path(self._local_source_folders[app]))
        self._refresh_publisher_profile()
        self._refresh_output()
        supported = APPLICATIONS[name] in VERIFIED_BUILD
        from catalog import APPLICATIONS as builtins
        custom = APPLICATIONS[name] not in builtins.values()
        self.go.setEnabled(bool(self._expert_profile_context()[2]))
        self.automate.setEnabled(True)
        self.source_check_button.setEnabled(not custom)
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
        self.capability.setText('Teknolojiye uygun derleme aracı ve ortak teslim doğrulamaları kullanılır. Bu işlem yayın yapmaz.' if supported else
            f'{KINDS[APPLICATIONS[name]]} — Ön kontrol kullanılabilir; test/EXE üretimi henüz doğrulanmadı.')

    def _update_category_workflow(self):
        """Show steps in execution order for the selected package type."""
        extension = self.category_choice.currentText() == 'Chrome / Edge Eklentileri'
        app_id = APPLICATIONS.get(self.app_choice.currentText())
        self_project = app_id == SELF_APP
        labels = self._workflow_stage_labels(extension)
        self.github_source_button.setEnabled(self.thread is None)
        self.sync_button.setEnabled(self.thread is None)
        self.suggest_version_button.setEnabled(self.thread is None)
        self.github_source_button.setChecked(self.source_mode == 'github')
        self.local_source_button.setChecked(self.source_mode == 'computer')
        # A single stage-owned source chooser replaces the old source row.
        self.local_source_row.hide()
        if hasattr(self, 'expert_source_panel'):
            github = self.source_mode == 'github'
            self.expert_github_source_button.setChecked(github)
            self.expert_local_source_button.setChecked(not github)
            self.expert_github_source_button.setEnabled(self.thread is None)
            self.expert_local_source_button.setEnabled(self.thread is None)
            self.expert_source_area_stack.setCurrentWidget(
                self.expert_source_repository if github else self.expert_source_local_group)
            self.expert_source_path.setEnabled(self.thread is None)
            self.expert_source_repository.setEnabled(self.thread is None)
            context = self._expert_profile_context()
            if github:
                self.expert_source_repository.setText(context[2])
            chosen_path = context[2] if not github else ''
            self.expert_source_path.setText(format_source_selection(chosen_path))
            self.expert_source_path.setToolTip(chosen_path or
                'Dosya, ZIP/RAR/7z veya klasörü bu alana bırakın.')
        self.local_pr_review_button.hide()
        self.local_pr_upload_button.hide()
        app_id = APPLICATIONS.get(self.app_choice.currentText())
        self.local_source_path.setText(self._local_source_folders.get(app_id, '') if app_id else
                                       self._local_source_entries.get(None, ''))
        self._refresh_automatic_home()
        self._refresh_expert_profile()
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
                button.setVisible(button not in (self.operation_queue_button, self.windows_test_button))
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
        self.local_package_review.setVisible(True)
        for button in (self.runner_button, self.runner_ready_button, self.runner_plan_button,
                       self.runner_bundle_button, self.runner_stage_button, self.runner_install_button,
                       self.runner_registration_button, self.workflow_ready_button, self.workflow_policy_button):
            button.setVisible(not extension and self.execution_mode == 'actions')
        self.build_advanced_toggle.setVisible(True)
        self.local_extension_verify.setVisible(extension)
        if extension:
            self.release_notice.setText(
                'ZIP ve manifest doğrulamasından sonra Chrome Web Store / Edge Add-ons mağaza yüklemesini hazırlayın. Mağazaya otomatik yükleme henüz etkin değil.')
        elif self.execution_mode == 'actions':
            self.release_notice.setText(
                'Seçilen yöntem: GitHub Actions / Runner. Yerel derleme aşamaları gizlenir; GitHub artifact ve kanıtları doğrulandıktan sonra imzalama ve Release hazırlığına geçilir. Son yayın ayrıca açık onay ve bağımsız Windows test kanıtı gerektirir.')
        else:
            self.release_notice.setText(
                'Seçilen yöntem: yerel derleme. Bu bilgisayarda derle, doğrula ve imzala; ardından Release hazırlığını incele. Son yayın ayrıca açık onay ve bağımsız Windows test kanıtı gerektirir.')
        self._reflow_workflow_steps()
        visible_indexes = set(labels)
        visible_indexes.update(range(7, len(self.stage_panels)))
        current_index = self.stage_stack.currentIndex()
        fallback = ordered_indices[0] if ordered_indices else 0
        if (hasattr(self, 'release_center_panel')
                and self.stage_stack.currentWidget() is self.release_center_panel):
            # Changing the shared application selection must never navigate away
            # from the Release Center. In particular, do not show Automatic Mode.
            pass
        elif getattr(self, 'usage_mode', 'manual') == 'automatic' and hasattr(self, 'home_page_index'):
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
        self._inspect_release_job()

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
            self.signing_status.setText('İmza işlemleri için uygulama seçin')
            self.signing_fingerprint.clear()
            for button in (self.sign_copy_button, self.sign_verify_button, self.sign_export_button):
                button.setEnabled(False)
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
        from universal_existing_package_review import verified_signing_key
        from signing_manager import fingerprint, public_pem
        key = verified_signing_key(SIGNING_SETTINGS, app)
        return {'fingerprint': fingerprint(key), 'public_pem': public_pem(key)}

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
            centralize_keys(SIGNING_SETTINGS, configured_signing_directory(SIGNING_SETTINGS))
            self._refresh_signing_status()
        except SigningError as exc:
            QMessageBox.warning(self, 'Kayıt başarısız', str(exc))

    def _generate_key(self):
        app = self.selected_application_id()
        if not app:
            QMessageBox.warning(self, 'Uygulama seçimi gerekli',
                                'Kaynak Yönetimi → Katalog kaydı alanından PackPilot veya imza anahtarı oluşturacağınız uygulamayı seçin.')
            return
        try:
            if key_status(SIGNING_SETTINGS, app) is not None:
                QMessageBox.information(self, 'İmza anahtarı kayıtlı',
                                        'Bu uygulamanın kayıtlı imza anahtarını kullanın.')
                return
        except (SigningError, OSError) as exc:
            QMessageBox.warning(self, 'İmza ayarı okunamadı', str(exc))
            return
        destination = str(configured_signing_directory(SIGNING_SETTINGS) / (app + '.key'))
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
            status = getattr(self, '_last_github_connection', None) or {}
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

    def _local_to_github_pr(self, upload=False, *, source=None, source_mode='folder'):
        """Never mutate the original local folder or push directly to main."""
        if self.source_mode != 'computer' and source is None:
            QMessageBox.information(self, 'Yerel kaynak', 'Önce sol menüden Yerel kaynak seçeneğini kullanın.')
            return
        app = APPLICATIONS[self.app_choice.currentText()]
        source = source or self._local_source_folders.get(app, '')
        valid_source = Path(source).is_dir() if source_mode == 'folder' else Path(source).is_file()
        if not source or not valid_source:
            QMessageBox.warning(self, 'Yerel kaynak gerekli', 'Önce kaynak klasörünü veya ZIP dosyasını seçin.')
            return
        from github_sync import repositories
        repo = repositories().get(app)
        if not repo:
            QMessageBox.warning(self, 'Özel depo gerekli', 'Uygulamanın kayıtlı kaynak deposu bulunamadı.')
            return
        preview_key = (app, source, source_mode, repo)
        previous = getattr(self, '_source_pr_preview', None)
        if upload:
            if not previous or previous[0] != preview_key:
                QMessageBox.warning(self, 'Ön inceleme gerekli',
                                    'Önce seçilen kaynağın ve gönderim biçiminin değişikliklerini inceleyin.')
                return
            mode_label = {'folder': 'Kaynak dosyaları', 'zip-files': 'ZIP açılarak kaynak dosyaları',
                          'zip-archive': 'archives klasöründe tek ZIP dosyası'}[source_mode]
            answer = QMessageBox.question(self, 'GitHub taslak PR onayı',
                f'Kaynak: {source}\nHedef: {repo}\nGönderim: {mode_label}\n\n'
                'Yalnızca yeni/değişen ve güvenlik filtresinden geçen kaynaklar '
                'GitHub üzerinde yeni bir inceleme dalına YÜKLENECEK ve taslak PR açılacak. '
                'main dalı, kurulu program ve mevcut dosyalar değiştirilmeyecek. Devam edilsin mi?',
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No)
            if answer != QMessageBox.StandardButton.Yes:
                return
        command = [sys.executable, str(ROOT / 'local_github_pr.py'), '--app', app, '--source', source,
                   '--require-private', '--source-mode', source_mode, '--expected-repository', repo]
        if upload:
            command.append('--upload')
            command.extend(['--expected-preview', previous[1]])
        else:
            self._source_pr_preview = None
            self._source_pr_preview_request = preview_key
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

    def _check_registered_source(self):
        if not self._require_application():
            return
        app = APPLICATIONS[self.app_choice.currentText()]
        if app == SELF_APP:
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
                'Yalnızca kaynak ve sürüm doğrulaması yapılacak. Devam edilsin mi?',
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

        command.append('--check-only')
        if app == 'playlist-studio' and self.playlist_review.isChecked():
            command.append('--playlist-review')
        workflow_stages = ['Kaynakları hazırla', 'Kaynakları ve sürümü doğrula']
        if app == 'playlist-studio' and self.playlist_review.isChecked():
            workflow_stages.insert(1, 'Geçici inceleme dalına geç')
        self._launch(command, 'Kaynakları al ve kontrol et',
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
            back = QPushButton('← Ana Sayfaya dön')
            back.setObjectName('secondaryButton')
            back.setMaximumWidth(220)
            back.clicked.connect(self._open_dashboard)
            page_layout.addWidget(back)
            back.hide()
            if attr == '_queue_page':
                # App list is populated only after the main UI has been constructed.
                # Use a temporary safe ID; the selected project is synced on open.
                initial_app_id = APPLICATIONS.get(self.app_choice.currentText(), '')
                tool = OperationQueueDialog(initial_app_id, page)
                self._queue_dialog = tool
                tool.use_embedded_navigation()
            else:
                tool = WindowsTestCenterDialog(page)
                self._windows_test_dialog = tool
                tool.independent_profile = self.config.get('windows_test_runner_profile', '')
                tool.independent_profile_changed.connect(self._save_independent_test_profile)
                tool.release_requested.connect(self._resume_release_from_windows_test)
            tool.setWindowFlags(Qt.Widget)
            tool.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
            from adaptive_content import scrollable_content
            page_layout.addWidget(scrollable_content(tool, page), 1)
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
            back = QPushButton('← Ana Sayfaya dön')
            if attr == '_history_page':
                self.history_page_back_button = back
                back.clicked.connect(self._history_back)
            else:
                back.clicked.connect(self._open_dashboard)
            page_layout.addWidget(back)
            back.hide()
            tool = widget_class(self._queue_dialog.queue.path, parent=page)
            tool.setWindowFlags(Qt.Widget)
            tool.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
            from adaptive_content import scrollable_content
            page_layout.addWidget(scrollable_content(tool, page), 1)
            tool.show()
            self.stage_stack.addWidget(page)
            self.stage_titles.append(label)
            self.stage_hints.append(label)
            self.stage_panels.append((back, page))
            setattr(self, attr, page)
            setattr(self, attr + '_widget', tool)
        open_test = QPushButton('Seçili paketi Windows Test Merkezi’nde aç')
        self.history_windows_test_button = open_test
        open_test.clicked.connect(self._open_selected_history_artifact_in_windows_test)
        self._history_page.layout().insertWidget(2, open_test)
        self._queue_dialog.embedded_history_callback = self._open_history_page
        self._queue_dialog.embedded_release_callback = self._open_release_status_page

    def _open_history_page(self, *, automatic=False):
        self._automatic_history_return = automatic
        self.history_page_back_button.hide()  # Shared header owns navigation.
        self._history_page_widget.refresh()
        self._history_page_widget.set_view('records')
        self.history_windows_test_button.hide()
        self._select_stage(self.stage_stack.indexOf(self._history_page))
        self._mark_primary_navigation('history', route='history-records')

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
        self._windows_test_dialog.use_setup(entries[-1]['file'])
        self._open_windows_test_center()

    def _open_result_windows_test(self):
        context = self._release_preparation_context
        artifact = context.get('draft_artifact') or context.get('artifact')
        if artifact and self.thread is None:
            self._windows_test_dialog.use_setup(artifact)
            self._open_windows_test_center()

    def _save_independent_test_profile(self, path):
        self.config['windows_test_runner_profile'] = path
        self._save_config()

    def _resume_release_from_windows_test(self, artifact, evidence):
        if artifact not in (self._release_preparation_context.get('artifact'),
                            self._release_preparation_context.get('draft_artifact')):
            self._release_preparation_context = {'artifact': artifact}
        self._release_preparation_context.update(evidence)
        self._open_release_preparation()

    def _open_windows_test_center(self):
        self._select_stage(self.stage_stack.indexOf(self._windows_test_page))
        self._mark_primary_navigation('windows')

    def _open_operation_queue(self):
        app_id = APPLICATIONS.get(self.app_choice.currentText())
        if not app_id:
            app_id = getattr(self, 'operation_app', 'generic-project')
        self._queue_dialog.app_id = app_id
        self._queue_dialog.package_button.setEnabled(self.thread is None and app_id in VERIFIED_BUILD and app_id != SELF_APP)
        self._queue_dialog.refresh()
        self._select_stage(self.stage_stack.indexOf(self._queue_page))
        self._mark_primary_navigation('history', route='history-queue')

    def _check_tools(self):
        if self.thread is not None:
            self._open_required_tools_settings()
            return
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
        """Check the selected source with its independent or managed workflow."""
        if not self.selected_application_id():
            return self._check_expert_source()
        if self.package.isChecked():
            return self._open_generic_package(automatic=False)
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
        self.github_status_button.setText('Yenile')
        self.github_status_button.setToolTip('GitHub bağlantısını ve Ana Sayfa bilgilerini yenile')
        self._refresh_prechecks()

    def _github_login(self):
        # The last explicit check is already verified; never invoke a CLI/network
        # command from the GUI thread merely because a login button was clicked.
        current = getattr(self, '_last_github_connection', None) or {'connected': False}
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
        """Check GitHub asynchronously, without transient Windows consoles."""
        if getattr(self, 'github_check_thread', None) is not None:
            return  # A single in-flight request; no competing CLI processes.
        self.github_status.setText('Kontrol ediliyor…')
        self.github_status_button.setEnabled(False)
        self.github_check_button.setEnabled(False)
        self.github_check_thread = QThread(self)
        self.github_check_worker = GitHubCheckWorker()
        self.github_check_worker.moveToThread(self.github_check_thread)
        self.github_check_thread.started.connect(self.github_check_worker.run)
        self.github_check_worker.finished.connect(self._github_check_finished)
        self.github_check_worker.finished.connect(self.github_check_thread.quit)
        self.github_check_thread.finished.connect(self.github_check_worker.deleteLater)
        self.github_check_thread.finished.connect(self.github_check_thread.deleteLater)
        self.github_check_thread.finished.connect(self._github_check_cleanup)
        self.github_check_thread.start()

    @Slot(dict)
    def _github_check_finished(self, status):
        self._set_github_connection_ui(status)
        if hasattr(self, 'system_status_github_action'):
            account = status.get('account') or ''
            self.system_status_github_action.setText(
                'GitHub: Bağlı' + (f' ({account})' if account else '')
                if status.get('connected') else 'GitHub: Bağlı değil')
        if status.get('connected') and hasattr(self, 'release_center_panel'):
            account = status.get('account')
            if getattr(self, '_repository_catalog_account', None) != account:
                self._repository_catalog_account = account
                self.release_center_panel._refresh_github_repositories(after_login=True)
        else:
            self._repository_catalog_account = None
        message = str(status.get('message') or 'GitHub bağlantısı kontrol edilemedi.')
        account = str(status.get('account') or '')
        self.log.appendPlainText(message +
                                 ((' Kullanıcı: ' + account) if status.get('connected') and account else ''))

    @Slot()
    def _github_check_cleanup(self):
        self.github_check_thread = None
        self.github_check_worker = None
        self.github_status_button.setEnabled(True)
        self.github_check_button.setEnabled(True)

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

    def _retry_with_project_input(self):
        live = getattr(self, '_awaiting_project_input', False)
        if (self.thread is not None and not live) or not self._required_project_file:
            return
        filename = self._required_project_file
        selected, _ = QFileDialog.getOpenFileName(
            self, f'Proje yapılandırma dosyasını seç ({filename})', str(Path.home()), f'Yapılandırma ({filename});;Tüm dosyalar (*)')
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
            if live:
                from recovery_storage import write
                write(self._input_response_file, {'path': selected})
                model = getattr(self, '_overall_progress', None)
                if model is not None:
                    waited = time.monotonic() - self._input_wait_started
                    model.started += waited
                    model.stage_started += waited
                self._awaiting_project_input = False
                self._required_project_file = None
                self.result_input_button.hide()
                self._overall_progress_timer.start()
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

    def _launch(self, command, description, *, workflow_stages=None, extra_env=None, release_app=None):
        generic = len(command) > 1 and Path(command[1]) == ROOT / 'generic_exe.py'
        tool_diagnostics = len(command) > 1 and Path(command[1]) == ROOT / 'tool_check.py'
        if not (generic or tool_diagnostics or release_app) and not self._require_application():
            return
        if self.thread is not None:
            self.log.appendPlainText('Önce çalışan işlemin tamamlanmasını bekleyin.')
            return
        self._project_retry_command = tuple(command)
        if (self._ready_package_pending is not None
                and tuple(command) != self._ready_package_pending['command']):
            self._ready_package_pending = None
        self.result_ready_package_button.hide()
        self._required_project_file = None
        self._required_project_fields = ()
        self.result_input_button.hide()
        self._awaiting_project_input = False
        self._packaging_technology = ''
        from operation_feedback import Feedback
        self.feedback = Feedback(OPERATION_STATE / 'operations.json')
        self.operation_app = ('generic-project' if generic else 'system-tools' if tool_diagnostics
                              else release_app or APPLICATIONS[self.app_choice.currentText()])
        self._operation_control = None
        self._operation_pause_requested = False
        try:
            self.feedback.start(self.operation_app, description)
        except ValueError as exc:
            self.log.appendPlainText(str(exc))
            return
        from safe_cancel_policy import can_cancel
        self._current_cancel_allowed = can_cancel(command, ROOT)
        self._workflow_cancel_file = None
        if len(command) > 1 and Path(str(command[1])) in {ROOT / 'workflow.py', ROOT / 'local_delivery.py', ROOT / 'generic_exe.py',
                                                        ROOT / 'automatic_draft_pipeline.py', ROOT / 'ready_package_pipeline.py'}:
            import uuid
            self._workflow_cancel_file = OPERATION_STATE / ('cancel-' + uuid.uuid4().hex)
            command = list(command) + ['--cancel-file', str(self._workflow_cancel_file)]
            self._current_cancel_allowed = True
            from operation_control import Control
            self._operation_control = Control.create(OPERATION_STATE / 'controls', self.operation_app)
        if generic:
            self._input_response_file = self._workflow_cancel_file.with_suffix('.input.json')
            command = list(command) + ['--input-response-file', str(self._input_response_file)]
        # Check-only workflows deliberately produce no installer. Keep their
        # result distinct from a build with a missing output artifact.
        program = Path(str(command[1])).name if len(command) > 1 else ''
        self.progress_phase_title.setText(
            'Yayın dosyaları hazırlanıyor' if program == 'universal_release.py' else 'Kaynak dosyaları hazırlanıyor')
        self.progress_phase_title.show()
        self.progress_status.clear()
        self.progress_status.hide()  # No duplicate 'starting' / 'preparing' status.
        self.progress_stage_count.show()
        self._overall_progress = None
        self._final_overall_percent = 0
        self._final_stage_percent = (None, None)
        self._expert_test_only = generic and '--test-only' in command
        if program == 'generic_exe.py' and not self._expert_test_only:
            self._remember_packaging_source(command)
            from overall_progress import OverallProgress, profile_key
            self._overall_profile_key = profile_key(command)
            history = self.config.get('packaging_duration_profiles', {}).get(self._overall_profile_key)
            self.progress_status.setText('')
            self._overall_progress = OverallProgress(history)
            if not hasattr(self, '_overall_progress_timer'):
                self._overall_progress_timer = QTimer(self)
                self._overall_progress_timer.setInterval(500)
                self._overall_progress_timer.timeout.connect(self._render_overall_progress)
            self._overall_progress_timer.start()
        self._measured_progress = None
        self._cleanup_detail = None
        # Every new build/test attempt invalidates prior forward-navigation
        # evidence until its actual completion is verified again.
        if generic:
            self._expert_build_verified_context = None
            self._expert_build_verified_version = None
            self._expert_sign_verified_context = None
        self.operation_kind = ('source_test' if self._expert_test_only else
                               'source_check' if program == 'workflow.py' and '--check-only' in command else
                               'signed_package_review' if program == 'recovery_cli.py' and 'import-package' in command else
                               {'github_actions_import.py': 'actions_zip_import',
                                  'automatic_draft_pipeline.py': 'common_draft_flow',
                                  'ready_package_pipeline.py': 'common_draft_flow',
                                'actions_setup_review.py': 'actions_setup_review',
                                'signing_cli.py': 'local_sign',
                                'release_job_cli.py': 'managed_release_check',
                                'universal_release.py': 'universal_release_review'}.get(program))
        self._record_main_workflow = generic or program in {'workflow.py', 'local_delivery.py'}
        self._local_delivery_mode = program == 'local_delivery.py'
        self._local_delivery_build_only = self._local_delivery_mode and '--build-only' in command
        self._local_delivery_cleanup = self._local_delivery_mode and '--cleanup-source' in command
        self._generic_managed_required = generic and '--managed-jobs' in command
        self._source_recipe_prompted = False
        self._candidate_draft_result = None
        self.operation_description = description
        self._journal_cleanup_generation += 1  # Invalidate a previous run's 30-second expiry.
        # A new real operation automatically reveals the journal on any page.
        # The user may still hide it afterwards without stopping the work.
        self._journal_open = True
        self._workflow_stage_plan = tuple(workflow_stages or ())
        self._expert_build_operation_context = None
        if generic and not self._expert_test_only and hasattr(self, 'expert_profile_inputs'):
            context = self._expert_profile_context()
            option = '--source' if context[1] == 'computer' else '--github'
            if context[2] and option in command:
                actual = str(command[command.index(option) + 1])
                if actual == context[2] or (option == '--github' and actual.casefold() == context[2].casefold()):
                    self._expert_build_operation_context = context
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
        self._job_origin_page = current_page
        self.result_panel.setVisible(False)
        self._journal_report_open = False
        self._journal_report_ready = False
        self.journal_report_view.clear()
        self._update_compact_journal()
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
            self.progress_status.setText('')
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
        self.progress_stage_count.setText(f'Aşama 1 / {len(self._workflow_stage_plan)}' if self._workflow_stage_plan else 'Hazırlanıyor')
        self.progress_operation_label.setText(description)
        self.operation_progress.setFormat('')
        self.operation_progress.setTextVisible(False)
        self.operation_progress.setRange(0, 100)
        self.operation_progress.setValue(0)
        self.operation_progress.setVisible(False)
        self.quick_status.setStyleSheet('')
        self.quick_status.setText('● İşlem sürüyor')
        self.quick_status.setToolTip(description)
        self._cancel_pending = False
        self._close_after_stop = False
        self._last_worker_activity = time.monotonic()
        self._idle_warning_issued = False
        self.cancel_button.setText('İptal Et')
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
        self.worker.measure_workload = self._overall_progress is not None
        self.worker.extra_env = dict(extra_env or {})
        if generic and self.config.get('build_python'):
            self.worker.extra_env['PILOTAGE_BUILD_PYTHON'] = self.config['build_python']
        if self._operation_control is not None:
            self.worker.control = self._operation_control
            self.worker.extra_env = {**self.worker.extra_env, **self._operation_control.environment()}
            self.pause_button.setText('Duraklat')
            self.pause_button.setVisible(True)
            self.pause_button.setEnabled(True)
            self._control_timer.start()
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
    def _save_support_report(self):
        from support_report import build, save
        try:
            report = build((ROOT / 'VERSION.txt').read_text(encoding='utf-8').strip(),
                           getattr(self, 'operation_app', 'custom-project'),
                           self._support_result_code, getattr(self, 'operation_log_lines', ()),
                           job=getattr(self, '_release_session', {}).get('job'))
            target, _ = QFileDialog.getSaveFileName(self, 'Destek raporu kaydet',
                                                   'Package-Pilotage-Destek.json', 'JSON (*.json)')
            if target:
                save(target, report)
                self._append_detailed_log('Destek raporu kaydedildi; ham günlük ve gizli dosyalar aktarılmadı.')
        except (OSError, ValueError, AttributeError) as exc:
            QMessageBox.warning(self, 'Destek raporu kaydedilemedi', str(exc))

    @Slot()
    def _toggle_operation_pause(self):
        control = getattr(self, '_operation_control', None)
        if control is None or self.worker is None or getattr(self, '_cancel_pending', False):
            return
        try:
            requested = not self._operation_pause_requested
            control.request('pause' if requested else 'running')
            self._operation_pause_requested = requested
            self.pause_button.setText('Devam Et' if requested else 'Duraklat')
            self.operation_phase.setText('Duraklatma istendi · çalışan adım güvenle bitecek'
                                         if requested else 'Devam isteği gönderildi · kanıtlar yeniden denetleniyor')
        except (OSError, ValueError) as exc:
            self._append_detailed_log('İşlem kontrolü uygulanamadı: ' + str(exc))

    def _refresh_operation_control(self):
        control = getattr(self, '_operation_control', None)
        if control is None:
            return
        try:
            status = control.status()
            phase = status['phase']
            if phase == 'paused':
                self.operation_phase.setText('Duraklatıldı · ' + status.get('checkpoint', ''))
                self.progress_status.setText('Duraklatıldı')
                self._last_worker_activity = time.monotonic()
                self._set_idle_stage_warning(False)
            elif phase == 'blocked':
                self.pause_button.setEnabled(False)
                self.operation_phase.setText('Devam engellendi · kaynak veya kanıt kontrolünü inceleyin')
            elif phase == 'running' and not self._operation_pause_requested:
                if self.progress_status.text() == 'Duraklatıldı':
                    self.progress_status.setText('Devam ediyor')
                    self._last_worker_activity = time.monotonic()
        except (OSError, ValueError, KeyError) as exc:
            self.pause_button.setEnabled(False)
            self._append_detailed_log('İşlem kontrol kaydı okunamadı: ' + str(exc))
            self._control_timer.stop()

    @Slot()
    def _cancel_safe_operation(self):
        if self.worker is None or self.thread is None:
            return
        self.pause_button.setEnabled(False)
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
        control = getattr(self, '_operation_control', None)
        if control is not None:
            try:
                if control.status()['phase'] == 'paused':
                    return
            except (OSError, ValueError, KeyError):
                pass
        if getattr(self, '_awaiting_project_input', False):
            return
        if self.thread is None or not self.thread.isRunning():
            self._operation_watchdog.stop()
            return
        silent_for = time.monotonic() - self._last_worker_activity
        if silent_for >= 120 and not self._idle_warning_issued:
            self._idle_warning_issued = True
            self._set_idle_stage_warning(True)
            self.operation_log_lines.append(
                'UYARI: Son 120 saniyedir yeni çıktı yok. İşlem devam ediyor olabilir; '
                'Ayrıntılı günlükten inceleyebilir veya İşlemi durdur seçeneğini kullanabilirsiniz.')
            self.statusBar().showMessage('İşlemden 2 dakikadır çıktı alınamadı; durumu kontrol edin.')

    def _set_idle_stage_warning(self, visible):
        from PySide6.QtWidgets import QToolTip
        for row in self.journal_stage_rows:
            row.setProperty('idleWarning', bool(visible and row.property('stageStatus') == 'Çalışıyor'))
            row.update()
        if not visible:
            QToolTip.hideText()

    @Slot(str)
    def _worker_line(self, message):
        self._last_worker_activity = time.monotonic()
        if getattr(self, '_idle_warning_issued', False):
            self.statusBar().clearMessage()
            self._set_idle_stage_warning(False)
        self._idle_warning_issued = False
        if message.startswith('PACKAGING_WORKLOAD='):
            self._record_automatic_progress(message)
            return
        self.operation_log_lines.append(message)
        if message.startswith('SOURCE_PR_PREVIEW='):
            digest = message.split('=', 1)[1]
            request = getattr(self, '_source_pr_preview_request', None)
            if request and len(digest) == 64 and all(char in '0123456789abcdef' for char in digest):
                self._source_pr_preview = (request, digest)
            self._source_pr_preview_request = None
        if message.startswith(('PROJECT_TECHNOLOGY=','PACKAGING_TECHNOLOGY=')):
            try:
                info=json.loads(message.split('=',1)[1])
                technology=info['label']
                if not isinstance(technology,str) or not 0<len(technology)<=100:
                    raise ValueError('Geçersiz teknoloji etiketi')
                packager=info.get('packager','')
                if not isinstance(packager,str) or len(packager)>80:
                    raise ValueError('Geçersiz paketleyici etiketi')
                self._packaging_technology=technology+(' · '+packager if packager else '')
                origin=getattr(self,'_job_origin_page',None)
                if origin is not None:
                    for field in origin.findChildren(QLabel,'packageDetectedTechnology'):
                        field.setText(self._packaging_technology)
                self._refresh_stage_journal()
            except (ValueError,KeyError,TypeError):
                pass
        # Source recipes now run on the explicit Build action, without an
        # extra dialog. An old approval message is never auto-accepted.
        if message.startswith('PROJECT_INPUT_REQUIRED='):
            try:
                request = json.loads(message.split('=', 1)[1])
                if request.get('waiting') and self.operation_app == 'generic-project':
                    from project_build_inputs import TEMPLATES
                    if request['filename'] not in TEMPLATES.values():
                        raise ValueError('Bilinmeyen yapılandırma dosyası')
                    self._required_project_file = request['filename']
                    self._required_project_fields = tuple(request['fields'])
                    self._awaiting_project_input = True
                    self._input_wait_started = time.monotonic()
                    self._overall_progress_timer.stop()
                    self.progress_phase_title.setText('Proje yapılandırma dosyası bekleniyor')
                    self.result_heading.setText('Proje yapılandırma dosyası gerekli')
                    self.result_description.setPlainText('Eksik dosya: ' + request['filename'] + '\nGerekli alanlar: ' + ', '.join(request['fields']))
                    self.result_input_button.setText('Yapılandırma dosyasını seç ve devam et')
                    self.result_input_button.show()
                    self.stage_stack.setCurrentWidget(self.result_panel)
                    QTimer.singleShot(0, self._retry_with_project_input)
            except (ValueError, TypeError, KeyError):
                pass
        if message.startswith('PROJECT_INPUT_RESUMED='):
            self._required_project_file = None
            self._required_project_fields = ()
            self._awaiting_project_input = False
            self.result_input_button.hide()
            self.result_heading.setText('İşlem devam ediyor')
            self.result_description.setPlainText('Yapılandırma doğrulandı; aynı çalışma alanında devam ediliyor.')
            origin = getattr(self, '_job_origin_page', None)
            if origin is not None and self.stage_stack.currentWidget() is self.result_panel:
                self.stage_stack.setCurrentWidget(origin)
        if getattr(self, '_automatic_operation_active', False) or getattr(self, '_overall_progress', None) is not None or message.startswith(('PACKAGING_PROGRESS=', 'WORKSPACE_CLEANUP_DETAIL=')):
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
            stages = stage_summary(self.operation_log_lines, None, self._workflow_stage_plan,
                                   preserve_titles=getattr(self, 'operation_kind', None) == 'universal_release_review')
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
                if (getattr(self, '_local_delivery_mode', False)
                        or getattr(self, 'operation_kind', None) == 'common_draft_flow'):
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
        self._control_timer.stop()
        self.pause_button.setEnabled(False)
        if hasattr(self, '_operation_watchdog'):
            self._operation_watchdog.stop()
        self.cancel_button.setEnabled(False)
        self_archive = None
        verified_format = None
        verified_version = ''
        if (result == 0 and isinstance(getattr(self, '_signing_evidence', None), dict)
                and self._signing_evidence.get('status') == 'verified'
                and self._signing_evidence.get('package_signature_verified') is True
                and self._signing_evidence.get('manifest_signature_verified') is True
                and getattr(self, '_expert_build_verified_context', None) == self._expert_profile_context()):
            self._expert_sign_verified_context = self._expert_profile_context()
        if getattr(self, '_expert_test_only', False):
            deferred = bool(result == 0 and getattr(self, '_automatic_stages', None)
                            and any(line.startswith('PROJECT_TESTS_DEFERRED=')
                                    for line in self.operation_log_lines))
            if result == 0 and not deferred and not any(line.startswith('PROJECT_TESTS_PASSED=')
                                                        for line in self.operation_log_lines):
                result = 1
            self._expert_last_test = (*self._expert_test_context,
                                      'compiled-test-required' if deferred else result)
        elif result in (0, 2) and self.operation_app == 'generic-project':
            try:
                from generic_exe import verified_result_receipt
                line = next(line for line in reversed(self.operation_log_lines)
                            if line.startswith('FINAL_OUTPUT_VERIFIED='))
                package, receipt = verified_result_receipt(
                    json.loads(line.split('=', 1)[1]),
                    require_managed=getattr(self, '_generic_managed_required', False))
                verified_version = receipt.get('version', '')
                verified_format = receipt.get('delivery', {}).get('format')
                if getattr(self, '_expert_build_operation_context', None) is not None:
                    self._expert_build_verified_context = self._expert_build_operation_context
                    self._expert_build_verified_version = verified_version
                    self._expert_build_verified_commit = receipt.get('source_git', {}).get('commit_sha')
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
        self._support_result_code = result
        control = getattr(self, '_operation_control', None)
        if control is not None:
            try:
                control.finish(result)
            except (OSError, ValueError) as exc:
                self._append_detailed_log('İşlem kontrol kapanış kaydı yazılamadı: ' + str(exc))
        self._finish_automatic_progress(result)
        if hasattr(self, 'feedback'):
            self.feedback.finish(self.operation_app, result)
        if hasattr(self, 'recovery_panel'):
            self.recovery_panel.refresh_job_status()
        message = ('Tamamlandı' if result == 0 else 'Kısmen tamamlandı · temizlik başarısız'
                   if result == 2 and self_archive else 'Kullanıcı tarafından durduruldu'
                   if result == 130 else f'Hata (kod {result})')
        if self.usage_mode == 'automatic':
            self.operation_progress.setRange(0, 100)
            self.operation_progress.setTextVisible(False)
            self.progress_status.setText('Tamamlandı' if result == 0 else
                                         'Kısmen tamamlandı' if result == 2 and self_archive else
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
                    if result == 0 and self.operation_app != 'system-tools'
                    and not getattr(self, '_expert_test_only', False) else None)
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
        preserve_titles = getattr(self, 'operation_kind', None) == 'universal_release_review'
        stage_results = stage_summary(getattr(self, 'operation_log_lines', ()), result, workflow_stages,
                                      preserve_titles=preserve_titles)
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
                                       for line in reversed(self.operation_log_lines)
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
                cleanup_detail = getattr(self, '_cleanup_detail', None)
                if cleanup_detail:
                    details.append('Temizlik kodu: ' + str(cleanup_detail.get('code'))
                                   + ' · Yol: ' + str(cleanup_detail.get('failed_path'))
                                   + ' · Neden: ' + str(cleanup_detail.get('reason')))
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
                    'main-source-test' if getattr(self, '_expert_test_only', False) else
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
                version=(verified_version or (release_readiness or {}).get('version') or
                         (self.version.text().strip() if self.operation_app != 'generic-project' else '')),
                operation=getattr(self, 'operation_description', 'Otomatik işlem'),
                exit_code=result,
                messages=getattr(self, 'operation_log_lines', ()),
                artifact=artifact,
                signing_evidence=signing_evidence,
                release_readiness=release_readiness)
        else:
            summary = result_text(result, output_dir, artifact, getattr(self, 'operation_kind', None),
                                  getattr(self, 'operation_log_lines', ()))
            summary = append_stage_summary(summary, getattr(self, 'operation_log_lines', ()), result,
                                           workflow_stages, preserve_titles=preserve_titles)
            if signing_evidence and signing_evidence.get('status') in {'unsupported', 'skipped'}:
                summary += '\n\nİmza: ' + str(signing_evidence.get('reason') or 'oluşturulmadı; paket imzasız adaydır.')
            elif signing_evidence and signing_evidence.get('status') == 'verified':
                summary += ('\n\nİmza ve updater manifesti bağımsız doğrulandı. '
                            'Bu sonuç Windows Authenticode imzası veya resmî yayın anlamına gelmez.')
            if release_readiness:
                from auto_release_readiness import format_report
                summary += '\n\n' + format_report(release_readiness)
        if result not in (0, 130):
            from journal_diagnostics import diagnostic_summary
            diagnostic = diagnostic_summary(getattr(self, 'operation_log_lines', ()))
            if diagnostic:
                summary += '\n\n' + diagnostic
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
                if line.startswith('PROJECT_INPUT_RESUMED='):
                    break  # Earlier configuration requests were already satisfied.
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
            summary = (f'Dosya bekleniyor: {filename}.{field_note}\n'
                       'Dosyayı seçtiğinizde mevcut ayarlarla işlem otomatik yeniden başlatılır. '
                       'Dosya değerleri günlüğe yazılmaz.')
            self.result_input_button.setText(f'{filename} dosyasını seç ve devam et')
            self.result_input_button.show()
        from operation_result_summary import compact_result_display
        self.result_description.setPlainText(compact_result_display(summary))
        self.journal_report_view.setPlainText(self.result_description.toPlainText())
        self._journal_report_ready = True
        self._journal_report_open = False
        self.result_status_hint.setText(
            'Doğrulanan çıktı ve eksik güvenlik adımlarını aşağıda inceleyin.' if result == 0 else
            'Paket başarıyla yayımlanmadı. Tamamlanan kontroller korunuyor; hatalı adım ve sonraki işlem aşağıda.'
            if result != 130 else 'İşlem durduruldu. Mevcut kanıtlar korunuyor; yayın yapılmadı.')
        self.result_heading.setText('İşlem sonucu' if result == 0 else
                        'İşlem durduruldu' if result == 130 else
                        'İşlem tamamlanamadı')
        self.result_folder_button.setVisible(result == 0 and artifact is not None)
        preparation = self._release_preparation_running
        self._release_preparation_running = None
        if preparation and preparation[2] == 'draft':
            from common_job_workspace import state, validate
            from managed_job_evidence import regular_child
            self._release_preparation_context['draft_verified'] = False
            try:
                path, _ = validate(self._release_session.get('job') or '', preparation[0], preparation[1])
                self._release_preparation_context['job'] = str(path)
                steps = state(path)['steps']
                if result == 0 and steps.get('draft'):
                    built = regular_child(path / 'output', steps['build']['artifact'])
                    self._release_preparation_context.update(draft_verified=True, draft_artifact=str(built))
            except (OSError, ValueError, KeyError):
                pass
        automatic = getattr(self, '_automatic_stages', None)
        if automatic and automatic['phase'] == 'build':
            if result in (0, 2) and self_archive:
                if self.config.pop('pending_automatic_build', None):
                    self._save_config()
                    self._refresh_pending_build_button()
            if automatic['release'] and result == 0 and self_archive and verified_format == 'setup':
                automatic['release_artifact'] = self_archive
        if result == 0 and self_archive and self.operation_app == 'generic-project':
            if verified_format == 'setup':
                context = {'artifact': self_archive}
                command = self._project_retry_command
                for option, key in (('--source', 'source'), ('--entry', 'entry')):
                    if option in command:
                        context[key] = command[command.index(option) + 1]
                self._release_preparation_context = context
        if preparation and preparation[2] == 'universal-draft':
            automatic_draft = self.__dict__.pop('_automatic_draft_running', False)
            self._release_preparation_context.pop('universal_approval', None)
            prefix = 'UNIVERSAL_RELEASE_VERIFIED='
            if result == 0:
                for line in self.operation_log_lines:
                    if not line.startswith(prefix):
                        continue
                    try:
                        report = json.loads(line[len(prefix):])
                        if (report.get('verified') is True and report.get('draft') is True
                                and (report.get('app'), report.get('version')) == preparation[:2]
                                and isinstance(report.get('approval_text'), str)):
                            context = self._release_preparation_context
                            if (report.get('repository'), report.get('tag')) == context.get('target'):
                                context['universal_approval'] = report['approval_text']
                                self._automatic_verified_draft = automatic_draft
                                from pending_release import draft_key
                                key = draft_key(preparation[0], context['artifact_sha256'])
                                self.config.setdefault('release_draft_links', {})[key] = {
                                    'sha256': context['artifact_sha256'], 'repository': report['repository'],
                                    'tag': report['tag'], 'approval_text': report['approval_text']}
                                self._save_config()
                    except (ValueError, TypeError, AttributeError):
                        continue
        if preparation and preparation[2] in ('publish', 'universal-publish') and result == 0:
            self._release_preparation_context['published'] = True
            from pending_release import draft_key, finish
            drafts = self.config.get('release_draft_links', {})
            digest = self._release_preparation_context.get('artifact_sha256')
            draft = drafts.pop(draft_key(preparation[0], digest), None)
            if drafts.get(preparation[0], {}).get('sha256') == digest:
                draft = drafts.pop(preparation[0])
            finished_pending = finish(self.config, preparation[0], digest)
            if finished_pending:
                self._refresh_pending_release_button()
            if draft or finished_pending:
                self._save_config()
        ready = (bool(preparation and (preparation[2] in ('draft', 'universal-draft') or result != 0))
                 or bool(result == 0 and self_archive
                         and self._release_preparation_context.get('artifact') == self_archive))
        self.result_release_preparation.setText('Yayına devam et' if preparation or automatic else 'Bu paketle yayına hazırlan')
        self.result_release_preparation.setVisible(ready)
        self.result_windows_test.setVisible(ready and bool(self._release_preparation_context.get('artifact')))
        self.result_ready_package_button.setVisible(result == 0
            and self._ready_package_pending is not None
            and self.operation_app == self._ready_package_pending['app'])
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
        elif self.stage_stack.currentWidget() is getattr(self, '_job_origin_page', None):
            # Keep the page and its navigation context after success/failure.
            # The report is an opt-in view inside the compact journal.
            self.result_home_button.hide()
        final_detail = message + '\n' + self.result_description.toPlainText()
        self.operation_log_lines.extend(('', final_detail))
        if not self._refresh_stage_journal(result):
            self._append_summary_log(message)
        self._journal_open = True
        self._update_compact_journal()
        self._schedule_journal_auto_hide()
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
        if self._required_project_file:
            self.result_heading.setText('Dosya bekleniyor')
            self.quick_status.setText('Dosya bekleniyor')
            self.quick_status.setStyleSheet('color: #eab308;')
            self.progress_status.setText('Dosya bekleniyor')
            self.progress_status.setProperty('progressState', 'waiting')
            self.progress_status.setProperty('statusBadge', True)
            self.progress_status.style().unpolish(self.progress_status)
            self.progress_status.style().polish(self.progress_status)
            self._prompt_project_input = True
            for row in self.journal_stage_rows:
                if row.property('stageStatus') == 'Başarısız':
                    row.setProperty('stageStatus', 'Dosya bekleniyor')
                    row.update()
        # Thread cleanup completes in _clear_thread. Keep all start buttons
        # locked until Qt has actually finished the worker thread.


    def _set_operation_controls(self, enabled):
        """One source of truth for buttons and project identity during a job."""
        self._operation_controls_locked = not enabled
        if not enabled:
            self._operation_control_states = [
                (w, w.isEnabled()) for w in self.findChildren(QWidget)
                if isinstance(w, (QPushButton, QToolButton, QComboBox, QLineEdit, QCheckBox))
                and w not in (self.cancel_button, self.pause_button)]
            for control, _ in self._operation_control_states:
                if control not in (self.detail_log_toggle, self.log_copy, self.log_clear, self.log_toggle, self.log_filter):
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
            self.go.setEnabled(bool(self._expert_profile_context()[2]))
            self.automate.setEnabled(True)
            self.source_check_button.setEnabled(not custom)
            for control, was_enabled in getattr(self, '_operation_control_states', []):
                from shiboken6 import isValid
                if isValid(control):
                    control.setEnabled(was_enabled)
            self._operation_control_states = []
        self._enable_navigation_controls()
        if enabled and hasattr(self, 'recovery_panel'):
            self.recovery_panel.refresh_job_status()
            from expert_stage_layout import refresh_context
            refresh_context(self)
        self._update_compact_journal()
        if hasattr(self, 'dashboard_page'):
            self.dashboard_page.refresh_runtime()

    @Slot()
    def _clear_thread(self):
        self._control_timer.stop()
        self.pause_button.hide()
        self._operation_control = None
        self._awaiting_project_input = False
        response = getattr(self, '_input_response_file', None)
        if response is not None:
            response.unlink(missing_ok=True)
        cancel_file = getattr(self, '_workflow_cancel_file', None)
        if cancel_file is not None:
            try:
                cancel_file.unlink(missing_ok=True)
            except OSError:
                pass
        self.thread = None
        self.worker = None
        view_mode = self.__dict__.pop('_busy_view_mode', None)
        if view_mode is not None:
            self.usage_mode = view_mode
            self.automatic_mode_button.setChecked(view_mode == 'automatic')
            self.manual_mode_button.setChecked(view_mode == 'manual')
            self.nav_scroll.setVisible(view_mode == 'manual')
        self._current_cancel_allowed = False
        self._cancel_pending = False
        if hasattr(self, 'dashboard_page'):
            self.dashboard_page.refresh()
        self.cancel_button.setText('İşlemi durdur')
        self.cancel_button.setVisible(False)
        self._set_operation_controls(True)
        if getattr(self, '_close_after_stop', False):
            self.__dict__.pop('_prompt_project_input', None)
            self.__dict__.pop('_automatic_stages', None)
            self.__dict__.pop('_automatic_verified_draft', None)
            QTimer.singleShot(0, self.close)
            return
        if self.__dict__.pop('_prompt_project_input', False):
            QTimer.singleShot(0, self._retry_with_project_input)

        automatic = self.__dict__.pop('_automatic_stages', None)
        if automatic:
            if automatic['phase'] == 'test':
                QTimer.singleShot(0, self, lambda: self._continue_automatic_build(automatic))
            elif automatic.get('release_artifact'):
                QTimer.singleShot(0, self, lambda: self._offer_automatic_release_preparation(
                    automatic['context'], automatic['release_artifact']))
        if self.__dict__.pop('_automatic_verified_draft', False):
            QTimer.singleShot(0, self, self._open_release_preparation)


    def _defer_close_until_workers_finish(self, event):
        """Keep the window alive with only one pending close retry."""
        event.ignore()
        if not self._close_retry_timer.isActive():
            self._close_retry_timer.start()

    def closeEvent(self, event):
        # Do not delete Qt signal objects while Python inspections still run.
        # This also protects normal close/exit, not only test teardown.
        with self._inspection_threads_lock:
            inspections_active = any(t.is_alive() for t in self._inspection_threads)
        if inspections_active:
            self._defer_close_until_workers_finish(event)
            return
        release_panel = getattr(self, 'release_center_panel', None)
        update_panel = getattr(self, 'app_update_panel', None)
        workers = [getattr(release_panel, name, None) for name in (
            '_repository_worker', '_preview_worker', '_version_worker', '_artifact_worker',
            '_source_profile_worker', '_private_repo_check_worker')]
        workers.append(getattr(update_panel, 'worker', None))
        recovery = getattr(self, 'recovery_panel', None)
        workers.extend(getattr(recovery, '_logo_workers', ()))
        workers.append(getattr(recovery, '_github_worker', None))
        workers.append(getattr(getattr(self, '_queue_dialog', None), '_thread', None))
        workers.extend((getattr(self, 'login_thread', None),
                getattr(self, 'github_check_thread', None),
                getattr(getattr(self, '_windows_test_dialog', None), 'worker', None)))
        login_thread = getattr(self, 'login_thread', None)
        login_worker = getattr(self, 'login_worker', None)
        if login_thread is not None and login_thread.isRunning() and login_worker is not None:
            login_worker.cancel_event.set()
        if any(worker is not None and worker.isRunning() for worker in workers):
            # Do not destroy a running QThread or terminate a verification midway.
            self._defer_close_until_workers_finish(event)
            return
        if self.thread is not None and self.thread.isRunning():
            event.ignore()
            if getattr(self, '_close_after_stop', False) or getattr(self, '_close_confirmation', None):
                return
            dialog = QMessageBox(self)
            dialog.setWindowTitle('İşlem devam ediyor')
            dialog.setText('Paketleme veya test işlemi henüz bitmedi.')
            dialog.setInformativeText('Uygulamayı güvenle kapatmak için işlemi durdurmayı isteyin. '
                                      'Durdurulamayan işler için ayrıca onay gerekir.')
            stay = dialog.addButton('Çalışmaya devam et', QMessageBox.RejectRole)
            stop = dialog.addButton('Durdur ve kapat', QMessageBox.AcceptRole)
            dialog.setDefaultButton(stay)
            self._close_confirmation = dialog

            def finish_close_confirmation(_result):
                try:
                    if dialog.clickedButton() != stop:
                        return
                    if self.thread is None or not self.thread.isRunning():
                        QTimer.singleShot(0, self, self.close)
                    elif self._cancel_safe_operation():
                        self._close_after_stop = True
                        if self.thread is None or not self.thread.isRunning():
                            QTimer.singleShot(0, self, self.close)
                finally:
                    self._close_confirmation = None
                    dialog.deleteLater()

            dialog.finished.connect(finish_close_confirmation)
            dialog.open()
            return
        self._inspection_shutting_down.set()
        self._close_after_stop = False
        confirmation = getattr(self, '_close_confirmation', None)
        if confirmation is not None and confirmation.isVisible():
            confirmation.reject()
        self._close_retry_timer.stop()
        for timer_name in ('_dashboard_timer', '_control_timer', '_log_flush_timer',
                           '_overall_progress_timer', '_operation_watchdog'):
            timer = getattr(self, timer_name, None)
            if timer is not None:
                timer.stop()
        update_timer = getattr(update_panel, 'ready_timer', None)
        if update_timer is not None:
            update_timer.stop()
        startup_check_timer = getattr(update_panel, 'startup_check_timer', None)
        if startup_check_timer is not None:
            startup_check_timer.stop()
        super().closeEvent(event)

    @staticmethod
    def _installed_version():
        try:
            return (ROOT / 'VERSION.txt').read_text(encoding='utf-8').strip() or 'Bilinmiyor'
        except OSError:
            return 'Bilinmiyor'

    def _sidebar_update_status_changed(self, message):
        summary = str(message).split('\n', 1)[0]
        self.sidebar_update_status.setText(summary)
        button = self.sidebar_update_button
        button.setToolTip(summary + '\nTıklayarak yeniden denetle')
        normalized = summary.casefold()
        up_to_date = ('daha yeni kararlı sürüm bulunamadı' in normalized or
                      'güncel sürüm' in normalized)
        available = ('imzası doğrulanmış yeni sürüm' in normalized)
        busy = 'denetleniyor' in normalized
        state = ('current' if up_to_date else 'available' if available else
                 'busy' if busy else 'idle')
        button.setProperty('updateState', state)
        if up_to_date:
            button.setText('✓')
            button.setIcon(QIcon())
        elif available:
            button.setText('!')
            button.setIcon(QIcon())
        else:
            button.setText('')
            from navigation_icons import navigation_icon
            button.setIcon(navigation_icon('refresh', dark=self.theme.currentIndex() == 0))
        button.style().unpolish(button)
        button.style().polish(button)
        panel = getattr(self, 'app_update_panel', None)
        button.setEnabled(panel is None or panel.worker is None)

    def _check_updates_from_sidebar(self):
        panel = getattr(self, 'app_update_panel', None)
        if panel is None:
            self.sidebar_update_status.setText('Güncelleme paneli hazır değil')
            return
        if panel.worker is not None or panel.pending_install is not None:
            self.sidebar_update_status.setText('Güncelleme kontrolü zaten çalışıyor')
            return
        panel.check()  # Signed check only; never stage/install implicitly.
        self.sidebar_update_button.setEnabled(panel.worker is None)

    def _refresh_topbar(self):
        if hasattr(self, 'dashboard_page'):
            self.dashboard_page.refresh()
        self._github_check()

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
        # Pure presentation values live outside the Qt window; widget updates
        # and the existing QSS rules deliberately remain in MainWindow.
        from theme_tokens import colors_for_theme
        bg, surface, foreground, muted, accent, border, sidebar, hover, button_hover, button_press = colors_for_theme(dark)
        check_icon = (ROOT / 'assets' / 'checkbox_checked.png').as_posix()
        combo_arrow = (ROOT / 'assets' / ('combo-chevron-dark.png' if dark else 'combo-chevron-light.png')).as_posix()
        self.setStyleSheet(build_main_stylesheet(dark=dark, bg=bg, surface=surface,
            foreground=foreground, muted=muted, accent=accent, border=border,
            sidebar=sidebar, hover=hover, button_hover=button_hover,
            button_press=button_press, check_icon=check_icon, combo_arrow=combo_arrow))
        for row in getattr(self, 'journal_stage_rows', ()):
            row.setProperty('journalLightTheme', not dark)
            row.update()
        from expert_chooser_card import ExpertStageMark
        for mark in self.findChildren(ExpertStageMark):
            mark.set_theme(dark)
        self._refresh_button_presentation()
        from navigation_icons import navigation_icon
        from PySide6.QtCore import QSize
        if hasattr(self, 'dashboard_page'):
            self.dashboard_page.refresh_navigation_icons(dark)
        self.github_status_button.setIcon(navigation_icon('refresh', dark=dark))
        self.github_status_button.setIconSize(QSize(17, 17))
        self.system_status_button.setIcon(navigation_icon('activity', dark=dark))
        self.system_status_button.setIconSize(QSize(18, 18))
        if self.sidebar_update_button.property('updateState') not in ('current', 'available'):
            self.sidebar_update_button.setIcon(navigation_icon('refresh', dark=dark))
        self.sidebar_update_button.setIconSize(QSize(17, 17))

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
    from dialog_language import create_application
    app = create_application(sys.argv)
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
    from unittest.mock import patch
    from PySide6.QtCore import QCoreApplication, QEvent
    from app_update_panel import AppUpdatePanel
    from release_center_panel import ReleaseCenterPanel
    from visual_identity import LOGO
    if not LOGO.is_file():
        raise RuntimeError('Kurulu pakette uygulama logosu eksik: ' + str(LOGO))
    if not (ROOT / 'assets' / 'icons' / 'copy.svg').is_file():
        raise RuntimeError('Kurulu pakette ikon kaynakları eksik.')
    with patch.object(ReleaseCenterPanel, '_refresh_github_repositories', lambda self: None), \
            patch.object(AppUpdatePanel, 'automatic_check', lambda self: None), \
            patch.object(MainWindow, '_load_config', lambda self: {}), \
            patch.object(MainWindow, '_save_config', lambda self: None):
        from dialog_language import create_application
        app = create_application([sys.argv[0]])
        if not app.dialog_catalog_loaded:
            raise RuntimeError('Kurulu pakette Qt Türkçe çeviri kataloğu eksik.')
        app.setStyle('Fusion')
        window = MainWindow()
        app.processEvents()
        if window.centralWidget() is None:
            raise RuntimeError('Ana arayüz oluşturulamadı.')
        if not window.close():
            raise RuntimeError('Ana pencere güvenle kapatılamadı.')
        window.deleteLater()
        QCoreApplication.sendPostedEvents(None, QEvent.DeferredDelete)
        app.processEvents()
    return 0


if __name__ == '__main__':
    if len(sys.argv) > 1 and sys.argv[1] == '--pilotage-cli':
        from frozen_cli import dispatch_child
        raise SystemExit(dispatch_child(sys.argv[2:], ROOT))
    if len(sys.argv) > 1 and sys.argv[1] == '--pilotage-smoke-test':
        raise SystemExit(_frozen_smoke_test())
    raise SystemExit(main())
