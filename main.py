"""PackPilot — non-publishing PySide6 desktop launcher."""
import sys as _sys
from pathlib import Path as _Path
import sys as _pp_boot_sys
from pathlib import Path as _pp_boot_Path
_pp_boot_root = str(_pp_boot_Path(__file__).resolve().parent)
if _pp_boot_root not in _pp_boot_sys.path:
    _pp_boot_sys.path.insert(0, _pp_boot_root)
from src._paths import ensure_paths as _ensure_pp_paths
_ensure_pp_paths()

_CORE_MODULES_DIR = str(_Path(__file__).resolve().parent / 'packpilot_core' / 'modules')
if _CORE_MODULES_DIR not in _sys.path:
    _sys.path.insert(0, _CORE_MODULES_DIR)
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


from packpilot_core.ui.background_workers import (
    _ExternalSignCancelled,
    _ExternalSignPreflightFailed,
    PackageWorker,
    GitHubLoginWorker,
    GitHubCheckWorker,
    ReleaseRepositoryListWorker,
    _ProjectInspectionSignals,
)


from packpilot_core.ui.automatic_mode_mixin import AutomaticModeMixin
from packpilot_core.ui.journal_progress_mixin import JournalProgressMixin
from packpilot_core.ui.settings_github_mixin import SettingsGithubMixin
from packpilot_core.ui.expert_source_mixin import ExpertSourceMixin
from packpilot_core.ui.signing_actions_mixin import SigningActionsMixin


