"""PackPilot — non-publishing PySide6 desktop launcher."""
from project_registry import registry_path
from main_window_chrome import initialize_window_heading, initialize_window_selectors_and_result
from main_navigation_workspace import initialize_navigation_workspace
from expert_stage_controls import initialize_expert_stage_controls
from source_tool_controls import initialize_source_and_tool_controls
from operation_journal_setup import initialize_operation_journal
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
from automatic_workflow_state import (new_automatic_plan, saved_automatic_plan,
    pending_source_matches, source_phase_matches, matching_test_evidence)
from theme_stylesheet import build_main_stylesheet
from main_page_builders import MainPageBuildersMixin
from generic_package_page import GenericPackagePageMixin
from worker_event_handlers import WorkerEventHandlersMixin
from main_workflow_actions import MainWorkflowActionsMixin
from precheck_panel_actions import PrecheckPanelActionsMixin
from expert_profile_actions import ExpertProfileActionsMixin
from integrated_tool_pages import IntegratedToolPagesMixin
from release_workflow_actions import ReleaseWorkflowActionsMixin
from source_drop_widgets import ProjectSourceField, AutomaticSourceDropField, AutomaticSourceDropPage

from PySide6.QtCore import QObject, QThread, Signal, Slot, Qt, QSize, QTimer, QEvent
from PySide6.QtGui import QPalette, QIcon, QKeySequence, QShortcut, QTextCursor, QTextCharFormat, QColor, QPixmap
from PySide6.QtWidgets import (QApplication, QMainWindow, QWidget, QVBoxLayout,
    QHBoxLayout, QLabel, QComboBox, QLineEdit, QPushButton, QFileDialog,
    QPlainTextEdit, QCheckBox, QMessageBox, QFrame, QGridLayout, QScrollArea, QSizePolicy, QStackedWidget, QListView, QInputDialog, QToolButton, QProgressBar, QDialog, QFormLayout, QDialogButtonBox, QTabWidget, QStyle, QMenu, QStackedLayout)

ROOT = Path(__file__).resolve().parent
OPERATION_STATE = (Path.home() / '.package-pilotage' / 'local-state'
                   if getattr(sys, 'frozen', False) else ROOT / 'local-state')
CONFIG_PATH = Path.home() / '.paketleme-merkezi.json'
from catalog import CATEGORIES, APPLICATIONS, SELF_APP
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
KINDS = {}
from tool_check import check_tools
from tool_install import PACKAGES, install_command
from signing_manager import inspect_key, enroll_key, key_status, generate_unique_key, SigningError
from signing_onboarding import provision_missing_key
from signing_key_directory import key_directory as configured_signing_directory, centralize_keys
from local_source_prepare import project_root_for_entry
from source_path_display import format_source_selection, SOURCE_PLACEHOLDER
SIGNING_SETTINGS = Path.home() / ".paketleme-merkezi-signing.json"


class _ExternalSignCancelled(Exception):
    """User dismissed a preflight dialog; no signature was attempted."""


class _ExternalSignPreflightFailed(Exception):
    """User-visible input or evidence check failed before signing."""


class PackageWorker(QObject):
    line = Signal(str)
    lines = Signal(object)  # Batched output: one Qt event for many verified raw lines.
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
        self.batch_output = False  # Opt in from the real GUI; keep worker API compatible.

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
            from worker_launch_plan import prepare_worker_launch
            child_command, child_env, options = prepare_worker_launch(
                self.command, self.extra_env, root=ROOT,
                frozen=getattr(sys, 'frozen', False), executable=sys.executable)
            process = subprocess.Popen(child_command, cwd=str(ROOT), env=child_env,
                stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                text=True, encoding='utf-8', errors='replace', bufsize=1, **options)
            self._process = process
            # A force request may have happened before Popen returned.
            if self.force_requested.is_set():
                self.force_stop()
            if self.batch_output:
                from worker_output_batch import LineBatcher
                batcher = LineBatcher(self.lines.emit, max_lines=64, max_delay=0.075)
                for message in process.stdout:
                    batcher.add(message.rstrip('\n'))
                batcher.flush()
            else:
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








class ReleaseRepositoryListWorker(QThread):
    """List authorized GitHub repositories without blocking the Qt GUI."""
    completed = Signal(object, str)

    def run(self):
        from github_project_catalog import available_repositories
        try:
            self.completed.emit(available_repositories(), '')
        except (ValueError, OSError) as exc:
            self.completed.emit([], str(exc))
        except Exception:
            self.completed.emit([], 'GitHub depo listesi okunamadı')


class _ProjectInspectionSignals(QObject):
    catalog_completed = Signal(object, str)
    """Deliver read-only source inspection to the Qt GUI thread."""
    completed = Signal(int, object, object, object)
    version_hint = Signal(int, str, object, str)


