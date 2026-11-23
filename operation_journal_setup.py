"""Create the existing journal, stage indicators and shortcuts for MainWindow.

Qt widgets are owned by MainWindow; execution and approval logic remains there.
Call only after the stage stack and automatic progress panel exist.
"""
from pathlib import Path
from PySide6.QtCore import Qt, QSize
from PySide6.QtGui import QIcon, QShortcut, QKeySequence
from PySide6.QtWidgets import (QLabel, QHBoxLayout, QVBoxLayout, QPushButton,
    QFrame, QComboBox, QPlainTextEdit, QSizePolicy, QScrollArea)
from stage_status_label import JournalPhaseLabel, StageStatusLabel, OperationStatusLabel
from navigation_structure import NAVIGATION_GROUPS

ROOT = Path(__file__).resolve().parent


def initialize_operation_journal(self, layout):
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
    # Never allow a one-word result badge to expand across the whole journal.
    self.progress_status.setSizePolicy(QSizePolicy.Fixed, QSizePolicy.Fixed)
    self.progress_status.setFixedHeight(26)
    self.progress_status.setMaximumWidth(160)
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
    self.log.setMaximumHeight(16777215)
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
    self.journal_stage_heading.setFixedHeight(20)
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
    self.journal_stage_scroll.setFixedHeight(138)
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