class MainWindow(AutomaticModeMixin, JournalProgressMixin, SettingsGithubMixin, ExpertSourceMixin, SigningActionsMixin, NavigationControllerMixin, MainPageBuildersMixin, GenericPackagePageMixin, WorkerEventHandlersMixin, MainWorkflowActionsMixin, ReleaseWorkflowActionsMixin, PrecheckPanelActionsMixin, ExpertProfileActionsMixin, IntegratedToolPagesMixin, QMainWindow):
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
        from automatic_audit_review import AutomaticAuditTrail
        self._automatic_audit_trail = AutomaticAuditTrail()
        self.automatic_audit_review_button.setEnabled(bool(self._automatic_audit_trail.records))
        from packpilot_core.services.execution_engine import UnifiedExecutionEngine
        self.execution_engine = UnifiedExecutionEngine(
            None,  # UI coordination only; persistent evidence belongs to managed jobs.
            mode='automatic' if self.usage_mode == 'automatic' else 'expert',
        )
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

    # Single-source-of-truth delegates backed by self.execution_engine
    @property
    def _automatic_stages(self):
        engine = getattr(self, 'execution_engine', None)
        if engine is not None:
            return engine.automatic_stages
        return self.__dict__.get('_fallback_automatic_stages')

    @_automatic_stages.setter
    def _automatic_stages(self, value):
        engine = getattr(self, 'execution_engine', None)
        if engine is not None:
            engine.automatic_stages = value
        else:
            self.__dict__['_fallback_automatic_stages'] = value

    @_automatic_stages.deleter
    def _automatic_stages(self):
        engine = getattr(self, 'execution_engine', None)
        if engine is not None:
            engine.automatic_stages = None
        self.__dict__.pop('_fallback_automatic_stages', None)

    @property
    def _expert_build_verified_context(self):
        engine = getattr(self, 'execution_engine', None)
        if engine is not None:
            return engine.expert_build_verified_context
        return self.__dict__.get('_fallback_expert_build_verified_context')

    @_expert_build_verified_context.setter
    def _expert_build_verified_context(self, value):
        engine = getattr(self, 'execution_engine', None)
        if engine is not None:
            engine.expert_build_verified_context = value
        else:
            self.__dict__['_fallback_expert_build_verified_context'] = value

    @property
    def _workflow_cancel_file(self):
        engine = getattr(self, 'execution_engine', None)
        if engine is not None:
            return engine.workflow_cancel_file
        return self.__dict__.get('_fallback_workflow_cancel_file')

    @_workflow_cancel_file.setter
    def _workflow_cancel_file(self, value):
        engine = getattr(self, 'execution_engine', None)
        if engine is not None:
            engine.workflow_cancel_file = value
        else:
            self.__dict__['_fallback_workflow_cancel_file'] = value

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

        # No legacy job or actions tab is constructed in RecoveryPanel.
        # All expert controls are bound here to its existing validated handlers.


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
        self.mode_switch.setVisible(not automatic and self.category_choice.currentText() != 'Tarayıcı Eklentileri')
        self.mode_summary.hide()
        self.source_label.setText('PROJE KAYNAĞI')
        self.operation_queue_button.setVisible(False)
        self.windows_test_button.setVisible(False)
        self.recovery_button.hide()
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


    def _build_local_binary_patch_exe(self):
        """The same verified, explicitly authorized LOCAL build in every mode."""
        from local_binary_patch_ui import build_local_binary_patch_exe
        return build_local_binary_patch_exe(self)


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
            from packpilot_core.services.job_review import require_reviewed_candidate
            from release_session_bridge import adopt_job
            require_reviewed_candidate(job, app=app, version=version)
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


    def _refresh_pending_build_button(self):
        pending = self.config.get('pending_automatic_build')
        self.automatic_resume_build.setVisible(isinstance(pending, dict))
        if isinstance(pending, dict):
            matches = pending_source_matches(pending, self._expert_profile_context())
            self.automatic_resume_build.setEnabled(matches and self.thread is None)
            self.automatic_resume_build.setToolTip(
                'Doğrulanmış kaynak testleri yeniden kullanılabilir.' if matches
                else 'Devam etmek için bekleyen işin kaynağını yeniden seçin.')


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
        self._launch([sys.executable, str(ROOT / 'src' / 'release' / 'ready_package_pipeline.py'),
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


    def _history_back(self):
        self._automatic_history_return = False
        self._open_dashboard()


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


    def _load_project_choices(self):
        global CATEGORIES, APPLICATIONS, REPOSITORIES, KINDS
        from project_registry import load
        from registered_project_sync import project_display, cached_logo
        # Mutate shared registries in place: many feature modules imported
        # these mapping objects before the window was initialized.
        CATEGORIES.clear()
        CATEGORIES.update({'Windows Uygulamaları': {}, 'Tarayıcı Eklentileri': {}})
        APPLICATIONS.clear()
        REPOSITORIES.clear()
        KINDS = {}
        self.project_meta = {}
        self.registered_projects = {}
        for p in load(registry_path()):
            if not p['enabled']:
                continue
            category = 'Tarayıcı Eklentileri' if p['kind'] == 'extension' else 'Windows Uygulamaları'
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
        from project_display_names import turkish_sort_key
        for category_name in tuple(CATEGORIES):
            CATEGORIES[category_name] = dict(
                sorted(CATEGORIES[category_name].items(), key=lambda item: turkish_sort_key(item[0]))
            )

    def _require_application(self):
        if self.app_choice.currentText() in APPLICATIONS:
            return True
        QMessageBox.warning(
            self, 'Uygulama seçimi gerekli',
            'İşleme başlamadan önce üstteki listeden '
            + ('bir eklenti' if self.category_choice.currentText() == 'Tarayıcı Eklentileri' else 'bir uygulama')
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
        labels = {'Yama (Patch)': 'patch', 'Yeni özellik (Minor)': 'minor',
                  'Uyumsuz büyük değişiklik (Major)': 'major'}
        label, accepted = QInputDialog.getItem(self, 'Sürüm önerisi',
                                               'Sürüm artış türü:', list(labels), 0, False)
        if not accepted or label not in labels:
            return
        app = APPLICATIONS[self.app_choice.currentText()]
        command = [sys.executable, str(ROOT / 'src' / 'release' / 'version_suggestion_cli.py'), app, labels[label]]
        source_version = ''
        for candidate in (
            (getattr(self, '_expert_source_detected_profile', None) or {}).get('version'),
            (getattr(self, '_expert_detected_profile', None) or {}).get('version'),
            self.version.text() if hasattr(self, 'version') else '',
        ):
            text = str(candidate or '').strip()
            if re.fullmatch(r'\d+\.\d+\.\d+', text):
                source_version = text
                break
            if re.fullmatch(r'\d+\.\d+', text):
                source_version = text + '.0'
                break
        if source_version:
            command.append(source_version)
        self._launch(command, 'Son kararlı sürüm önerisi (sonuç işlem günlüğünde)',
                     workflow_stages=['Mevcut sürümü oku ve öneri hesapla'])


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


    def _set_local_self_version(self, folder):
        try:
            vp = folder / 'metadata' / 'VERSION.txt'
            if not vp.is_file():
                vp = folder / 'VERSION.txt'
            self.version.setText(vp.read_text(encoding='utf-8').strip())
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


    def _choose_local_folder(self):
        if self.thread is not None:
            return
        selected = QFileDialog.getExistingDirectory(self, 'Kaynak klasörünü seç', str(Path.home()))
        if selected:
            self._accept_automatic_local_source(selected)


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
        self.app_choice_label.setText('Eklenti' if category == 'Tarayıcı Eklentileri' else 'Uygulama')
        selectors = [self.app_choice]
        for name in ('expert_app_selection', 'automatic_app_selection'):
            selector = getattr(self, name, None)
            if selector is not None:
                selectors.append(selector)
        blocked = [selector.blockSignals(True) for selector in selectors]
        try:
            self.app_choice.clear()
            self.app_choice.addItem('Eklenti seç...' if category == 'Tarayıcı Eklentileri' else 'Uygulama seç...')
            self.app_choice.setIconSize(QSize(18, 18))
            default_kind = 'extension' if category == 'Tarayıcı Eklentileri' else 'windows'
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
        if not self.selected_application_id():
            try:
                from expert_verified_signing import verified_current_build
                artifact, receipt, _context = verified_current_build(self)
            except (ValueError, OSError, KeyError) as exc:
                QMessageBox.warning(
                    self, 'Paket ve kanıt durumu',
                    'Bu oturumda doğrulanmış yerel derleme çıktısı bulunamadı:\n' + str(exc))
                return
            size_mb = artifact.stat().st_size / (1024 * 1024)
            sha = str(receipt.get('sha256') or '-')
            summary = (
                f'Paket: {artifact.name}\n'
                f'Konum: {artifact}\n'
                f'Boyut: {size_mb:.2f} MB\n'
                f'Sürüm: {receipt.get("version") or "-"}\n'
                f'SHA-256: {sha}\n'
                f'Makbuz: Doğrulandı (paket-kaydi.json)'
            )
            verify_section = getattr(self, '_expert_stage_sections', {}).get(4, {})
            facts = verify_section.get('context_values', {})
            if 'Paket kanıtı' in facts:
                facts['Paket kanıtı'].setText(
                    f'{artifact.name} · SHA-256 doğrulandı ({sha[:12]}…)')
            QMessageBox.information(self, 'Paket ve kanıt doğrulandı', summary)
            return
        self._inspect_release_job()

    def _verify_local_extension(self):
        app = APPLICATIONS[self.app_choice.currentText()]
        if self.category_choice.currentText() != 'Tarayıcı Eklentileri':
            QMessageBox.warning(self, 'Paket doğrulama', 'Bu kontrol yalnızca tarayıcı eklentileri içindir.')
            return
        self._launch([sys.executable, str(ROOT / 'src' / 'packaging' / 'extension_zip_review.py'),
                      '--folder', str(self._output_destination(app))],
                     'Yerel eklenti ZIP / Manifest V3 doğrulama',
                     workflow_stages=['Eklenti ZIP ve Manifest V3 yapısını doğrula'])


    def _launch_verified_result(self):
        exe_path = getattr(self, '_verified_result_exe', None)
        if not exe_path:
            QMessageBox.information(self, 'Uygulama çalıştır', 'Doğrulanmış çalıştırılabilir EXE dosyası bulunamadı.')
            return
        target = Path(exe_path)
        if not target.is_file() or target.is_symlink() or target.suffix.casefold() != '.exe':
            QMessageBox.warning(self, 'Uygulama çalıştırılamadı', 'Seçilen dosya geçerli ve güvenli bir EXE değil.')
            return
        try:
            if sys.platform == 'win32':
                os.startfile(str(target))
            else:
                subprocess.Popen([str(target)], cwd=str(target.parent))
        except OSError as exc:
            QMessageBox.warning(self, 'Uygulama çalıştırılamadı', str(exc))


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
        self._launch([sys.executable, str(ROOT / 'src' / 'github' / 'github_pr_merge.py'),
                      '--app', app, '--pr', str(number), '--expected-sha', sha,
                      '--expected-repo', repo],
                     'Onaylı GitHub PR birleştirme',
                     workflow_stages=['PR ve depoyu doğrula', 'Commit ve güvenlik koşullarını denetle',
                                      'Onaylanan işlemi GitHub’a gönder', 'GitHub sonucunu işle'])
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
            self._launch([sys.executable, str(ROOT / 'src' / 'packaging' / 'local_source_prepare.py'),
                          '--source', local_args[1], '--destination', destination],
                         'Yerel kaynak çalışma kopyası',
                         workflow_stages=['Yerel kaynağı doğrula ve çalışma kopyasını hazırla'])
            return
        if not self._selected_github_project():
            return
        if QMessageBox.question(self, 'GitHub kaynaklarını indir',
                f'Depo: {REPOSITORIES[app]}\nKaynaklar uygulamanın geçici çalışma alanına alınacak.\n'
                'GitHub CLI (gh) ile özel depo erişimi gerekir. Devam edilsin mi?',
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No) != QMessageBox.StandardButton.Yes:
            return
        self._launch([sys.executable, str(ROOT / 'src' / 'github' / 'github_sync.py'), '--app', app,
                      '--destination', destination], 'GitHub kaynak eşitleme',
                     workflow_stages=['GitHub deposundan kaynakları indir ve doğrula'])


    def _runner_preflight(self):
        app = APPLICATIONS[self.app_choice.currentText()]
        self._launch([sys.executable, str(ROOT / 'src' / 'runner' / 'runner_preflight.py'), '--app', app],
                     'Runner kurulum ön kontrolü (salt okunur, kayıt yapılmaz)',
                     workflow_stages=['Runner kurulum koşullarını denetle'])

    def _runner_setup_plan(self):
        app = APPLICATIONS[self.app_choice.currentText()]
        self._launch([sys.executable, str(ROOT / 'src' / 'runner' / 'runner_setup_plan.py'), '--app', app],
                     'Runner kurulum rehberi (yalnızca bilgi; kayıt yapılmaz)',
                     workflow_stages=['Runner kurulum planını hazırla'])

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
        self._launch([sys.executable, str(ROOT / 'src' / 'runner' / 'runner_bundle.py'),
                      '--zip', chosen, '--sha256', digest.strip()],
                     'Runner ZIP güvenlik doğrulaması (kurulum veya kayıt yapılmaz)',
                     workflow_stages=['Runner ZIP bütünlüğünü ve SHA-256 değerini doğrula'])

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
        self._launch([sys.executable, str(ROOT / 'src' / 'runner' / 'runner_stage.py'),
                      '--zip', chosen, '--sha256', digest.strip()],
                     'Runner geçici dosya kontrolü (kaydetme, kayıt veya çalıştırma yok)',
                     workflow_stages=['Runner arşivini geçici alanda doğrula'])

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
        self._launch([sys.executable, str(ROOT / 'src' / 'runner' / 'runner_install.py'),
                      '--zip', chosen, '--sha256', digest.strip(),
                      '--destination', destination],
                     'Onaylı runner dosyası kurulumu (kayıt ve çalıştırma yok)',
                     workflow_stages=['Runner dosyalarını doğrula ve yeni klasöre çıkar'])

    def _runner_registration_readiness(self):
        app = APPLICATIONS[self.app_choice.currentText()]
        folder = QFileDialog.getExistingDirectory(
            self, 'Kurulmuş runner klasörünü seç', str(Path.home()))
        if not folder:
            return
        self._launch([sys.executable, str(ROOT / 'src' / 'runner' / 'runner_registration.py'),
                      '--app', app, '--directory', folder],
                     'Runner kayıt hazırlığı kontrol ediliyor (kayıt veya Actions yok)',
                     workflow_stages=['Runner kayıt hazırlığını kontrol et'])

    def _workflow_preflight(self):
        app = APPLICATIONS[self.app_choice.currentText()]
        self._launch([sys.executable, str(ROOT / "src" / "runner" / "runner_workflow_check.py"), "--app", app],
                     "GitHub iş akışı salt okunur ön kontrolü; başlatma kapalı",
                     workflow_stages=['GitHub workflow dosyasını salt okunur denetle'])

    def _workflow_policy_check(self):
        chosen, _ = QFileDialog.getOpenFileName(
            self, 'İncelenecek GitHub workflow YAML dosyasını seç',
            str(Path.home()), 'YAML (*.yml *.yaml)')
        if not chosen:
            return
        self._launch([sys.executable, str(ROOT / 'src' / 'runner' / 'runner_workflow_policy.py'),
                      '--file', chosen],
                     'Yalnızca elle başlatılan, özel runner workflow politikası kontrolü',
                     workflow_stages=['Workflow politikasını denetle'])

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
        self._launch([sys.executable, str(ROOT / 'src' / 'runner' / 'runner_live_preflight.py'),
                      '--app', app, '--commit', sha],
                     'GitHub commit ve runner salt okunur kontrolü (Actions başlatılmaz)',
                     workflow_stages=['GitHub commit ve runner durumunu doğrula'])

    def _prepare_live_job_plan(self):
        app = APPLICATIONS[self.app_choice.currentText()]
        self._launch([sys.executable, str(ROOT / 'src' / 'runner' / 'runner_plan_live.py'),
                      '--app', app],
                     'GitHub dalı, commit, workflow ve runner kontrolü; derleme BAŞLATILMAZ',
                     workflow_stages=['Canlı GitHub dalı, commit ve runner planını denetle'])

    def _monitor_runs(self):
        app = APPLICATIONS[self.app_choice.currentText()]
        self._launch([sys.executable, str(ROOT / 'src' / 'runner' / 'runner_monitor.py'), '--app', app],
                     'GitHub Actions salt okunur durum ve artifact listesi (paket indirilmez)',
                     workflow_stages=['GitHub Actions durum ve artifact listesini oku'])

    def _review_candidate(self):
        app = APPLICATIONS[self.app_choice.currentText()]
        self._launch([sys.executable, str(ROOT / 'src' / 'runner' / 'runner_candidate_review.py'), '--app', app],
                     'GitHub artifact ve iş kanıtı birlikte denetleniyor; imza/yayın YOK',
                     workflow_stages=['GitHub artifact ve iş kanıtlarını birlikte denetle'])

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
        self._launch([sys.executable, str(ROOT / 'src' / 'signing' / 'candidate_bridge_review.py'),
                      '--app', app, '--artifact', path, '--independent-sha256', digest],
                     'Canlı GitHub kanıtı ve yerel paket kontrolü; imza/yayın YOK',
                     workflow_stages=['Canlı GitHub kanıtı ve yerel paketi karşılaştır'])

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
        self._launch([sys.executable, str(ROOT / 'src' / 'runner' / 'runner_evidence_review.py'),
                      '--app', app, '--run-id', str(run_id), '--commit', sha],
                     'GitHub derleme kanıtları salt okunur inceleniyor; imza/yayın YOK',
                     workflow_stages=['GitHub derleme kanıtlarını salt okunur incele'])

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
        self._launch([sys.executable, str(ROOT / 'src' / 'runner' / 'runner_artifact_verify.py'), '--app', app,
                      '--archive', path, '--commit', commit.strip(), '--sha256', expected.strip(),
                      '--run-id', str(run_id)], 'Artifact yerel güvenlik kontrolü (yayın yapılmaz)',
                     workflow_stages=['Artifact ZIP güvenliğini ve SHA-256 değerini doğrula'])

    def _select_latest_artifact(self):
        app = APPLICATIONS[self.app_choice.currentText()]
        self._launch([sys.executable, str(ROOT / 'src' / 'runner' / 'runner_artifact_select.py'),
                      '--app', app],
                     'GitHub son başarılı manuel derleme paketini bul (yalnızca metadata)',
                     workflow_stages=['Son başarılı manuel derleme paketini ara'])

    def _inspect_latest_artifact(self):
        app = APPLICATIONS[self.app_choice.currentText()]
        self._launch([sys.executable, str(ROOT / 'src' / 'runner' / 'runner_artifact_auto.py'), '--app', app],
                     'Son başarılı GitHub artifact adayını geçici indir ve doğrula (imza/yayın YOK)',
                     workflow_stages=['Son başarılı GitHub artifact adayını indir ve doğrula'])

    def _import_actions_candidate(self):
        app = APPLICATIONS[self.app_choice.currentText()]
        destination = Path.home() / 'Downloads' / 'Paketleme-Merkezi' / 'Actions'
        self._launch([sys.executable, str(ROOT / 'src' / 'github' / 'github_actions_import.py'), '--app', app,
                      '--destination', str(destination)],
                     'Son başarılı GitHub Actions adayını indir ve ZIP kontrolü yap (imza/yayın YOK)',
                     workflow_stages=['GitHub Actions adayını indir',
                                      'ZIP bütünlüğü ve kimliğini doğrula'])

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
        self._launch([sys.executable, str(ROOT / 'src' / 'github' / 'github_actions_import.py'), '--app', app,
                      '--destination', destination, '--local-zip', archive],
                     'Seçilen ZIP dosyasını GitHub Actions derleme kimliği ve SHA-256 ile eşleştir (imza/yayın YOK)',
                     workflow_stages=['Yerel ZIP ve GitHub Actions kimliğini doğrula'])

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
        self._launch([sys.executable, str(ROOT / 'src' / 'github' / 'actions_setup_review.py'), '--app', app,
                      '--archive', archive, '--report', report, '--destination', dest.strip()],
                     'Doğrulanmış paket → SHA-256 ve derleme kanıtlarını incele (imza/yayın YOK)',
                     workflow_stages=['Actions arşivini ve SHA-256 raporunu doğrula',
                                      'Setup ve derleme kanıtlarını incele'])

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
        self._launch([sys.executable, str(ROOT / 'src' / 'release' / 'release_job_cli.py'), 'link-review',
                      '--job', str(path), '--app', owner['app'], '--review-directory', folder],
                     'İnceleme kanıtlarını yönetilen yayın adayına bağla (imza/yayın YOK)',
                     workflow_stages=['İnceleme kanıtlarını doğrula ve işe bağla'])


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
        self._launch([sys.executable, str(ROOT / 'src' / 'release' / 'release_job_cli.py'), 'evidence-next',
                      '--job', str(path), '--app', owner['app']],
                     'Eksik kanıtları ve sonraki güvenli adımı göster (imza/yayın YOK)',
                     workflow_stages=['Eksik kanıtları ve sonraki güvenli adımı belirle'])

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
        self._launch([sys.executable, str(ROOT / 'src' / 'runner' / 'runner_artifact_download.py'),
                      '--app', app, '--run-id', str(run_id), '--artifact-id', str(artifact_id),
                      '--commit', commit.strip()],
                     'GitHub artifact geçici indirme ve aday ZIP kontrolü (imza/yayın YOK)',
                     workflow_stages=['GitHub artifact dosyasını indir ve doğrula'])


    def _open_history_page(self, *, automatic=False):
        self._automatic_history_return = automatic
        self.history_page_back_button.hide()  # Shared header owns navigation.
        self._history_page_widget.refresh()
        self._history_page_widget.set_view('records')
        self.history_windows_test_button.hide()
        self._select_stage(self.stage_stack.indexOf(self._history_page))
        self._mark_primary_navigation('history', route='history-records')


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


    def _start(self):
        if self.package.isChecked():
            return self._open_generic_package(automatic=False)
        return self._check_expert_source()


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
        """Drain every operation's bounded output queue in short GUI slices."""
        from collections import deque
        pending = getattr(self, '_worker_pending_lines', None)
        if pending is None:
            pending = deque()
            self._worker_pending_lines = pending
        if messages is not None:
            if isinstance(messages, (list, tuple, deque)):
                pending.extend(messages)
            else:
                pending.append(str(messages))
        if not getattr(self, '_worker_output_drain_scheduled', False):
            self._worker_output_drain_scheduled = True
            QTimer.singleShot(0, self._drain_pr_preview_lines)

    def _drain_pr_preview_lines(self):
        """Keep FIFO logs complete while yielding to Qt every 12 lines or 12 ms."""
        import time
        pending = getattr(self, '_worker_pending_lines', None)
        if pending is None:
            pending = []
        self._worker_output_drain_scheduled = False
        worker = getattr(self, 'worker', None)
        output_queue = (getattr(worker, 'output_queue', None) or
                        getattr(self, '_completed_worker_output_queue', None))
        if not pending and not output_queue:
            self._complete_deferred_pr_preview()
            return
        started = time.monotonic()
        count = 0
        while count < 12 and time.monotonic() - started < 0.012:
            if pending:
                message = pending.popleft()
            elif output_queue is not None and len(output_queue):
                batch = output_queue.drain(max_items=min(12 - count, 12),
                                           budget_seconds=max(0.0001, 0.012 - (time.monotonic() - started)))
                if not batch:
                    break
                pending.extend(batch)
                continue
            else:
                break
            self._worker_line(message)
            count += 1
        backlog = bool(pending) or bool(output_queue is not None and len(output_queue))
        if backlog:
            if not getattr(self, '_worker_output_drain_scheduled', False):
                self._worker_output_drain_scheduled = True
                QTimer.singleShot(0, self._drain_pr_preview_lines)
        else:
            self._complete_deferred_pr_preview()
            if getattr(self, '_worker_cleanup_deferred', False):
                self._worker_cleanup_deferred = False
                QTimer.singleShot(0, self._clear_thread)

    def _complete_deferred_pr_preview(self):
        worker = getattr(self, 'worker', None)
        output_queue = (getattr(worker, 'output_queue', None) or
                        getattr(self, '_completed_worker_output_queue', None))
        if (getattr(self, '_worker_pending_lines', None) or
                (output_queue is not None and len(output_queue))):
            if not getattr(self, '_worker_output_drain_scheduled', False):
                self._worker_output_drain_scheduled = True
                QTimer.singleShot(0, self._drain_pr_preview_lines)
            return
        result = getattr(self, '_pr_preview_deferred_result', None)
        if result is None:
            return
        self._pr_preview_deferred_result = None
        self._finish_worker_result(result)

    @Slot(int)
    def _receive_worker_result(self, result):
        worker = getattr(self, 'worker', None)
        output_queue = (getattr(worker, 'output_queue', None) or
                        getattr(self, '_completed_worker_output_queue', None))
        if (getattr(self, '_worker_pending_lines', None) or
                (output_queue is not None and len(output_queue))):
            self._pr_preview_deferred_result = result
            self._complete_deferred_pr_preview()
            return
        if getattr(self, '_package_after_pr_merge', None):
            self._pr_merge_succeeded = result == 0
        self._prepare_worker_result_finish(result)
        self._finished(result)

    def _prepare_worker_result_finish(self, result):
        """Release worker-side monitors before forwarding its terminal signal."""
        monitor = getattr(self, '_pr_gui_stall_monitor', None)
        if monitor is not None:
            monitor.stop()
            self._pr_gui_stall_monitor = None
        if hasattr(self, '_pr_gui_heartbeat_timer'):
            self._pr_gui_heartbeat_timer.stop()

    def _finish_worker_result(self, result):
        """Finish only after deferred FIFO output has drained."""
        if getattr(self, '_package_after_pr_merge', None):
            self._pr_merge_succeeded = result == 0
        self._prepare_worker_result_finish(result)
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
        thread = getattr(self, 'thread', None)
        # QThread.finished is emitted just before all native thread cleanup is
        # guaranteed complete. Keep the QObject alive while final worker output
        # drains, then synchronize and delete it from the GUI thread.
        if thread is not None and thread.isRunning():
            QTimer.singleShot(10, self._clear_thread)
            return
        worker = getattr(self, 'worker', None)
        output_queue = (getattr(worker, 'output_queue', None) or
                        getattr(self, '_completed_worker_output_queue', None))
        if ((output_queue is not None and len(output_queue)) or
                getattr(self, '_worker_pending_lines', None)):
            # QThread.finished can arrive before the GUI has drained its final
            # bounded batches. Keep the FIFO alive and finish cleanup only
            # after every line has reached the operation journal.
            self._completed_worker_output_queue = output_queue
            self.worker = None
            self._worker_cleanup_deferred = True
            if not getattr(self, '_worker_output_drain_scheduled', False):
                self._worker_output_drain_scheduled = True
                QTimer.singleShot(0, self._drain_pr_preview_lines)
            return
        self._completed_worker_output_queue = None
        self._control_timer.stop()
        self.pause_button.hide()
        self._operation_control = None
        self._awaiting_project_input = False
        response = getattr(self, '_input_response_file', None)
        if response is not None:
            response.unlink(missing_ok=True)
        self.execution_engine.clear_cancel_file()
        if thread is not None:
            thread.wait(0)
            thread.deleteLater()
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
            self.execution_engine.clear_automatic_stages()
            self.__dict__.pop('_automatic_verified_draft', None)
            self.__dict__.pop('_package_after_pr_merge', None)
            self.__dict__.pop('_pr_merge_succeeded', None)
            QTimer.singleShot(0, self.close)
            return
        if self.__dict__.pop('_prompt_project_input', False):
            QTimer.singleShot(0, self._retry_with_project_input)

        automatic = self.execution_engine.clear_automatic_stages()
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
    if os.environ.get('PACKPILOT_OFFLINE_TESTS') != '1':
        def _auto_check_github_once():
            if not getattr(window, '_github_startup_checked', False):
                window._github_startup_checked = True
                if (getattr(window, 'thread', None) is None
                        and getattr(window, '_github_login_thread', None) is None
                        and hasattr(window, '_github_check')):
                    window._github_check()
        QTimer.singleShot(1500, _auto_check_github_once)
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
    try:
        import json5
        import tomlkit
        if json5.loads("{a: 1,}") != {'a': 1} or tomlkit.parse('version = "1"')['version'] != '1':
            raise RuntimeError('JSON5/TOML ayrıştırıcıları beklenmedik sonuç verdi.')
    except ImportError as exc:
        raise RuntimeError('Kurulu pakette json5 veya tomlkit eksik.') from exc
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