class MainWindow(NavigationControllerMixin, MainPageBuildersMixin, GenericPackagePageMixin, WorkerEventHandlersMixin, MainWorkflowActionsMixin, ReleaseWorkflowActionsMixin, PrecheckPanelActionsMixin, ExpertProfileActionsMixin, IntegratedToolPagesMixin, QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle(f'{APP_NAME} {self._installed_version()} — Çalışma Alanı')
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
        self._source_logo_selection = None
        self._source_intelligence_current = None
        self._source_intelligence_context = None
        self._profile_inspection_signals = _ProjectInspectionSignals(self)
        # Discovery uses a daemon Python thread, not a lifetime-bound Qt
        # QThread: closing an idle window must never wait for gh/API timeouts.
        self._catalog_loading = False
        self._profile_inspection_signals.catalog_completed.connect(self._catalog_discovery_finished)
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
        from github_application_registry import migrate_saved_profiles
        try:
            if migrate_saved_profiles(registry_path(), self.config):
                from config_persistence import save_preferences
                save_preferences(CONFIG_PATH, self.config)
        except OSError:
            QTimer.singleShot(0, self, lambda: QMessageBox.warning(
                self, 'Ayarlar kaydedilemedi',
                'Uygulama kayıt ayarları diske yazılamadı. Yazma iznini kontrol edin.'))
        self._load_project_choices()
        panel = QWidget()
        self.setCentralWidget(panel)
        layout = QVBoxLayout(panel)
        layout.setContentsMargins(14, 12, 14, 2)
        layout.setSpacing(9)
        heading_row, heading_subrow = initialize_window_heading(self, layout)
        initialize_window_selectors_and_result(self, layout, heading_subrow)
        (source_form, build_form, primary_buttons, runner_buttons,
         github_buttons, setup_row, signing_row, register, generate) = (
            initialize_source_and_tool_controls(self)
        )
        # Kalıcı ana navigasyon. Manuel iş akışı ayrı bir paneldir; otomatik
        # işlem sırasında gizlense bile ana menü ve günlük görünür kalır.
        initialize_navigation_workspace(self, layout, heading_row)
        # Eylemler işlem sırasına göre; her ana aşamanın altında ilişkili araçlar.
        initialize_expert_stage_controls(self, source_form, build_form, runner_buttons,
                                         github_buttons, register, generate, signing_row)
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
        initialize_operation_journal(self, layout)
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
        # Open Home immediately, then reinforce the route after queued startup
        # signals. The visible page and the checked navigation entry must agree.
        self._open_dashboard()
        # Do not overwrite a user/test navigation that happens before the
        # startup event queue drains. Only reinforce Home if it is still shown.
        QTimer.singleShot(0, lambda: self._open_dashboard()
                          if self.stage_stack.currentWidget() is self.dashboard_page else None)
        # Paint saved applications first, then discover newly owned private
        # GitHub repositories without requiring Uygulamalarım -> Yenile.
        QTimer.singleShot(0, self, self._start_catalog_discovery)

    def _open_release_center(self, checked=False):
        panel = self.release_center_panel
        # Repeated clicks on the active sidebar entry must not rebuild every
        # application selector, icon and source preview on the GUI thread.
        already_visible = (self.stage_stack.currentWidget() is panel)
        if already_visible:
            # A nested navigation request (e.g. publish-drafts) must not be
            # redirected to the Release Center landing page.
            requested = getattr(self, '_navigation_requested_route', None)
            if (requested in (None, 'publish-home')
                    and panel.tabs.currentIndex() != panel.home_tab_index):
                panel.show_home()
                self._mark_primary_navigation('release-center', route='publish-home')
            return
        self.result_panel.hide()
        self.work_surface.show()
        self.stage_stack.show()
        self.stage_stack.setCurrentIndex(self.release_center_index)
        self.sidebar.hide()
        self.current_stage_title.hide()  # The page owns its title.
        self.current_stage_hint.hide()
        self._mark_primary_navigation('release-center', route='publish-home')
        self.section_tabs_scroll.hide()
        self._enable_navigation_controls()
        # Do not do expensive selector/icon rebuilding before the first paint.
        # A token prevents a queued refresh from acting after navigation away.
        token = object()
        self._release_center_navigation_token = token

        def show_and_refresh():
            if (getattr(self, '_release_center_navigation_token', None) is not token
                    or self.stage_stack.currentWidget() is not panel):
                return
            try:
                panel.refresh(force=False)
                # The deferred startup refresh must not undo a more specific
                # route selected before the Qt event queue was processed.
                if (getattr(self, '_navigation_current', (None, None))[1]
                        == 'publish-home'):
                    panel.show_home()
            except (ValueError, OSError) as exc:
                QMessageBox.warning(self, 'Yayın Merkezi', str(exc))

        QTimer.singleShot(0, self, show_and_refresh)

    def _open_dashboard(self, checked=False):
        if not hasattr(self, 'dashboard_page'):
            return
        self.result_panel.hide()
        self.work_surface.show()
        self.stage_stack.show()
        self.section_navigation.show()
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
        cached = getattr(self, '_source_icon_cache', {}).get(self._expert_profile_context())
        if cached:
            from expert_source_identity import source_icon_pixmap
            self.automatic_app_icon.setPixmap(source_icon_pixmap(cached, 32, self.devicePixelRatioF()))
        version = self.version.text().strip() if app else ''
        self.automatic_home_status.setText(
            'Kaynak: ' + ('Yerel kaynak' if self.source_mode == 'computer' else 'GitHub')
            + ('  ·  Sürüm: ' + (version or 'Seçilmedi') if app else ''))
        from source_intelligence_summary import shared_evidence_summary
        information = self.current_source_information()
        self.automatic_intelligence_summary.setText(shared_evidence_summary(information))
        from source_intelligence_summary import shared_group_details
        from source_preparation_hints import preparation_hint_text
        from source_preparation_audit import preparation_audit_text
        self.automatic_intelligence_summary.setToolTip(shared_group_details(information) + "\n\n" + preparation_hint_text(information) + "\n\n" + preparation_audit_text(information))
        self._refresh_automatic_local_profile()
        release_card = self.automatic_action_cards.get('Yeni sürüm hazırla')
        if release_card:
            if local_ready and not app and not self._automatic_local_release_app:
                release_card.setProperty('cardTitle', 'Paketi hazırla')
                release_card.setProperty('cardHint', 'Kaynağı doğrula, test et ve Windows Setup oluştur.')
            else:
                release_card.setProperty('cardTitle', 'Hazırla ve yayımla')
                release_card.setProperty('cardHint', 'Son yayın onayınızı bekler.')
            allowed = bool(self._expert_profile_context()[2]) or local_ready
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
            # A finished job keeps ownership of its retained diagnostic log.
            # Delayed read-only source-preview callbacks cannot replace it.
            if (getattr(self, 'operation_log_lines', None)
                    and getattr(self, '_support_result_code', None) is not None):
                self._source_inspection_journal_active = False
        self.log_title.setVisible(True)
        self.detail_log_toggle.hide()
        self.log.setVisible(bool(visible) or (self.usage_mode == 'manual' and not bool(getattr(self, '_current_journal_stages', ()))))
        self.log_filter.setVisible(bool(visible))
        from journal_responsive_metrics import detail_view_height, journal_height
        detail_height = detail_view_height(journal_height(
            len(getattr(self, '_current_journal_stages', ())),
            detail=True, window_height=self.height()))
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
        from journal_responsive_metrics import journal_height
        journal.setFixedHeight(journal_height(
            len(stages), detail=bool(getattr(self, 'log_detail_visible', False)),
            window_height=self.height()))
        if getattr(self, 'log_detail_visible', False):
            from journal_responsive_metrics import detail_view_height
            self.log.setFixedHeight(detail_view_height(journal.height()))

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
        source_journal = bool(getattr(self, '_source_inspection_journal_active', False)
                              and getattr(self, '_source_inspection_events', ()))
        if source_journal and not detail and not stages and not report_open:
            self.log.setPlainText('\n'.join(self._source_inspection_events))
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
        from journal_log_source import select_journal_lines
        lines = select_journal_lines(
            getattr(self, 'operation_log_lines', ()),
            getattr(self, '_source_inspection_events', ()),
            getattr(self, '_source_inspection_journal_active', False))
        if self.usage_mode == 'automatic':
            lines = [*getattr(self, '_automatic_full_log_history', ()), *lines]
        self._set_colored_log(visible_log(lines, view))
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

    def _begin_release_read(self, worker, title, *, cancellable=False):
        if self.thread is not None or getattr(self, '_release_read_worker', None) is not None:
            return False
        self._release_read_worker = worker
        self._journal_cleanup_generation += 1
        self._journal_report_open = self._journal_report_ready = False
        self.log_detail_visible = False
        self._journal_open = True
        self._summary_log_lines.clear()
        self._pending_log_lines.clear()
        self.log.clear()
        self.operation_kind = 'github_source_pr'
        self.operation_description = title
        self._workflow_stage_plan = (title,)
        self._source_inspection_journal_active = False
        self._test_progress_snapshot = None
        self.operation_log_lines = ['[1] ' + title]
        self.cancel_button.setText('İptal Et')
        self.cancel_button.setVisible(cancellable)
        self.cancel_button.setEnabled(cancellable)
        self._refresh_stage_journal()
        self._update_compact_journal()
        return True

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

    def _end_release_read(self, worker, error):
        if worker is not getattr(self, '_release_read_worker', None):
            return
        self._release_read_worker = None
        cancelled = getattr(self, '_cancelled_release_read', None) is worker
        self._cancelled_release_read = None
        message = ('İşlem iptal edildi.' if cancelled else error or 'İşlem tamamlandı.')
        self.operation_log_lines.append(message)
        self._append_detailed_log(message)
        self.cancel_button.hide()
        self._refresh_stage_journal(130 if cancelled else 1 if error else 0)
        self._update_compact_journal()

    def _refresh_stage_journal(self, result=None):
        from journal_presentation import stage_summary_line
        from operation_result_summary import stage_summary
        plan = self._workflow_stage_plan
        # An exited process is not a verified GitHub draft/publication without
        # its matching backend receipt. Do not paint the final stage green.
        effective_result = (1 if result == 0 and getattr(
            self, '_release_journal_verification_failed', False) else result)
        preparation = getattr(self, '_release_preparation_running', None)
        if (result == 0 and preparation and preparation[2] in
                ('universal-draft', 'universal-publish')):
            from automatic_release_journal import verified_universal_stage
            if not verified_universal_stage(
                    self.operation_log_lines, app=preparation[0],
                    version=preparation[1],
                    draft=preparation[2] == 'universal-draft',
                    target=self._release_preparation_context.get('target')):
                effective_result = 1
        stages = stage_summary(self.operation_log_lines, effective_result, plan,
                               preserve_titles=(getattr(self, 'operation_kind', None) in
                               ('universal_release_review', 'github_source_pr')
                               or getattr(self, '_external_sign_journal_active', False)))
        # The final universal-release marker can arrive before the remote receipt.
        # On verified exit, close every real backend stage (including the last
        # one) with the matching GitHub receipt, never with a mere exit code.
        if result == 0 and (preparation or getattr(self, '_release_verified_completion', None)):
            from release_progress_ui import verified_release_completion
            verified = getattr(self, '_release_verified_completion', None)
            if verified is None and preparation and preparation[2] in ('universal-draft', 'universal-publish'):
                verified = verified_release_completion(
                    self.operation_log_lines, app=preparation[0], version=preparation[1],
                    target=self._release_preparation_context.get('target'),
                    draft=preparation[2] == 'universal-draft', stages=plan)
            if verified is not None:
                stages = verified['stages']
        if (self.usage_mode == 'automatic'
                and getattr(self, 'operation_kind', None) != 'github_source_pr'
                and getattr(self, '_automatic_live_ledger', None) is not None):
            from automatic_active_stage_journal import compact_snapshot
            focused = compact_snapshot(
                self._automatic_live_ledger,
                getattr(self, '_automatic_live_route', None),
                key_ready=bool(getattr(self, '_automatic_signing_key_ready', False)),
                source_kind=getattr(self, '_automatic_live_source_kind', None))
            stages = [dict(number=index, title=item['title'], status=item['status'],
                           detail=item['detail'])
                      for index, item in enumerate(focused['rows'], 1)]
            self._automatic_journal_focus = focused
        # Compact automatic journal is deliberately scoped to the CURRENT job.
        # Completed previous sections remain available only in the detailed log.
        waiting = getattr(self, '_automatic_release_journal_waiting', None)
        if (waiting and getattr(self, 'operation_kind', None) != 'github_source_pr'
                and getattr(self, '_automatic_release_journal_preparing', False)
                and not (self.usage_mode == 'automatic' and
                         getattr(self, '_automatic_live_ledger', None) is not None)):
            stages = [{'number': 1, 'title': waiting[0], 'status': waiting[1]}]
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
                       if stage['status'] in ('Çalışıyor', 'İşlem bekleniyor', 'Başarısız', 'Durduruldu')), None)
        if waiting is not None and stages and getattr(self, 'operation_kind', None) != 'github_source_pr':
            active = len(stages) - 1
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
            row.setToolTip(f"{stage['number']}. {title} — {state}" +
                           ((' · ' + stage.get('detail', '')) if stage.get('detail') else ''))
            self._set_journal_stage_percent(row, state, stage['number'])
            row.setProperty('stageStatus', state)
            row.setProperty('idleWarning', bool(getattr(self, '_idle_warning_issued', False) and state == 'Çalışıyor'))
            row.style().unpolish(row)
            row.style().polish(row)
            row.show()
        # Keep the journal viewport exactly the same size in every operation.
        # Additional stages scroll inside it without resizing the outer journal.
        # Fit visible rows within the existing 118px viewport; never enlarge the panel.
        from journal_responsive_metrics import stage_viewport_height
        self.journal_stage_scroll.setFixedHeight(stage_viewport_height(len(stages)))
        if compact:
            # Layout geometry is updated after the event loop finishes drawing.
            # ensureWidgetVisible follows the active row as each stage advances.
            QTimer.singleShot(0, lambda current=active: (
                self.journal_stage_scroll.ensureWidgetVisible(self.journal_stage_rows[current], 0, 4)
                if (self.journal_stage_scroll.isVisible()
                    and current < len(self.journal_stage_rows)) else None))
        from automatic_section_journal import section_for_operation
        section = section_for_operation(
            getattr(self, 'operation_description', ''),
            getattr(self, 'operation_kind', ''),
            getattr(self, '_automatic_stages', None))
        source_pr_job = getattr(self, 'operation_kind', None) == 'github_source_pr'
        heading = ('Kaynak Gönderimi · ' + getattr(self, 'operation_description', '')
                   if source_pr_job else
                   'İşlem Günlüğü · ' + section if self.usage_mode == 'automatic'
                   else 'İş akışı')
        focus = getattr(self, '_automatic_journal_focus', None)
        if self.usage_mode == 'automatic' and focus:
            section = f"{focus['stage_number']}/8 · {focus['stage_title']}"
        active_work = getattr(self, '_active_work_detail', None)
        if result is None and active_work and any(item['status'] == 'Çalışıyor' for item in stages):
            section = section + ' · ' + active_work
        self.journal_stage_heading.setText(
            f'{heading} · {sum(x["status"] == "Tamamlandı" for x in stages)}/{len(stages)} alt işlem'
            if source_pr_job else
            f'ANA AŞAMA · {section} · {sum(x["status"] == "Tamamlandı" for x in stages)}/{len(stages)} alt işlem'
            if self.usage_mode == 'automatic' else
            f'{heading} · {sum(x["status"] == "Tamamlandı" for x in stages)}/{len(stages)} alt aşama')
        self.journal_stage_heading.setVisible(compact and not report_open)
        completed = sum(stage['status'] == 'Tamamlandı' for stage in stages)
        count = len(stages)
        self._summary_log_lines[:] = []
        for stage in stages:
            number = stage['number']
            title = stage['title']
            self._summary_log_lines.append(stage_summary_line(number, title, stage['status']))
        if not self.log_detail_visible and (self.usage_mode != 'automatic' or source_pr_job):
            self.log.setPlainText('\n'.join(self._summary_log_lines))
        self._set_stage_percentage(completed, count, result)
        # Release Center source/PR jobs have their own real worker steps. Do not
        # let the unrelated Expert Mode 8th (GitHub release) footer replace them.
        if getattr(self, 'operation_kind', None) == 'github_source_pr':
            from source_pr_stage_feedback import stage_footer
            self.progress_phase_title.setText(stage_footer(
                stages, outcome=result,
                description=getattr(self, 'operation_description', '')))
            self.progress_phase_title.show()
        # Automatic and Expert Mode share the same 26 fixed substep descriptions.
        # Apply this AFTER overall progress rendering, which can otherwise
        # overwrite the footer with a generic five-stage title.
        self._sync_automatic_substep_footer()
        return True

    def _sync_automatic_substep_footer(self):
        if (getattr(self, 'usage_mode', None) != 'automatic'
                or getattr(self, 'operation_kind', None) == 'github_source_pr'):
            return
        from automatic_active_stage_journal import automatic_footer
        message = automatic_footer(
            getattr(self, '_automatic_live_ledger', None),
            getattr(self, '_automatic_journal_focus', None))
        if message and hasattr(self, 'progress_phase_title'):
            self.progress_phase_title.setText(message)
            self.progress_phase_title.show()

    def _set_journal_stage_percent(self, row, state, number):
        from journal_presentation import stage_percentage_label
        model = getattr(self, '_overall_progress', None)
        measured_stage = (model.stage + 1, model.stage_percent()) if model is not None else getattr(
            self, '_final_stage_percent', (None, None))
        snapshot = getattr(self, '_test_progress_snapshot', None)
        if (model is not None and model.stage == 2 and number == 3
                and isinstance(snapshot, dict) and snapshot.get('total')):
            measured_stage = (3, snapshot['completed'] * 100 // snapshot['total'])
        label = stage_percentage_label(state, number, measured_stage)
        if model is None and state == 'Çalışıyor':
            route = row.property('stageRoute')
            key = row.property('stageKey')
            observed = getattr(self, '_journal_measured_substeps', {}).get((route, key))
            if observed is not None:
                label = f'%{observed}'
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
        snapshot = getattr(self, '_test_progress_snapshot', None)
        if model.stage == 2 and isinstance(snapshot, dict) and snapshot.get('total'):
            done, total = snapshot['completed'], snapshot['total']
            if snapshot.get('unit') == 'tests':
                self.progress_estimate_hint.setText(
                    f'Testler: {snapshot["completed"]}/{snapshot["total"]} · '
                    f'%{snapshot["completed"] * 100 // snapshot["total"]}'
                    + (f' · Dosya {snapshot["files_completed"]}/{snapshot["files_total"]}'
                       if snapshot.get('files_total') is not None else ''))
            else:
                self.progress_estimate_hint.setText(
                    f'Test dosyaları: {snapshot["completed"]}/{snapshot["total"]} · '
                    f'%{snapshot["completed"] * 100 // snapshot["total"]}')
            self.progress_estimate_hint.setToolTip(
                str(snapshot.get('last_test') or snapshot.get('current_file') or '')[:500])
        else:
            self.progress_estimate_hint.setText(
                f'İşlem devam ediyor · ' + (getattr(self, '_build_milestone_label', '') or 'Doğrulanmış derleme adımı bekleniyor')
                if model.stage == 3 else
                f'Tamamlanan aşama: {complete}/5 · İşlem devam ediyor')
        # Show what is actually running; the overall percent remains separately
        # measured and is never inferred from elapsed time or this text.
        active_work = getattr(self, '_active_work_detail', None)
        if active_work and any(stage['status'] == 'Çalışıyor' for stage in stages):
            detail = self.progress_estimate_hint.text()
            self.progress_estimate_hint.setText(active_work + (' · ' + detail if detail else ''))
            self.progress_estimate_hint.setToolTip(active_work)
        self.progress_estimate_hint.setVisible(True)
        self.progress_status.setToolTip('')
        self._sync_automatic_substep_footer()

    def _set_stage_percentage(self, completed, total, result=None):
        """Represent confirmed completed stages, never a speculative compiler percentage."""
        measured = getattr(self, '_measured_progress', None)
        self.progress_status.show()
        if result is None and getattr(self, '_overall_progress', None) is not None:
            self._render_overall_progress()
            return
        if result is None and measured is not None:
            return
        waiting = getattr(self, '_automatic_release_journal_waiting', None)
        continuing = bool(getattr(self, '_automatic_release_journal_prefix', ()))
        self.operation_progress.setRange(0, 100 if result is not None else 0)
        self.operation_progress.setVisible(result is not None)
        percent = (round(100 * completed / total) if continuing and total else
                   100 if result == 0 else getattr(self, '_final_overall_percent', 0))
        self.operation_progress.setValue(percent)
        self.operation_progress.setTextVisible(False)
        self.progress_stage_count.setText(f'{completed}/{total} tamamlandı')
        self.progress_stage_count.setVisible(True)
        waiting_state = waiting[1] if waiting else None
        from automatic_section_journal import section_for_operation
        section = section_for_operation(
            getattr(self, 'operation_description', ''),
            getattr(self, 'operation_kind', ''),
            getattr(self, '_automatic_stages', None))
        self.progress_status.setText(
            'Onay bekleniyor' if waiting_state == 'Bekliyor' and result == 0 else
            'Onay verilmedi' if waiting_state == 'Durduruldu' and result == 0 else
            'Tamamlandı' if result == 0 else
            'Durduruldu' if result == 130 else
            'Tamamlanamadı' if result is not None else
            '')
        self.progress_status.setToolTip('')
        state = ('failed' if result not in (None, 0, 130) else
                 'cancelled' if result == 130 or
                 (result == 0 and waiting_state == 'Durduruldu') else
                 'active' if waiting_state == 'Bekliyor' else
                 'finished' if result == 0 else 'active')
        self.operation_progress.setProperty('progressState', state)
        self.progress_status.setProperty('progressState', state)
        self.progress_status.setProperty('statusBadge', result is not None)
        # Live state is already shown by the stage rows and operation description.
        # Keep this badge for a terminal result only (never a redundant status).
        self.progress_status.setVisible(result is not None)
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
        from automatic_section_journal import section_for_operation
        section = section_for_operation(
            getattr(self, 'operation_description', ''),
            getattr(self, 'operation_kind', ''),
            getattr(self, '_automatic_stages', None))
        self.progress_status.setText(
            'Tamamlandı' if result == 0 else
            'Durduruldu' if result == 130 else
            f'{section} · Başarısız')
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
        # Visiting an Expert page is navigation, not a new operation.
        # Keep the last operation's evidence available through the reveal
        # button, but never fill the journal with unexecuted "Bekliyor" rows.
        if self.thread is None and not getattr(self, '_operation_controls_locked', False):
            self._journal_open = False
            self._update_compact_journal()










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




    def _build_local_binary_patch_exe(self):
        """The same verified, explicitly authorized LOCAL build in every mode."""
        from local_binary_patch_ui import build_local_binary_patch_exe
        return build_local_binary_patch_exe(self)

    def _automatic_build(self):
        pending = getattr(self, '_automatic_stages', None)
        context = self._expert_profile_context()
        from automatic_workflow_state import source_phase_matches
        if source_phase_matches(pending, context):
            # A missing source version must not strand the pending source-bound
            # plan. Only an explicit second click retries preparation; it still
            # goes through the ordinary validation and fresh build/test gates.
            typed = self.automatic_version_input.text().strip()
            if not typed:
                self.statusBar().showMessage(
                    'Kaynak sürümü belirlenemedi. Otomatik Modda hedef sürümü girip '
                    'paketlemeyi yeniden başlatın.', 12000)
                return
            pending['version'] = typed
            self._automatic_source_ready(context)
            return
        self._start_automatic_stages(release=False)

    def _show_automatic_audit(self):
        trail = getattr(self, '_automatic_audit_trail', None)
        if trail is None or not trail.records:
            QMessageBox.information(self, 'Aşama denetimi', 'Bu çalıştırmada kaydedilmiş aşama olayı yok.')
            return
        from automatic_audit_review import show_review
        show_review(self, trail)

    def _start_automatic_stages(self, *, release, target_version='', setup=False, reuse_test=False):
        if self.thread is not None or getattr(self, '_automatic_stages', None):
            return
        # Fail before source access/tests when a requested patch cannot be
        # produced by the current generic Windows backend. Never silently
        # build a full installer for a patch-only request.
        from delivery_mode_policy import saved_mode
        from contract_job_runtime import generic_setup_gate
        from package_customization_panel import _app_id
        requested = saved_mode(self.config, _app_id(self))
        if requested == 'patch_exe':
            # r402: explicit PackPilot plan, not an automatic installer or
            # unsupported generic patch pipeline. The same GUI consent gate
            # serves Automatic, Expert and Publishing modes.
            self._build_local_binary_patch_exe()
            return
        if requested == 'delta':
            from output_paths import configured_output_root
            from package_customization_panel import load
            profile = load(self)
            target = str(target_version or profile.get('version') or '').strip()
            output = configured_output_root()
            if output is None:
                QMessageBox.warning(self, 'Delta çıktı klasörü',
                                    'Önce ortak paket çıktı klasörünü yapılandırın.')
                return
            self._launch_signed_delta_contract(
                app_id=_app_id(self), target_version=target,
                output_dir=str(output), mode='delta')
            return
        try:
            generic_setup_gate(requested)
        except ValueError as exc:
            QMessageBox.warning(self, 'Üretim yöntemi desteklenmiyor', str(exc))
            return
        context = self._expert_profile_context()
        if not context[2]:
            QMessageBox.warning(self, 'Kaynak gerekli', 'Önce bir kaynak seçin.')
            return
        self._automatic_stages = new_automatic_plan(
            context, release=release, target_version=target_version,
            setup=setup, reuse_test=reuse_test,
            remembered_target=getattr(self, '_automatic_target', (None, '')))
        self._remember_automatic_build(self._automatic_stages)
        from automatic_audit_review import AutomaticAuditTrail
        self._automatic_audit_trail = AutomaticAuditTrail()
        self._automatic_audit_trail.start(self.automatic_audit_choice.isChecked())
        self.automatic_audit_review_button.setEnabled(False)
        # The read-only technology discovery is reusable only for this exact
        # source context. The backend still takes a fresh copy and checks its
        # hashes/recipe before tests or building; this is not evidence reuse.
        same_profile = (getattr(self, '_expert_profile_key', None) == context and
                        not getattr(self, '_expert_source_pending', False) and
                        not getattr(self, '_expert_source_error', False) and
                        bool(getattr(self, '_expert_source_detected_profile', None)) and
                        (context[1] != 'github' or
                         bool(getattr(self, '_expert_source_commit', ''))))
        if context[1] == 'computer':
            from source_discovery_fingerprint import local_fingerprint
            fingerprint = local_fingerprint(context[2])
            same_profile = (same_profile and fingerprint is not None and
                            getattr(self, '_automatic_source_fingerprint', None) ==
                            (context, fingerprint))
        if same_profile:
            self._append_detailed_log('Kaynak ve proje ön tanıma sonuçları devralındı; '
                                      'derleme öncesi bütünlük kontrolleri korunuyor.')
            self._automatic_source_ready(context)
        else:
            self._check_expert_source()

    def _check_existing_draft_then_continue(self, version, continuation):
        """Check GitHub away from the UI thread before any new test/build.

        Neither a listing nor a cached match permits publication: the selected
        job is validated again and the normal publish action requests approval.
        """
        app = self.selected_application_id()
        version = (version or '').strip()
        if not app or not version:
            QMessageBox.warning(self, 'Yayın kimliği eksik',
                                'İşleme başlamadan önce uygulama kimliği ve sürümü belirleyin. '
                                'Mevcut yayın kontrolü atlanamaz.')
            return
        if self.thread is not None:
            return
        if getattr(self, '_draft_resume_worker', None) is not None:
            self.statusBar().showMessage('Mevcut GitHub taslağı kontrol ediliyor.')
            return
        from draft_resume_preflight import DraftResumeWorker
        worker = DraftResumeWorker(app, version, ROOT, self)
        self._draft_resume_worker = worker
        original_context = self._expert_profile_context()
        worker.completed.connect(lambda found_app, found_version, releases, candidates, error:
            self._finish_existing_draft_lookup(found_app, found_version, releases,
                                               candidates, error, original_context, continuation))
        worker.finished.connect(lambda: setattr(self, '_draft_resume_worker', None))
        self.statusBar().showMessage(f'{version} için mevcut GitHub taslağı kontrol ediliyor…')
        worker.start()

    def _finish_existing_draft_lookup(self, app, version, releases, candidates, error,
                                     context, continuation):
        if (self.selected_application_id() != app or
                self._expert_profile_context() != context or
                self.version.text().strip() != version):
            self.statusBar().showMessage('Kaynak veya sürüm değişti; taslak kontrolü geçersiz.', 5000)
            return
        if error:
            self._append_detailed_log('Taslak ön kontrolü: ' + error)
            choice = QMessageBox.question(self, 'Taslak kontrolü yapılamadı',
                'GitHub taslakları doğrulanamadı: ' + error +
                '\n\nYeniden derleme akışına devam edilsin mi?',
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No)
            if choice == QMessageBox.StandardButton.Yes:
                continuation()
            return
        published = [item for item in releases if not item.get('draft')]
        if published:
            record = published[0]
            self._append_detailed_log(
                f'Yayın ön kontrolü: {app} {version} zaten yayımlanmış; '
                f'depo={record.get("repository")}; etiket={record.get("tag")}; '
                f'yayın ID={record.get("id")}. Yeni işlem başlatılmadı.')
            QMessageBox.warning(self, 'Bu sürüm zaten yayımlanmış',
                f'{app} · {version} sürümü GitHub üzerinde yayımlanmış.\n'
                f'Depo: {record.get("repository")}\n'
                f'Etiket: {record.get("tag")}\n\n'
                'Aynı sürümü yeniden derleyip yayımlamak yerine farklı bir sürüm '
                'numarası seçin veya Yayın Merkezi’nde mevcut yayını inceleyin.')
            return
        if releases:
            self._append_detailed_log(
                f'Yayın ön kontrolü: {app} {version} için {len(releases)} '
                'GitHub taslağı bulundu. Yerel yayın kanıtı araştırılıyor.')
        else:
            self._append_detailed_log(
                f'Yayın ön kontrolü: {app} {version} için GitHub üzerinde '
                'taslak veya yayımlanmış sürüm bulunamadı.')
        matches = [(record, paths[0]) for record, paths in candidates if len(paths) == 1]
        if len(matches) != 1 or len(candidates) != 1:
            if candidates:
                self._append_detailed_log('Taslak bulundu; güvenilir tekil yerel iş eşleşmesi yok.')
                choice = QMessageBox.question(self, 'Taslak eşleşmesi',
                    'GitHub taslağı mevcut fakat tek bir doğrulanmış yerel yayın '
                    'işi eşleştirilemedi. Yayın Merkezi üzerinden kanıtları '
                    'inceleyebilirsiniz.\n\nNormal test/derleme sürecine geçilsin mi? '
                    'Mevcut GitHub taslağı asla otomatik olarak değiştirilmez.',
                    QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                    QMessageBox.StandardButton.No)
                if choice == QMessageBox.StandardButton.Yes:
                    continuation()
                return
            continuation()
            return
        record, job = matches[0]
        answer = QMessageBox.question(self, 'Mevcut taslaktan devam et',
            f'{app} · {version}\n{record["repository"]} / {record["tag"]}\n\n'
            'Bu sürüm için yerel yayın kanıtı bulunan bir GitHub taslağı var. '
            'Tekrar test ve derleme yapmadan yayın doğrulamasına geçilsin mi? '
            'Yeni yayın öncesinde bütün kanıtlar tekrar kontrol edilir ve '
            'ayrı yayın onayı istenir.\n\n'
            'Hayır seçilirse normal test/derleme akışı başlar.',
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.Yes)
        if answer != QMessageBox.StandardButton.Yes:
            continuation()
            return
        try:
            from managed_job_evidence import require_candidate
            from release_session_bridge import adopt_job
            require_candidate(job, app=app)
            session = adopt_job(self._release_session, job, app)
        except (OSError, ValueError, KeyError, TypeError) as exc:
            QMessageBox.warning(self, 'Taslak kanıtı geçersiz', str(exc))
            return
        self._automatic_stages = None
        self._release_session = session
        if hasattr(self, 'recovery_panel') and hasattr(self.recovery_panel, 'job'):
            self.recovery_panel.job.setText(str(job))
        self._append_detailed_log('Doğrulanmış yerel taslak bulundu: ' + str(job))
        self._publish_release_job()

    def _remember_automatic_build(self, pending):
        saved = saved_automatic_plan(pending)
        self.config['pending_automatic_build'] = saved
        self._save_config()
        self._refresh_pending_build_button()

    def _refresh_pending_build_button(self):
        pending = self.config.get('pending_automatic_build')
        self.automatic_resume_build.setVisible(isinstance(pending, dict))
        if isinstance(pending, dict):
            matches = pending_source_matches(pending, self._expert_profile_context())
            self.automatic_resume_build.setEnabled(matches and self.thread is None)
            self.automatic_resume_build.setToolTip(
                'Doğrulanmış kaynak testleri yeniden kullanılabilir.' if matches
                else 'Devam etmek için bekleyen işin kaynağını yeniden seçin.')

    def _resume_automatic_build(self):
        pending = self.config.get('pending_automatic_build')
        if pending_source_matches(pending, self._expert_profile_context()):
            self._start_automatic_stages(release=bool(pending.get('release')),
                                         target_version=pending.get('version', ''),
                                         setup=bool(pending.get('setup')), reuse_test=True)

    def _automatic_source_ready(self, context):
        pending = getattr(self, '_automatic_stages', None)
        if not source_phase_matches(pending, context):
            return
        if not self._expert_execution_ready():
            # Retain the pending plan so the user can choose the correct
            # component and retry instead of silently losing the job.
            return
        if not self._validate_expert_configuration():
            # Source inspection is not a build receipt. Explain the missing
            # recipe/entry in Automatic Mode without navigating to Expert.
            self.statusBar().showMessage(
                'Otomatik hazırlık eksik: kaynak giriş noktası veya derleme tarifi '
                'doğrulanamadı. Kaynak seçimini gözden geçirip yeniden deneyin.', 12000)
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
        from output_paths import configured_output_root
        global_target = configured_output_root()
        target = str(global_target) if global_target is not None else (settings.get('output') or folder.property('automaticOutputFolder'))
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
            # Never open a blocking dialog from the asynchronous source-inspection
            # callback. A modal prompt can strand the Qt event loop, preventing
            # pytest and the actual user from navigating or cancelling the job.
            # Keep `self._automatic_stages` intact; the user can supply the version
            # on the Automatic Mode page and explicitly retry the build.
            self.statusBar().showMessage(
                'Kaynak sürümü belirlenemedi. Otomatik Modda hedef sürümü girip '
                'paketlemeyi yeniden başlatın.', 12000)
            # Return to the actual Automatic Mode editor without dropping the
            # pending plan; simply displaying a status message on Dashboard
            # would leave the requested version input inaccessible.
            self._set_usage_mode('automatic', persist=False)
            version_field = getattr(self, 'automatic_version_input', None)
            if version_field is not None:
                version_field.setPlaceholderText('Hedef sürüm gerekli (örn. 1.3.25)')
                version_field.setToolTip(
                    'Kaynakta sürüm bulunamadı. Buraya geçerli bir sürüm girip işlemi yeniden başlatın.')
                if version_field.isVisible():
                    version_field.setFocus()
            return
        # The source phase remains pending until all information is available;
        # only then may it advance toward the usual test/build pipeline.
        self.package_customization_prepare_automatic(version, target)
        if not self._expert_package_customization_verified:
            QMessageBox.warning(self, 'Otomatik paket ayarları',
                'Hedef sürüm ve paket ayarları otomatik olarak doğrulanamadı. '
                'Güvenli olmayan varsayımlar yapılmadı; Otomatik Modda kalabilirsiniz.')
            return
        pending['version'] = self.version.text().strip()
        if context[1] == 'computer':
            from source_discovery_fingerprint import local_fingerprint
            digest = local_fingerprint(context[2])
            self._automatic_source_fingerprint = ((context, digest)
                                                  if digest is not None else None)
        self._remember_automatic_build(pending)
        pending['phase'] = 'test'
        self._automatic_stages = pending
        def begin_tests():
            self._automatic_stages = pending
            # Only the user's explicit reuse choice may skip already verified
            # tests; for local sources also compare a fresh bounded tree
            # fingerprint. A remembered path/name alone is never evidence.
            from automatic_workflow_state import can_reuse_verified_test
            current_local_digest = None
            if context[1] == 'computer':
                from source_discovery_fingerprint import local_fingerprint
                current_local_digest = local_fingerprint(context[2])
            if can_reuse_verified_test(
                    pending, context, getattr(self, '_expert_source_commit', ''),
                    getattr(self, '_expert_last_test', None),
                    local_fingerprint_now=current_local_digest,
                    local_fingerprint_verified=getattr(self, '_automatic_source_fingerprint', None)):
                ledger = getattr(self, '_expert_substep_ledger', None)
                if ledger is not None:
                    from workflow_substep_journal import verified_stage_rows
                    try:
                        ledger.set('expert-test', 'run', 'Atlandı', 'Geçerli önceki test kanıtı kullanıldı')
                    except ValueError:
                        pass
                self._append_detailed_log('Test yeniden çalıştırılmadı: aynı kaynak için doğrulanmış test kanıtı kullanıldı.')
                self._continue_automatic_build(pending)
                return
            self._run_expert_action('test')
            if self.thread is None:
                self._automatic_stages = None
        # A source test must not await remote release listings.
        # Draft collision protection stays in the publish workflow.
        begin_tests()

    def _continue_automatic_build(self, pending):
        context = pending['context']
        if not matching_test_evidence(pending, self._expert_profile_context(),
                                      self._expert_source_commit, self._expert_last_test):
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
        # An unanswered / rejected release dialog is never reported as a
        # completed signing or publication stage in the operation journal.
        if self.thread is None and getattr(self, '_automatic_release_journal_waiting', None):
            title, _status = self._automatic_release_journal_waiting
            self._automatic_release_journal_waiting = (title, 'Durduruldu')
            self._refresh_stage_journal(0)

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
        from automatic_release_journal import completed_prefix
        # Only a successfully finished, artifact-bound build reaches here.
        # Preserve the observed build steps; pending steps are not promoted.
        self._automatic_release_journal_prefix = completed_prefix(
            getattr(self, '_current_journal_stages', ()))
        self._automatic_release_journal_preparing = True
        self._automatic_release_journal_waiting = ('Yayın hazırlığı · onay bekleniyor', 'Bekliyor')
        self._refresh_stage_journal(0)
        self._open_release_preparation(automatic=True, automatic_app=app)
        if self.thread is None and getattr(self, '_automatic_release_journal_waiting', None):
            self._automatic_release_journal_waiting = ('Yayın hazırlığı · onay bekleniyor', 'Durduruldu')
            self._refresh_stage_journal(0)

    def _automatic_history(self):
        self._set_usage_mode('automatic')
        self.result_panel.setVisible(False)
        self._open_history_page(automatic=True)

    def _history_back(self):
        self._automatic_history_return = False
        self._open_dashboard()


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
        self._load_saved_release_repository()
        self._refresh_settings_release_repositories()
        self._refresh_settings_build_output()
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

    def _load_saved_release_repository(self):
        from release_center_profiles import configured_mapping
        path = Path.home() / '.package-pilotage' / 'release-center.json'
        try:
            data = configured_mapping(path)
            repository = data['default_public_repository']
            repo_id = data.get('default_repository_id')
            self.settings_release_repository_id.setText(
                f'Kayıtlı: {repository} | GitHub ID: {repo_id if repo_id is not None else "Henüz doğrulanmadı"}')
            self.settings_release_message.setText(
                'Kayıtlı yayın hedefi: ' + repository +
                (' · Kimlikle doğrulanacak' if repo_id else ' · Kimliği kaydetmek için listeden seçin'))
        except (ValueError, OSError) as exc:
            self.settings_release_message.setText('Yayın deposu yapılandırması hatalı: ' + str(exc))

    def _selected_release_repository_changed(self, _index=None):
        if not hasattr(self, 'settings_release_repository_id'):
            return
        repo_id = self.settings_release_repository.currentData()
        self.settings_release_repository_id.setText(
            f'GitHub ID: {repo_id}' if type(repo_id) is int else 'GitHub ID: Depo seçilmedi')

    def _refresh_settings_release_repositories(self):
        if getattr(self, '_settings_release_worker', None) is not None:
            return
        self.settings_release_refresh.setEnabled(False)
        self.settings_release_save.setEnabled(False)
        self.settings_release_message.setText('Bağlı GitHub hesabının depoları okunuyor…')
        worker = ReleaseRepositoryListWorker(self)
        self._settings_release_worker = worker
        worker.completed.connect(self._settings_release_repositories_loaded)
        worker.finished.connect(self._settings_release_repository_finished)
        worker.start()

    def _settings_release_repository_finished(self):
        self._settings_release_worker = None
        self.settings_release_refresh.setEnabled(True)
        self.settings_release_save.setEnabled(True)

    def _settings_release_repositories_loaded(self, records, error):
        if error:
            self.settings_release_message.setText('Depolar alınamadı: ' + error)
            return
        from release_center_profiles import configured_mapping
        try:
            saved = configured_mapping(Path.home() / '.package-pilotage' / 'release-center.json')
        except (ValueError, OSError):
            saved = {}
        old_id = saved.get('default_repository_id')
        old_name = saved.get('default_public_repository', '')
        self._settings_release_catalog = {}
        combo = self.settings_release_repository
        combo.blockSignals(True)
        combo.clear()
        combo.addItem('Yayın deposu seçin…', None)
        for record in records:
            repo_id = record.get('repository_id')
            if type(repo_id) is not int or repo_id <= 0:
                continue
            label = record['repository']
            privacy = ' · Özel (yayın için kullanılamaz)' if record.get('private') else ''
            combo.addItem(f'{label} · ID {repo_id}{privacy}', repo_id)
            self._settings_release_catalog[repo_id] = record
        index = combo.findData(old_id) if old_id else next(
            (i for i in range(1, combo.count()) if
             self._settings_release_catalog[combo.itemData(i)]['repository'].casefold() == old_name.casefold()), 0)
        combo.setCurrentIndex(index if index >= 0 else 0)
        combo.blockSignals(False)
        self._selected_release_repository_changed()
        self.settings_release_message.setText(
            f'{len(self._settings_release_catalog)} erişilebilir depo listelendi. '
            'Seçimi değiştirmek için Kaydet düğmesine basın.')

    def _save_settings_release_repository(self):
        if self.thread is not None:
            QMessageBox.warning(self, 'Yayın hedefi', 'Devam eden işlem bitmeden yayın deposu değiştirilemez.')
            return
        repo_id = self.settings_release_repository.currentData()
        record = getattr(self, '_settings_release_catalog', {}).get(repo_id)
        if not record or type(repo_id) is not int or record.get('private'):
            QMessageBox.warning(self, 'Yayın hedefi', 'GitHub listesinden herkese açık bir depo seçin.')
            return
        from release_center_profiles import save_mapping
        from release_repository_identity import resolve_id
        path = Path.home() / '.package-pilotage' / 'release-center.json'
        try:
            verified = resolve_id(repo_id)
            if verified['private'] or verified['repository'].casefold() != record['repository'].casefold():
                raise ValueError('Seçilen depo değişmiş veya özel hale gelmiş; listeyi yenileyin')
            save_mapping(path, default=verified['repository'], default_repository_id=repo_id)
        except (ValueError, OSError) as exc:
            QMessageBox.warning(self, 'Yayın deposu kaydedilemedi', str(exc))
            return
        self.settings_release_message.setText(
            f"Kaydedildi: {record['repository']} (GitHub ID: {repo_id}). "
            'Sonraki yayın hedefi iş başında yeniden doğrulanacak.')
        if hasattr(self, 'release_center_panel'):
            self.release_center_panel.refresh()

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
        # The registered-applications page is not an Expert stage. Its index
        # shifted when the eight-stage Expert workflow gained configuration.
        # Navigate by widget identity, never by a stale stage number.
        target = self.stage_stack.indexOf(self.recovery_panel)
        if target < 0:
            raise RuntimeError('Uygulamalarım sayfası ana gezintiye eklenmemiş.')
        current = self.stage_stack.currentIndex()
        if current != target:
            self._return_stage = current
        self.recovery_panel.tabs.setCurrentIndex(0)
        self.recovery_panel.refresh()
        self.result_panel.hide()
        self.work_surface.show()
        self.stage_stack.show()
        self._select_stage(target)
        self.current_stage_title.hide()
        self.current_stage_hint.hide()

    def _close_recovery(self):
        self._open_dashboard()

    def saved_profile_ids(self):
        """Compatibility accessor: legacy defaults do not create applications."""
        from project_registry import load
        return {p['id'] for p in load(registry_path()) if p['enabled']}

    def set_saved_profile(self, app, enabled):
        """Only persisted user records can be enabled; no static app activation."""
        from project_registry import load, save_project
        path = registry_path()
        record = next((p for p in load(path) if p['id'] == app), None)
        if record is None:
            return
        save_project(path, {**record, 'enabled': enabled}, replace=True)

    def _start_catalog_discovery(self):
        """Refresh the shared catalog off the GUI thread, at most once per run."""
        if self._catalog_loading or self._inspection_shutting_down.is_set():
            return
        self._catalog_loading = True
        signal_ref = weakref.ref(self._profile_inspection_signals)
        stop = self._inspection_shutting_down

        def query():
            try:
                from github_project_catalog import available_repositories
                # Independent of the Qt close protocol; a slow gh command must
                # never hold the window open. Keep a finite request deadline.
                rows, error = available_repositories(timeout=12, inspect_extensions=True), ''
            except (ValueError, OSError, subprocess.SubprocessError) as exc:
                rows, error = [], str(exc)
            except Exception:
                rows, error = [], 'GitHub depo keşfi başarısız oldu.'
            if stop.is_set():
                return
            signals = signal_ref()
            if signals is not None:
                try:
                    signals.catalog_completed.emit(rows, error)
                except RuntimeError:
                    pass  # QObject was destroyed during shutdown.

        threading.Thread(target=query, name='packpilot-catalog-discovery',
                         daemon=True).start()

    @Slot(object, str)
    def _catalog_discovery_finished(self, rows, error):
        """Apply trusted catalog discovery only on Qt's GUI thread."""
        self._catalog_loading = False
        from catalog_refresh_policy import should_apply_discovery, changed_project_catalog
        if not should_apply_discovery(error=error,
                                      shutting_down=self._inspection_shutting_down.is_set()):
            if error and hasattr(self, 'recovery_panel'):
                self.recovery_panel.project_count.setToolTip(
                    'GitHub eşitlemesi yapılamadı. Kayıtlı uygulamalar korundu. '
                    'Uygulamalarım üzerinden yeniden deneyebilirsiniz.')
            return
        if not isinstance(rows, list):
            return
        from github_application_registry import sync_discovered
        from project_registry import load
        try:
            previous = load(registry_path())
            sync_discovered(registry_path(), rows)
            current = load(registry_path())
            if changed_project_catalog(previous, current):
                self.recovery_panel.refresh()
                # Canonical app model is shared by automatic and expert modes.
                self.recovery_panel._sync_host_projects()
                self.release_center_panel._navigation_cache_ready = False
                self._refresh_automatic_home()
        except (ValueError, OSError) as exc:
            if hasattr(self, 'recovery_panel'):
                self.recovery_panel.project_count.setToolTip(
                    'GitHub uygulama eşitlemesi tamamlanamadı: ' + str(exc))

    def _load_project_choices(self):
        global CATEGORIES, APPLICATIONS, REPOSITORIES, KINDS
        from project_registry import load
        from registered_project_sync import project_display, cached_logo
        # Mutate shared registries in place: many feature modules imported
        # these mapping objects before the window was initialized.
        CATEGORIES.clear()
        CATEGORIES.update({'Chrome / Edge Eklentileri': {}, 'Windows Uygulamaları': {}})
        APPLICATIONS.clear()
        REPOSITORIES.clear()
        KINDS = {}
        self.project_meta = {}
        self.registered_projects = {}
        for p in load(registry_path()):
            if not p['enabled']:
                continue
            category = 'Chrome / Edge Eklentileri' if p['kind'] == 'extension' else 'Windows Uygulamaları'
            visible = project_display(p)['name']
            # One visible caption per registered ID; do not overwrite another
            # project's mapping when two projects share the same display name.
            if visible in APPLICATIONS and APPLICATIONS[visible] != p['id']:
                visible = f"{visible} ({p['id']})"
            CATEGORIES[category][visible] = p['id']
            APPLICATIONS[visible] = p['id']
            KINDS[p['id']] = 'Chrome/Edge / kayıtlı proje' if p['kind'] == 'extension' else 'Windows / kayıtlı proje'
            if p['source_type'] == 'github':
                REPOSITORIES[p['id']] = p['repository']
            self.registered_projects[p['id']] = p
            self.project_meta[p['id']] = {**project_display(p), 'name': visible, 'logo': cached_logo(p)}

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
                # Synchronize emission with closeEvent setting shutdown.
                # No Qt signals may be emitted after the close gate commits.
                with threads_lock:
                    if not shutdown.is_set():
                        signals = signals_ref()
                        if signals is not None:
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
        if not hasattr(self, 'expert_profile_inputs'):
            self._request_local_version_hint(str(entrypoint), app)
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
        from journal_log_source import select_journal_lines
        complete_log = select_journal_lines(
            getattr(self, 'operation_log_lines', ()),
            getattr(self, '_source_inspection_events', ()),
            getattr(self, '_source_inspection_journal_active', False))
        if self.usage_mode == 'automatic':
            complete_log = [*getattr(self, '_automatic_full_log_history', ()), *complete_log]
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
            signature = (columns, tuple(buttons))
            if getattr(grid, '_packpilot_action_geometry', None) == signature:
                continue
            grid._packpilot_action_geometry = signature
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
            if primary.parentWidget().minimumHeight() != 44:
                primary.parentWidget().setMinimumHeight(44)
            if primary.parentWidget().maximumHeight() != 16777215:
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
        if getattr(self, 'test_center_overview_page', None) is not None:
            from test_center_workspace import reflow_test_center_cards
            reflow_test_center_cards(self)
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
        if getattr(self, '_source_category', category) != category:
            self._expert_direct_repository = ''
            self._local_source_entries.pop(None, None)
            self._local_source_folders.pop(None, None)
        self._source_category = category
        self.app_choice_label.setText('Eklenti' if category == 'Chrome / Edge Eklentileri' else 'Uygulama')
        selectors = [self.app_choice]
        for name in ('expert_app_selection', 'automatic_app_selection'):
            selector = getattr(self, name, None)
            if selector is not None:
                selectors.append(selector)
        blocked = [selector.blockSignals(True) for selector in selectors]
        try:
            self.app_choice.clear()
            self.app_choice.addItem('Eklenti seç...' if category == 'Chrome / Edge Eklentileri' else 'Uygulama seç...')
            self.app_choice.setIconSize(QSize(18, 18))
            default_kind = 'extension' if category == 'Chrome / Edge Eklentileri' else 'windows'
            for project_name, project_id in CATEGORIES.get(category, {}).items():
                meta = self.project_meta.get(project_id, {'kind': default_kind, 'logo': None})
                icon = make_app_icon(project_name, project_id, kind=meta.get('kind', default_kind), logo_path=meta.get('logo'))
                self.app_choice.addItem(icon, project_name)
            for selector in selectors:
                selector.setCurrentIndex(0)
        finally:
            for selector, previous in zip(selectors, blocked):
                selector.blockSignals(previous)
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
        self._expert_direct_repository = ''
        # Registered applications carry their own source; never infer it from
        # the fixed built-in catalog. Switching applications selects the
        # registered source once, without overwriting later manual mode edits.
        from registered_project_sync import project_source
        registered = getattr(self, 'registered_projects', {}).get(app)
        if registered:
            registered_mode, registered_source = project_source(registered)
            if registered_mode:
                self.source_mode = registered_mode
                if registered_mode == 'computer':
                    self._local_source_folders[app] = registered_source
                    self._local_source_entries.pop(app, None)
        if hasattr(self, 'release_center_panel'):
            self.release_center_panel.sync_application(app)
        self.source.setText((registered_source if registered and registered_mode == 'github'
                             else REPOSITORIES.get(app, '')))
        self.version.clear()
        if app == SELF_APP:
            self._local_source_folders.setdefault(app, str(ROOT))
            self._local_source_entries.setdefault(app, str(ROOT / 'main.py'))
            if self.source_mode == 'computer':
                self._set_local_self_version(Path(self._local_source_folders[app]))
        self._refresh_publisher_profile()
        self._refresh_output()
        # Registered projects use the shared source-detected candidate pipeline.
        # The retired built-in whitelist must not disable their packaging UI.
        supported = APPLICATIONS[name] in self.registered_projects
        self.go.setEnabled(bool(self._expert_profile_context()[2]))
        self.automate.setEnabled(True)
        self.source_check_button.setEnabled(True)
        self.playlist_review.setChecked(False)
        self.playlist_review.setVisible(APPLICATIONS[name] == 'playlist-studio')
        self.package.setChecked(False)
        self.package.setEnabled(supported)
        self.install_path_hint.setVisible(self.registered_projects.get(APPLICATIONS[name], {}).get('kind') == 'windows')
        self._refresh_signing_status()
        self.bridge_sign_button.setEnabled(APPLICATIONS[name] == 'mizansen')
        self.bridge_sign_button.setToolTip('Doğrulanmış eski güven anahtarı: Mizansen' if APPLICATIONS[name] == 'mizansen' else 'Bu projede eski anahtar geçiş politikası tanımlanmamış; güvenli imza kapalı')
        self._update_category_workflow()
        self._refresh_prechecks()
        self.capability.setText('Teknolojiye uygun derleme aracı ve ortak teslim doğrulamaları kullanılır. Bu işlem yayın yapmaz.' if supported else
            f'{KINDS[APPLICATIONS[name]]} — Ön kontrol kullanılabilir; test/EXE üretimi henüz doğrulanmadı.')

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

    def _begin_external_sign_preflight(self):
        """Start one visible journal before opening the first blocking dialog.

        A preflight stage is evidence of a GUI check only; the subprocess must
        independently recheck the selected file/key before it can sign.
        """
        from external_signing_journal import EXTERNAL_SIGN_STAGES
        self._journal_cleanup_generation += 1
        self._external_sign_preflight_history = []
        self._external_sign_journal_active = True
        self._journal_open = True
        self._journal_report_open = False
        self._journal_report_ready = False
        self.log_detail_visible = False
        self._source_inspection_journal_active = False
        self._workflow_stage_plan = EXTERNAL_SIGN_STAGES
        self.operation_kind = 'local_sign'
        self.operation_description = 'Dış paket: dosya seçimi ve yerel imzalama'
        self.operation_log_lines = []
        self._summary_log_lines.clear()
        self._pending_log_lines.clear()
        self._active_work_detail = None
        self._overall_progress = None
        self._final_stage_percent = (None, None)
        self.progress_phase_title.setText('Dış paket dosyası seçiliyor')
        self.progress_phase_title.show()
        self._external_sign_preflight_step(1, 'İmzalanacak EXE/ZIP dosyası bekleniyor')

    def _external_sign_preflight_step(self, number, description):
        """Advance the same chronological journal through a *verified* GUI step."""
        from external_signing_journal import stage_message
        event = stage_message(number)
        self.operation_log_lines.append(event)
        self._external_sign_preflight_history.append(event)
        self.progress_phase_title.setText(description)
        self.progress_phase_title.show()
        self._refresh_stage_journal()
        self._update_compact_journal()

    def _finish_external_sign_preflight(self, *, failed=False):
        """Leave the unfinished step visible; never turn cancellation green."""
        self._external_sign_preflight_history = []
        message = ('Dış paket imzalama ön kontrolü başarısız.' if failed
                   else 'Dış paket imzalama kullanıcı tarafından iptal edildi.')
        self.operation_log_lines.append(message)
        self.progress_phase_title.setText(message)
        self._refresh_stage_journal(1 if failed else 130)
        self._update_compact_journal()

    def _sign_external_package(self):
        """Sign a user-supplied file without manufacturing build/release evidence."""
        if self.thread is not None:
            QMessageBox.information(self, 'İşlem devam ediyor',
                                    'Devam eden işlem tamamlandıktan sonra paket seçebilirsiniz.')
            return
        self._begin_external_sign_preflight()
        launched = False
        failed = False
        try:
            self._external_sign_package_dialogs()
            launched = self.thread is not None
        except _ExternalSignCancelled:
            pass
        except _ExternalSignPreflightFailed:
            failed = True
        finally:
            if not launched:
                self._finish_external_sign_preflight(failed=failed)

    def _external_sign_package_dialogs(self):
        """Modal checks update the journal as each user action is completed."""
        from external_local_signing import (inspect_external_artifact,
                                            external_signing_identity, suggest_external_identity, ExternalArtifactError)
        from signing_dialog_default_folder import preferred_signing_folder
        chosen, _ = QFileDialog.getOpenFileName(
            self, 'Dışarıdan imzalanacak Windows paketini seç', preferred_signing_folder(self),
            'Windows paketleri (*.exe *.zip)')
        if not chosen:
            raise _ExternalSignCancelled()
        try:
            artifact, digest = inspect_external_artifact(chosen)
        except (ExternalArtifactError, OSError, ValueError) as exc:
            QMessageBox.warning(self, 'Paket seçilemedi', str(exc))
            raise _ExternalSignPreflightFailed()
        self._external_sign_preflight_step(2, 'Uygulama kimliği bekleniyor')
        name, accepted = QInputDialog.getText(
            self, 'Paket kimliği', 'Bu dosyayı hangi uygulama kimliğiyle imzalayalım?\n'
            'Küçük harf, rakam, - veya _ kullanın. Bu işlem uygulamayı yayıma kaydetmez:',
            QLineEdit.EchoMode.Normal, suggest_external_identity(artifact))
        if not accepted:
            raise _ExternalSignCancelled()
        try:
            app = external_signing_identity(name)
            record = key_status(SIGNING_SETTINGS, app)
        except (ExternalArtifactError, SigningError, OSError) as exc:
            QMessageBox.warning(self, 'İmza kimliği geçersiz', str(exc))
            raise _ExternalSignPreflightFailed()
        self._external_sign_preflight_step(3, 'Ed25519 anahtarı kontrol ediliyor')
        if record is None:
            action, accepted = QInputDialog.getItem(
                self, 'İmza anahtarı',
                'Bu dış uygulama için kayıtlı Ed25519 anahtarı yok. Seçenek:',
                ['Yeni uygulama anahtarı oluştur', 'Var olan Ed25519 anahtarını içe aktar'], 0, False)
            if not accepted:
                raise _ExternalSignCancelled()
            if action.startswith('Var olan'):
                key_file, _ = QFileDialog.getOpenFileName(
                    self, 'Ed25519 özel anahtarını seç', str(Path.home()),
                    'Anahtar (*.pem *.key);;Tüm dosyalar (*)')
                if not key_file:
                    raise _ExternalSignCancelled()
                try:
                    info = inspect_key(key_file)
                except (SigningError, OSError) as exc:
                    QMessageBox.warning(self, 'Anahtar okunamadı', str(exc))
                    raise _ExternalSignPreflightFailed()
                question = ('Bu anahtarı yalnızca ' + app + ' için kullanmak üzere tanıtıyorsunuz.\n'
                            'Parmak izi: ' + info['fingerprint'] + '\n'
                            'Bağımsız olarak doğruladıysanız onaylayın.\n'
                            'Özel anahtar dosyası bu konumda kalacak. Devam edilsin mi?')
                if QMessageBox.question(self, 'Anahtar içe aktarma onayı', question,
                    QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                    QMessageBox.StandardButton.No) != QMessageBox.StandardButton.Yes:
                    raise _ExternalSignCancelled()
                try:
                    record = enroll_key(SIGNING_SETTINGS, app, key_file, info['fingerprint'])
                except (SigningError, OSError) as exc:
                    QMessageBox.warning(self, 'Anahtar kaydedilemedi', str(exc))
                    raise _ExternalSignPreflightFailed()
            else:
                if QMessageBox.question(
                    self, 'Yeni anahtar oluşturma onayı',
                    'Yalnızca bu uygulama için yeni Ed25519 anahtarı oluşturulacak.\n'
                    'Windows Authenticode imzası değildir. Anahtarı yedeklemelisiniz.\n'
                    'Mevcut güncelleyiciler bu anahtara otomatik güvenmeyecek. Devam edilsin mi?',
                    QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                    QMessageBox.StandardButton.No) != QMessageBox.StandardButton.Yes:
                    raise _ExternalSignCancelled()
                try:
                    record, _ = provision_missing_key(SIGNING_SETTINGS, app)
                except (SigningError, OSError) as exc:
                    QMessageBox.warning(self, 'Anahtar oluşturulamadı', str(exc))
                    raise _ExternalSignPreflightFailed()
        elif QMessageBox.question(
            self, 'Kayıtlı anahtar kullanılacak',
            app + ' kimliğine ait kayıtlı Ed25519 anahtarı kullanılacak.\n'
            'Parmak izi: ' + str(record['fingerprint']) + '\nDevam edilsin mi?',
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No) != QMessageBox.StandardButton.Yes:
            raise _ExternalSignCancelled()
        # These checks are repeated by the worker; modal-time evidence cannot
        # replace the worker's authoritative signature verification.
        try:
            current_artifact, current_digest = inspect_external_artifact(artifact)
            current_key = key_status(SIGNING_SETTINGS, app)
            if (current_artifact != artifact or current_digest != digest
                    or current_key is None or
                    current_key['fingerprint'] != record['fingerprint']):
                raise ExternalArtifactError('Dosya veya imza anahtarı ön kontrolden sonra değişti')
        except (ExternalArtifactError, SigningError, OSError, KeyError) as exc:
            QMessageBox.warning(self, 'İmzalama ön kontrolü başarısız', str(exc))
            raise _ExternalSignPreflightFailed()
        self._external_sign_preflight_step(4, 'Paket SHA-256 özeti kontrol edildi; imzalama onayı hazırlanıyor')
        self._external_sign_preflight_step(5, 'Kullanıcı imzalama onayı bekleniyor')
        if QMessageBox.question(
            self, 'Dış paket: yerel imzalama',
            f'Dosya: {artifact.name}\nSHA-256: {digest}\n\n'
            'Bu dosyanın PackPilot testleri, derleme kaydı, kaynağı ve yayın izni doğrulanmadı.\n'
            'Yalnızca yerel ayrık Ed25519 imzası (.sig) oluşturulacak.\n'
            'GitHub yayını veya Windows Authenticode imzası YAPILMAYACAK. Onaylıyor musunuz?',
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No) != QMessageBox.StandardButton.Yes:
            raise _ExternalSignCancelled()
        self.progress_phase_title.setText('Yerel Ed25519 imzası oluşturuluyor')
        self._expert_external_signed = None
        self._expert_local_sign_pending = {
            'external': True, 'artifact': str(artifact), 'sha256': digest,
            'app': app, 'config': str(SIGNING_SETTINGS)}
        from external_signing_journal import EXTERNAL_SIGN_STAGES
        self._launch([sys.executable, str(ROOT / 'signing_cli.py'), '--config', str(SIGNING_SETTINGS),
                      '--app', app, '--artifact', str(artifact), '--expected-sha256', digest,
                      '--external-journal', '--external-preflight-ui'],
                     'Dış paketin yalnızca yerel Ed25519 imzalanması',
                     workflow_stages=EXTERNAL_SIGN_STAGES, release_app=app)

    def _sign_package(self, method='current'):
        # The three visible Expert Mode actions call one verified signing
        # pipeline with an explicit method; no modal method picker is needed.
        if self.thread is not None:
            return
        if method not in ('current', 'previous', 'external'):
            raise ValueError('Bilinmeyen paket imzalama yöntemi')
        if method == 'external':
            return self._sign_external_package()
        force_recovery = method == 'previous'
        # Verify the exact build BEFORE asking to create an Ed25519 key. An
        # unavailable build must result in a clear warning, never a silent click
        # or unnecessary key provisioning.
        recovered = False
        try:
            from expert_verified_signing import verified_current_build
            if force_recovery:
                raise ValueError('Önceki PackPilot paketini dosyadan seçeceksiniz.')
            artifact, receipt, context = verified_current_build(self)
        except (ValueError, OSError, KeyError) as exc:
            # Previous runs and UI refreshes can discard in-memory build state.
            # Recover ONLY from the user-selected artifact and its own receipt.
            if QMessageBox.question(
                self, 'Önceki derlemeye devam et',
                'Bu oturumda etkin derleme kaydı bulunamadı:\n' + str(exc) +
                '\n\nÖnceden oluşturduğunuz EXE/ZIP dosyasını ve yanındaki'
                ' derleme makbuzunu yeniden doğrulayarak imzalamaya devam edebilirsiniz.'
                '\nMevcut paket değiştirilmeyecek veya yeniden derlenmeyecek.'
                '\n\nMevcut paketi seçmek ister misiniz?',
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.Yes) != QMessageBox.StandardButton.Yes:
                return
            from signing_dialog_default_folder import preferred_signing_folder
            chosen, _ = QFileDialog.getOpenFileName(
                self, 'Önceki doğrulanmış paketi seç', preferred_signing_folder(self),
                'Windows paketleri (*.exe *.zip)')
            if not chosen:
                return
            try:
                from expert_verified_signing import verified_recovery_build
                artifact, receipt, context, recovered_result = verified_recovery_build(
                    self, chosen, allow_unselected=True)
            except (ValueError, OSError, KeyError, TypeError) as recovery_error:
                QMessageBox.warning(self, 'Paket kurtarılamadı', str(recovery_error))
                return
            if QMessageBox.question(
                self, 'Mevcut paketten imzalamaya devam',
                f'Paket: {artifact.name}\nSürüm: {receipt["version"]}\n'
                f'SHA-256: {receipt["sha256"]}\n\n'
                'Paket ve derleme makbuzu doğrulandı. Bu işlem testleri yeniden'
                ' çalıştırmaz ve yayın izni vermez.\n'
                'Eski derlemeyi yeniden oluşturmadan yerel imzalamaya devam edilsin mi?',
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No) != QMessageBox.StandardButton.Yes:
                return
            recovered = True
            app = recovered_result['recovery_app']
            # Display the verified selection only after the operator accepts it.
            # The receipt is proof of build integrity, not of release authority.
            known_name = next((name for name, key in APPLICATIONS.items() if key == app), None)
            if known_name is None:
                QMessageBox.warning(self, 'Kayıtlı uygulama gerekli',
                                    'Derlemenin uygulama kaydı artık mevcut değil.')
                return
            if self.app_choice.currentText() != known_name:
                self.category_choice.setCurrentText('Windows Uygulamaları')
                self.app_choice.setCurrentText(known_name)
            self.version.setText(receipt['version'])
            context = self._expert_profile_context()
        else:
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
        chosen = str(artifact)
        if QMessageBox.question(self, 'Yerel paket imzalama',
            f'{Path(chosen).name} dosyası kayıtlı Ed25519 anahtarıyla imzalanacak.\n'
            'Bu işlem Windows Authenticode imzası veya GitHub yayını değildir. Devam edilsin mi?',
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No) != QMessageBox.StandardButton.Yes:
            return
        self._expert_local_sign_pending = {
            'context': context, 'artifact': chosen, 'sha256': receipt['sha256'],
            'app': app, 'config': str(SIGNING_SETTINGS), 'recovered': recovered,
            'detached': recovered, 'version': receipt['version']}
        self._launch([sys.executable, str(ROOT / 'signing_cli.py'), '--config', str(SIGNING_SETTINGS), '--app', app,
                      '--artifact', chosen, '--expected-sha256', receipt['sha256']],
                     'Doğrulanmış derleme çıktısının yerel Ed25519 imzası')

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

    def _refresh_settings_build_output(self):
        from output_paths import configured_output_root, desktop_path
        try:
            selected = configured_output_root()
            self.settings_build_output.setText(str(selected or (desktop_path() / 'Package-Pilotage-Ciktilar')))
            self.settings_build_output_status.setText('Kaydedilmiş ortak hedef' if selected else 'Henüz özel hedef kaydedilmedi; masaüstü varsayılanı kullanılıyor.')
        except ValueError as exc:
            self.settings_build_output.setText('')
            self.settings_build_output_status.setText(str(exc))

    def _choose_settings_build_output(self):
        from output_paths import desktop_path
        initial = self.settings_build_output.text().strip()
        if not Path(initial).is_dir():
            initial = str(desktop_path())
        selected = QFileDialog.getExistingDirectory(self, 'Ortak derleme çıktı klasörünü seç', initial)
        if selected:
            self.settings_build_output.setText(selected)
            self.settings_build_output_status.setText('Seçildi; kullanmak için Çıktı hedefini kaydet.')

    def _create_settings_build_output(self):
        # Ask for the name first so this button cannot look like another
        # "select existing folder" action. Persisting is explicitly separate.
        from output_paths import desktop_path, create_output_directory
        name, accepted = QInputDialog.getText(
            self, 'Yeni derleme çıktı klasörü', 'Oluşturulacak yeni klasörün adı:',
            text='Package-Pilotage-Ciktilar-Yeni')
        if not accepted:
            self.settings_build_output_status.setText('Yeni klasör oluşturma iptal edildi.')
            return
        name = name.strip()
        if not name:
            QMessageBox.warning(self, 'Klasör adı gerekli', 'Yeni klasöre bir ad verin.')
            return
        initial = str(desktop_path())
        current = Path(self.settings_build_output.text().strip())
        if current.parent.is_dir():
            initial = str(current.parent)
        parent = QFileDialog.getExistingDirectory(
            self, 'Yeni klasörün oluşturulacağı üst klasörü seç', initial)
        if not parent:
            self.settings_build_output_status.setText('Yeni klasör oluşturma iptal edildi.')
            return
        try:
            target = create_output_directory(parent, name)
        except (OSError, ValueError) as exc:
            QMessageBox.warning(self, 'Klasör oluşturulamadı', str(exc))
            return
        self.settings_build_output.setText(str(target))
        self.settings_build_output_status.setText(
            'Yeni klasör oluşturuldu ve seçildi. Kullanmak için Hedefi kaydet düğmesine basın.')
        QMessageBox.information(
            self, 'Yeni klasör oluşturuldu',
            f'Klasör başarıyla oluşturuldu:\n{target}\n\n'
            'Yeni derlemelerde kullanmak için Hedefi kaydet düğmesine basın.')

    def _save_settings_build_output(self):
        if self.thread is not None:
            QMessageBox.warning(self, 'İşlem sürüyor', 'Çıktı hedefini devam eden işlem tamamlandıktan sonra değiştirin.')
            return
        from output_paths import save_output_root
        try:
            target = save_output_root(self.settings_build_output.text())
        except (OSError, ValueError) as exc:
            QMessageBox.warning(self, 'Çıktı hedefi kaydedilemedi', str(exc))
            return
        self.settings_build_output_status.setText('Tüm yeni derlemelerin hedefi: ' + str(target))
        self._refresh_output()
        if hasattr(self, 'expert_package_output_folder'):
            self.expert_package_output_folder.setText(str(target))
            self.expert_package_output_folder.setProperty('automaticOutputFolder', str(target))
            self.expert_package_output_folder.setReadOnly(True)
        if hasattr(self, 'package_customization_fields'):
            fields = self.package_customization_fields
            if 'output' in fields:
                fields['output'].setReadOnly(True)
        if hasattr(self, 'package_customization_refresh'):
            self.package_customization_refresh()

    def _output_destination(self, app):
        return output_location(app, self.config.get('output_dirs', {}).get(app))

    def _refresh_output(self):
        if self.app_choice.currentText() in APPLICATIONS:
            self.output_path.setText(str(self._output_destination(APPLICATIONS[self.app_choice.currentText()])))

    def _choose_output(self):
        from output_paths import configured_output_root
        if configured_output_root() is not None:
            QMessageBox.information(self, 'Ortak çıktı hedefi',
                'Çıktı klasörünü Ayarlar → Geliştirici Profili bölümünden değiştirin. Tüm derleme menüleri aynı hedefi kullanır.')
            return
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

    def _local_to_github_pr(self, upload=False, *, source=None, source_mode='folder', sync=False):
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
        if sync and source_mode == 'zip-archive':
            QMessageBox.warning(self, 'Eşitleme biçimi',
                'Depoyu eşitlemek için ZIP içeriğini açarak gönderme biçimini seçin.')
            return
        preview_key = (app, source, source_mode, repo, bool(sync))
        previous = getattr(self, '_source_pr_preview', None)
        if upload:
            if not previous or previous[0] != preview_key:
                QMessageBox.warning(self, 'Ön inceleme gerekli',
                                    'Önce seçilen kaynağın ve gönderim biçiminin değişikliklerini inceleyin.')
                return
            comparison = getattr(self, '_source_pr_plan', None)
            if sync and (not comparison or comparison[0] != preview_key):
                QMessageBox.warning(self, 'Eşitleme önizlemesi',
                    'Silme listesini gösteren güncel önizleme gerekli.')
                return
            plan = comparison[1] if sync else {}
            removed = plan.get('deleted', [])
            workflow_changes = plan.get('workflow_changes', [])
            if sync and (not isinstance(removed, list) or not isinstance(workflow_changes, list)):
                QMessageBox.warning(self, 'Eşitleme', 'Silme listesi doğrulanamadı.')
                return
            mode_label = {'folder': 'Kaynak dosyaları', 'zip-files': 'ZIP açılarak kaynak dosyaları',
                          'zip-archive': 'archives klasöründe tek ZIP dosyası'}[source_mode]
            if sync:
                delete_preview = '\n'.join('  • ' + name for name in removed[:35])
                if len(removed) > 35:
                    delete_preview += f'\n  ... ve {len(removed) - 35} dosya daha (tam liste işlem günlüğünde).'
                question = (f'Kaynak: {source}\nHedef: {repo}\nGönderim: Depoyu eşitle\n\n'
                    f'Eklenecek: {len(plan.get("added", []))} · Değişecek: {len(plan.get("modified", []))}'
                    f' · Silinecek: {len(removed)} · Korunacak: {len(plan.get("protected", []))}\n\n'
                    f'Silinecek dosyalar:\n{delete_preview or "(Silinecek dosya yok)"}\n\n'
                    'Silme değişiklikleri yalnızca taslak PR dalına uygulanır. '
                    'main dalı otomatik değiştirilmez. Bu dosya listesini onaylıyor musun?')
            else:
                question = (f'Kaynak: {source}\nHedef: {repo}\nGönderim: {mode_label}\n\n'
                    'Yalnızca yeni/değişen ve güvenlik filtresinden geçen kaynaklar '
                    'GitHub üzerinde yeni bir inceleme dalına YÜKLENECEK ve taslak PR açılacak. '
                    'main dalı, kurulu program ve mevcut dosyalar değiştirilmeyecek. Devam edilsin mi?')
            question += ('\n\nTest Merkezi sonucu bu gönderimde doğrulanmadı. '
                         'Kaynak güvenliği ve depo denetimleri ayrıca uygulanacak; '
                         'nihai yayın testleri bu işlemle atlanmayacak.')
            if sync and workflow_changes:
                listed = '\n'.join('  • ' + name for name in workflow_changes[:35])
                if len(workflow_changes) > 35:
                    listed += f'\n  ... ve {len(workflow_changes) - 35} dosya daha.'
                workflow_question = (
                    f'GitHub Actions iş akışları da değişecek ({len(workflow_changes)} dosya):\n'
                    f'{listed}\n\n'
                    'Bu dosyalar CI işlerini, izinlerini ve çalışma komutlarını değiştirebilir. '
                    'İş akışı YAML dosyalarını inceleyip taslak PR dalında güncellenmesini ayrıca onaylıyor musun? '
                    'Hayır dersen kaynak gönderimi duracak.')
                workflow_answer = QMessageBox.question(
                    self, 'GitHub Actions dosyaları için ayrı onay', workflow_question,
                    QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                    QMessageBox.StandardButton.No)
                if workflow_answer != QMessageBox.StandardButton.Yes:
                    return
            answer = QMessageBox.question(self, 'GitHub taslak PR onayı', question,
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No)
            if answer != QMessageBox.StandardButton.Yes:
                return
        command = [sys.executable, str(ROOT / 'local_github_pr.py'), '--app', app, '--source', source,
                   '--require-private', '--source-mode', source_mode, '--expected-repository', repo]
        if sync:
            command.extend(['--sync', '--allow-workflows'])
        if upload:
            command.append('--upload')
            command.extend(['--expected-preview', previous[1]])
            if sync:
                command.extend(['--expected-deletions', str(len(removed)),
                                '--expected-workflow-changes', str(len(workflow_changes))])
        else:
            self._source_pr_preview = None
            self._source_pr_plan = None
            self._source_pr_preview_request = preview_key
        # A draft creation revalidates the previously approved snapshot for
        # security, but the live journal must focus on NEW draft operations.
        # The four internal rechecks share one visible preflight stage; they
        # never inherit the completed preview's four-row timeline.
        stages = (['Ön inceleme kanıtlarını yeniden doğrula',
                   'İzole PR dalını hazırla ve değişiklikleri gönder',
                   'Taslak PR bağlantısını doğrula'] if upload else
                  ['Hedef depoyu doğrula', 'Güvenli kaynak kopyasını hazırla',
                   'GitHub kaynağını karşılaştır', 'Dosya değişikliklerini doğrula'])
        self._launch(command, 'Yerel kaynak → GitHub taslak PR' if upload else 'Yerel kaynak GitHub fark ön incelemesi',
                     workflow_stages=stages)

    def _selected_github_project(self):
        app = self.selected_application_id()
        if app not in REPOSITORIES:
            QMessageBox.warning(self, 'GitHub kaynağı gerekli', 'GitHub deposu olan bir uygulama seçin.')
            return None
        return app

    def _review_github_pr(self):
        """Check CI and draft/mergeability before any future publishing action."""
        app = self._selected_github_project()
        if not app:
            return
        default_pr = recent_pr(app, REPOSITORIES[app]) or 1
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
        app = self._selected_github_project()
        if not app:
            return
        default_pr = recent_pr(app, REPOSITORIES[app]) or 1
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
                      '--app', app, '--pr', str(number), '--expected-sha', sha, '--expected-repo', repo],
                     'Onaylı GitHub PR birleştirme')

    def _merge_pr_and_prepare_candidate(self):
        """Recheck PR, obtain merge+build consent, then prepare fresh main."""
        from github_pr_gate import read_pr
        if self.thread is not None or getattr(self, '_automatic_stages', None):
            return
        if self.source_mode != 'github':
            QMessageBox.warning(self, 'GitHub kaynağı gerekli', 'Önce GitHub kaynağını seçin.')
            return
        app = self._selected_github_project()
        if not app:
            return
        version = self.version.text().strip()
        if not version:
            QMessageBox.warning(self, 'Sürüm gerekli', 'Önce beklenen sürümü girin.')
            return
        default_pr = recent_pr(app, REPOSITORIES[app]) or 1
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
        self._launch([sys.executable, str(ROOT / 'github_pr_merge.py'),
                      '--app', app, '--pr', str(number), '--expected-sha', sha,
                      '--expected-repo', repo],
                     'Onaylı GitHub PR birleştirme')
        if self.thread is not None:
            self._package_after_pr_merge = (self._expert_profile_context(), version)
            self._pr_merge_succeeded = False

    def _sync(self):
        app = self.selected_application_id()
        if not app:
            self._require_application()
            return
        destination = self._source_destination(app)
        local_args = self._local_source_argument(app)
        if local_args is None:
            return
        if local_args:
            self._launch([sys.executable, str(ROOT / 'local_source_prepare.py'),
                          '--source', local_args[1], '--destination', destination],
                         'Yerel kaynak çalışma kopyası')
            return
        if not self._selected_github_project():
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
        return self._check_expert_source()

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
        self._queue_dialog.set_applications(self.project_meta, app_id)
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
        if self.package.isChecked():
            return self._open_generic_package(automatic=False)
        return self._check_expert_source()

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
        if getattr(self, '_release_read_worker', None) is not None:
            self.statusBar().showMessage('Yayın Merkezi’ndeki okuma işlemi sürüyor.')
            return
        from worker_operation_start import start_operation
        return start_operation(self, command, description, worker_class=PackageWorker,
                               workflow_stages=workflow_stages, extra_env=extra_env,
                               release_app=release_app)

    @Slot()
    def _beat_pr_gui_heartbeat(self):
        monitor = getattr(self, '_pr_gui_stall_monitor', None)
        if monitor is not None:
            monitor.beat('Qt GUI event loop')

    @Slot(str)
    def _receive_worker_line(self, message):
        self._worker_line(message)

    @Slot(object)
    def _receive_worker_lines(self, messages):
        """Deliver PR preview output with a bounded Qt event-loop time budget.

        Non-PR workflows preserve their established synchronous semantics.
        Raw log/evidence lines are never dropped, and operation completion is
        delayed until the queued PR preview output has been replayed in order.
        """
        if getattr(self, 'operation_kind', None) != 'github_source_pr':
            for message in messages:
                self._worker_line(message)
            return
        from collections import deque
        pending = getattr(self, '_pr_preview_line_queue', None)
        if pending is None:
            pending = deque()
            self._pr_preview_line_queue = pending
        pending.extend(messages)
        if not getattr(self, '_pr_preview_drain_scheduled', False):
            self._pr_preview_drain_scheduled = True
            QTimer.singleShot(0, self._drain_pr_preview_lines)

    def _drain_pr_preview_lines(self):
        """Yield to Windows/Qt events at least once per 12 lines or 12 ms."""
        import time
        pending = getattr(self, '_pr_preview_line_queue', None)
        self._pr_preview_drain_scheduled = False
        if not pending:
            self._complete_deferred_pr_preview()
            return
        started = time.monotonic()
        count = 0
        while pending and count < 12 and time.monotonic() - started < 0.012:
            self._worker_line(pending.popleft())
            count += 1
        if pending:
            self._pr_preview_drain_scheduled = True
            QTimer.singleShot(0, self._drain_pr_preview_lines)
        else:
            self._complete_deferred_pr_preview()

    def _complete_deferred_pr_preview(self):
        result = getattr(self, '_pr_preview_deferred_result', None)
        if result is None:
            return
        self._pr_preview_deferred_result = None
        self._finish_worker_result(result)

    @Slot(int)
    def _receive_worker_result(self, result):
        if (getattr(self, 'operation_kind', None) == 'github_source_pr'
                and getattr(self, '_pr_preview_line_queue', None)):
            self._pr_preview_deferred_result = result
            return
        self._finish_worker_result(result)

    def _finish_worker_result(self, result):
        if getattr(self, '_package_after_pr_merge', None):
            self._pr_merge_succeeded = result == 0
        monitor = getattr(self, '_pr_gui_stall_monitor', None)
        if monitor is not None:
            monitor.stop()
            self._pr_gui_stall_monitor = None
        if hasattr(self, '_pr_gui_heartbeat_timer'):
            self._pr_gui_heartbeat_timer.stop()
        self._finished(result)

    @Slot()
    def _save_support_report(self):
        from support_report import build, save
        try:
            from runtime_version import installed_runtime_version
            report = build(installed_runtime_version(ROOT),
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
        release_read = getattr(self, '_release_read_worker', None)
        if release_read is not None and self.cancel_button.isEnabled():
            self._cancelled_release_read = release_read
            release_read.requestInterruption()
            self.cancel_button.setEnabled(False)
            return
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
            self.go.setEnabled(bool(self._expert_profile_context()[2]))
            self.automate.setEnabled(True)
            self.source_check_button.setEnabled(True)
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
            self.__dict__.pop('_package_after_pr_merge', None)
            self.__dict__.pop('_pr_merge_succeeded', None)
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
        merged = self.__dict__.pop('_package_after_pr_merge', None)
        if self.__dict__.pop('_pr_merge_succeeded', False) and merged:
            QTimer.singleShot(0, self, lambda: self._prepare_after_pr_merge(*merged))

    def _prepare_after_pr_merge(self, context, version):
        if context != self._expert_profile_context():
            self._append_detailed_log('PR birleştirildi. Seçili kaynak değiştiği için paketleme başlatılmadı.')
            return
        self._start_automatic_stages(release=False, target_version=version, setup=True)

    def _defer_close_until_workers_finish(self, event):
        """Keep the window alive with only one pending close retry."""
        event.ignore()
        if not self._close_retry_timer.isActive():
            self._close_retry_timer.start()

    def closeEvent(self, event):
        tests = getattr(self, 'regression_test_panel', None)
        if tests is not None and not tests.request_close(self.close):
            event.ignore()
            return
        # Read-only Python source inspections can outlive the window: they hold
        # only weak Qt signal references, and shutdown blocks further signals.
        # Real Qt workers and write operations still block window deletion.
        from qt_close_state import active_close_blockers
        # Record only names, never source paths, credentials or worker output.
        # Keep the normal operation's confirmation flow separate from passive
        # inspection and GitHub workers, which must finish before Qt deletion.
        blockers = active_close_blockers(self, include_operation=False, include_inspections=False)
        self._last_close_blockers = tuple(blockers)
        if blockers:
            login_thread = getattr(self, 'login_thread', None)
            login_worker = getattr(self, 'login_worker', None)
            if login_thread is not None and login_thread.isRunning() and login_worker is not None:
                login_worker.cancel_event.set()
            self._defer_close_until_workers_finish(event)
            return
        update_panel = getattr(self, 'app_update_panel', None)
        if self.thread is not None and self.thread.isRunning():
            self._last_close_blockers = ('window.thread',)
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
        self._last_close_blockers = ()
        # Gate all source-preview signals before Qt children can be deleted.
        # The read-only daemon inspections may finish independently.
        with self._inspection_threads_lock:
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
            from runtime_version import installed_runtime_version
            return installed_runtime_version(ROOT) or 'Bilinmiyor'
        except OSError:
            return 'Bilinmiyor'

    def _sidebar_update_status_changed(self, message):
        """Mirror the signed updater's state without navigating away from the page."""
        summary = str(message).split('\n', 1)[0]
        panel = getattr(self, 'app_update_panel', None)
        normalized = summary.casefold()
        up_to_date = ('daha yeni kararlı sürüm bulunamadı' in normalized or
                      'güncel sürüm' in normalized)
        available = panel is not None and panel.candidate is not None
        staged = panel is not None and panel.staged_directory is not None
        busy = panel is not None and panel.worker is not None
        if busy:
            label = ('Güncelleme indiriliyor…' if panel.operation == 'download'
                     else 'Sürüm denetleniyor…')
        elif staged:
            label = ('Güncelleme indirildi ve doğrulandı' if getattr(sys, 'frozen', False)
                     else 'Güncelleme indirildi (kaynak modunda kurulum yok)')
        elif available:
            version = panel.candidate['manifest']['version']
            label = 'Yeni sürüm: ' + str(version)
        elif up_to_date:
            label = 'PackPilot güncel'
        elif 'güven politikası' in normalized or 'güvenilir yayın deposu' in normalized:
            label = 'Güncelleme kontrolü kullanılamıyor'
        elif 'durduruldu' in normalized or 'başlamadı' in normalized:
            label = 'Güncelleme hatası — ayrıntı için üzerine gelin'
        else:
            label = summary if len(summary) <= 55 else summary[:52] + '…'
        self.sidebar_update_status.setText(label)
        self.sidebar_update_status.setToolTip(summary)
        self.sidebar_update_status.setProperty('updateAvailable', bool(available))
        self.sidebar_update_status.style().unpolish(self.sidebar_update_status)
        self.sidebar_update_status.style().polish(self.sidebar_update_status)
        button = self.sidebar_update_button
        button.setToolTip(summary + '\nYeniden kontrol etmek için tıklayın')
        state = ('current' if up_to_date else 'available' if available else
                 'busy' if busy else 'idle')
        button.setProperty('updateState', state)
        if up_to_date:
            button.setText('✓')
            button.setIcon(QIcon())
        elif available:
            button.setText('')
            from navigation_icons import navigation_icon
            button.setIcon(navigation_icon('refresh-modern', dark=self.theme.currentIndex() == 0))
        else:
            button.setText('')
            from navigation_icons import navigation_icon
            button.setIcon(navigation_icon('refresh-modern', dark=self.theme.currentIndex() == 0))
        button.style().unpolish(button)
        button.style().polish(button)
        button.setEnabled(not busy and (panel is None or panel.pending_install is None))
        action = self.sidebar_update_action
        if staged and getattr(sys, 'frozen', False):
            action.setText('Güncellemeyi kur…')
            action.setToolTip('İmza ve SHA-256 yeniden doğrulanır; kurulum için onay istenir')
        elif available and not staged:
            action.setText('Güncellemeyi indir')
            action.setToolTip('Güvenli geçici klasöre indir; imza ve SHA-256 doğrulandıktan sonra kurulum için onay iste')
        else:
            action.setText('Güncellemeyi indir')
        action.setVisible(bool(available) and (not staged or getattr(sys, 'frozen', False)))
        action.setEnabled(not busy and (panel is None or panel.pending_install is None))

    def _check_updates_from_sidebar(self):
        panel = getattr(self, 'app_update_panel', None)
        if panel is None:
            self.sidebar_update_status.setText('Güncelleme denetleyicisi hazır değil')
            return
        if panel.worker is not None or panel.pending_install is not None:
            return
        # A fresh signed check is always explicit; no Settings navigation.
        panel.check()  # Signed check only; never stage/install implicitly.
        self._sidebar_update_status_changed(panel.status.text())

    def _sidebar_update_next_step(self):
        panel = getattr(self, 'app_update_panel', None)
        if panel is None or panel.worker is not None or panel.pending_install is not None:
            return
        if panel.staged_directory is not None and getattr(sys, 'frozen', False):
            panel.install()  # Re-verification and explicit confirmation live in updater.
        elif panel.candidate is not None and panel.staged_directory is None:
            panel.download()  # Secure temp staging; explicit install confirmation follows verification.
        self._sidebar_update_status_changed(panel.status.text())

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
    # A health acknowledgement is only possible after the real Qt window has
    # entered the event loop.  It MUST match the running (not advertised)
    # application version; a resource-only delta cannot fake a code upgrade.
    if getattr(sys, 'frozen', False):
        def _acknowledge_delta_after_ui_ready():
            try:
                from delta_health import acknowledge_ready_application
                from runtime_version import installed_runtime_version
                observed = installed_runtime_version(ROOT)
                outcome = acknowledge_ready_application(
                    ROOT, observed, app_visible=window.isVisible(),
                    ui_initialized=window.centralWidget() is not None)
                if outcome.get('confirmed'):
                    panel = getattr(window, 'app_update_panel', None)
                    if panel is not None and hasattr(panel, '_set_status'):
                        if hasattr(panel, '_delta_startup_checked'):
                            panel._delta_startup_checked({'blocked': False, 'message': ''})
                        panel._set_status('Hızlı güncelleme doğrulandı: ' + observed +
                                          '. Geçici geri alma dosyaları temizlendi.')
            except (OSError, ValueError, RuntimeError) as exc:
                # Never silently mark an unverified installation successful.
                # The next recovery inventory retains backups and reports it.
                print('Hızlı güncelleme sağlık onayı verilmedi: ' + str(exc),
                      file=sys.stderr)
        QTimer.singleShot(1500, _acknowledge_delta_after_ui_ready)
    return app.exec()


def _frozen_smoke_test():
    """Exercise a frozen Qt startup without showing a window or modifying releases."""
    from unittest.mock import patch
    from PySide6.QtCore import QCoreApplication, QEvent
    from app_update_panel import AppUpdatePanel
    from release_center_panel import ReleaseCenterPanel
    from recovery_panel import RecoveryPanel
    from visual_identity import LOGO
    if not LOGO.is_file():
        raise RuntimeError('Kurulu pakette uygulama logosu eksik: ' + str(LOGO))
    if not (ROOT / 'assets' / 'icons' / 'copy.svg').is_file():
        raise RuntimeError('Kurulu pakette ikon kaynakları eksik.')
    with patch.object(ReleaseCenterPanel, '_refresh_github_repositories', lambda self: None), \
            patch.object(RecoveryPanel, '_queue_metadata_warmup', lambda self: None), \
            patch.object(RecoveryPanel, 'sync_github_repositories', lambda self, *a, **k: None), \
            patch.object(AppUpdatePanel, 'automatic_check', lambda self: None), \
            patch.object(MainWindow, '_github_check', lambda self: None), \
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
        # Startup creates queued Qt work even when network checks are mocked.
        # Respect the normal close blockers instead of destroying a live QThread.
        deadline = time.monotonic() + 8.0
        while not window.close():
            if time.monotonic() >= deadline:
                from qt_close_state import active_close_blockers
                blockers = active_close_blockers(window)
                raise RuntimeError('Ana pencere güvenle kapatılamadı; çalışan işler: '
                                   + ', '.join(blockers))
            app.processEvents()
            time.sleep(0.025)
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
