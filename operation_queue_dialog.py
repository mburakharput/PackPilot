"""Shared queue UI: explicitly allowlisted source checks and local TEST packaging.

Signing and publishing are not available here.
"""
from pathlib import Path

from PySide6.QtCore import QObject, QThread, Signal, Slot, QTimer
from PySide6.QtWidgets import (QDialog, QVBoxLayout, QHBoxLayout, QLabel,
                               QPushButton, QTableWidget, QTableWidgetItem,
                               QMessageBox, QHeaderView, QSizePolicy, QAbstractItemView, QGridLayout, QLayout)
from common_operation_queue import OperationQueue
from queue_local_runner import registered_operations
from operation_history_dialog import OperationHistoryDialog, STATUS_LABELS
from release_status_panel_dialog import ReleaseStatusPanelDialog
from operation_history import OperationHistory
from catalog import VERIFIED_BUILD

QUEUE_FILE = Path.home() / '.paketleme-merkezi-operation-queue.json'


class QueueWorker(QObject):
    finished = Signal(str)

    def __init__(self, queue):
        super().__init__()
        self.queue = queue

    @Slot()
    def run(self):
        try:
            from tool_check import check_tools
            def diagnostic(job, stage):
                if job['operation'] != 'tools-check' or stage != 'check-tools':
                    return False
                result = check_tools()
                return isinstance(result, dict)
            artifacts = {}
            callbacks = registered_operations(self.queue.update_progress,
                                              lambda job_id, paths: artifacts.__setitem__(job_id, paths))
            job_id = self.queue.run_next({'tools-check': diagnostic, **callbacks})
            if job_id and artifacts.get(job_id):
                job = next((j for j in self.queue.list() if j['id'] == job_id), None)
                if job and job['status'] == 'completed':
                    history = OperationHistory(self.queue.path)
                    for path in artifacts[job_id]:
                        try:
                            history.record_file(job_id, path)
                        except (OSError, ValueError) as exc:
                            # The queue result is intact; failed evidence is never fabricated.
                            self.finished.emit('Kanıt kaydedilemedi: ' + str(exc))
            self.finished.emit(job_id or '')
        except Exception as exc:
            self.finished.emit('HATA: ' + str(exc))


class OperationQueueDialog(QDialog):
    def __init__(self, app_id, parent=None, queue_path=None):
        super().__init__(parent)
        self.setWindowTitle('Ortak İşlem Kuyruğu')
        self.resize(800, 420)
        self.app_id = app_id
        self.queue = OperationQueue(queue_path or QUEUE_FILE)
        self._thread = None
        self._worker = None
        root = QVBoxLayout(self)
        # QDialog otherwise adopts a minimum size from the initial three-column
        # button grids.  On Windows, resize(600, ...) then silently stays wide,
        # so the responsive layout never reaches its single-column branch.
        # Let the table scroll horizontally instead of enforcing that minimum.
        root.setSizeConstraint(QLayout.SizeConstraint.SetNoConstraint)
        self.setMinimumSize(0, 0)
        root.setContentsMargins(12, 12, 12, 12)
        root.setSpacing(10)
        title = QLabel('Aktif işlemler ve kuyruk')
        title.setObjectName('releaseChooserHeading')
        root.addWidget(title)
        hint = QLabel('Kaynak kontrolü ve yerel test paketleri. Bu ekrandan imzalama veya yayın başlatılmaz.')
        hint.setObjectName('releaseChooserSubtitle')
        hint.setWordWrap(True)
        root.addWidget(hint)
        self.table = QTableWidget(0, 5)
        self.table.setObjectName('operationQueueTable')
        self.table.setHorizontalHeaderLabels(['Uygulama', 'İşlem', 'Durum', 'İlerleme', 'Hata'])
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Interactive)
        self.table.horizontalHeader().setStretchLastSection(True)
        for column, width in enumerate((145, 190, 120, 230, 180)):
            self.table.setColumnWidth(column, width)
        self.table.setHorizontalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)
        self.table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.table.setAlternatingRowColors(True)
        self.table.setWordWrap(False)
        self.table.setShowGrid(False)
        self.table.setSortingEnabled(False)
        self.table.verticalHeader().setDefaultSectionSize(34)
        self.table.verticalHeader().setVisible(False)
        self.table.setMinimumHeight(160)
        self.table.setMinimumWidth(0)
        root.addWidget(self.table, 1)
        enqueue_heading = QLabel('SIRAYA EKLE')
        enqueue_heading.setObjectName('queueGroupHeading')
        root.addWidget(enqueue_heading)
        controls = QGridLayout()
        self._enqueue_grid = controls
        self._enqueue_buttons = []
        self.add_button = QPushButton('Araç kontrolü ekle')
        self.add_button.clicked.connect(self.enqueue)
        self.add_button.setToolTip('Araç kontrolünü sıraya ekle')
        self._enqueue_buttons.append(self.add_button)
        self.source_button = QPushButton('Kaynak kontrolü ekle')
        self.source_button.clicked.connect(self.enqueue_source)
        self.source_button.setToolTip('Kaynak kontrolünü sıraya ekle')
        self._enqueue_buttons.append(self.source_button)
        self.package_button = QPushButton('Yerel test paketi ekle')
        self.package_button.setEnabled(app_id in VERIFIED_BUILD)
        self.package_button.clicked.connect(self.enqueue_package)
        self.package_button.setToolTip('İmzalama veya yayınlama yapmadan yerel test paketi hazırla')
        self._enqueue_buttons.append(self.package_button)
        root.addLayout(controls)
        manage_heading = QLabel('KUYRUĞU YÖNET')
        manage_heading.setObjectName('queueGroupHeading')
        root.addWidget(manage_heading)
        management = QGridLayout()
        self._management_grid = management
        self._management_buttons = []
        self.run_button = QPushButton('Sıradakini çalıştır')
        self.run_button.clicked.connect(self.run_next)
        self._management_buttons.append(self.run_button)
        self.cancel_button = QPushButton('Bekleyeni iptal et')
        self.cancel_button.clicked.connect(self.cancel_selected)
        self._management_buttons.append(self.cancel_button)
        self.retry_button = QPushButton('Kanıtla yeniden dene')
        self.retry_button.clicked.connect(self.retry_selected)
        self._management_buttons.append(self.retry_button)
        root.addLayout(management)
        self.evidence_heading = QLabel('İNCELEME VE KANITLAR')
        self.evidence_heading.setObjectName('queueGroupHeading')
        root.addWidget(self.evidence_heading)
        evidence_navigation = QGridLayout()
        self._evidence_grid = evidence_navigation
        self._evidence_buttons = []
        self.history_button = QPushButton("İşlem Geçmişi ve Kanıt Merkezi")
        self.history_button.clicked.connect(self.open_history)
        self._evidence_buttons.append(self.history_button)
        self.release_status_button = QPushButton("Sürüm Durumu ve Yayına Hazırlık")
        self.release_status_button.clicked.connect(self.open_release_status)
        self._evidence_buttons.append(self.release_status_button)
        root.addLayout(evidence_navigation)
        self._refresh_timer = QTimer(self)
        self._refresh_timer.setInterval(350)
        self._refresh_timer.timeout.connect(self.refresh)
        self.status = QLabel('')
        root.addWidget(self.status)
        self.queue.recover_interrupted()
        self._reflow_queue_groups()
        self.refresh()

    def use_embedded_navigation(self):
        """The main History section already exposes Records and Evidence tabs."""
        self.evidence_heading.hide()
        self.history_button.hide()
        self.release_status_button.hide()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if hasattr(self, '_enqueue_grid'):
            self._reflow_queue_groups()
            self._resize_queue_columns()

    def _resize_queue_columns(self):
        # Keep a practical minimum for text while fitting ordinary columns to
        # the viewport. The longest diagnostic stays horizontally scrollable.
        usable = max(500, self.table.viewport().width())
        for index, ratio in enumerate((0.16, 0.23, 0.16, 0.25)):
            self.table.setColumnWidth(index, max(100, int(usable * ratio)))

    def _reflow_queue_groups(self):
        """Flexible columns: never force a 320 px action into a narrow work area."""
        columns = 3 if self.width() >= 930 else 2 if self.width() >= 650 else 1
        if getattr(self, '_queue_columns', None) == columns:
            return
        self._queue_columns = columns
        for grid, buttons in ((self._enqueue_grid, self._enqueue_buttons),
                              (self._management_grid, self._management_buttons),
                              (self._evidence_grid, self._evidence_buttons)):
            for button in buttons:
                grid.removeWidget(button)
                button.setObjectName('queueResponsiveAction')
                button.setMinimumHeight(44)
                button.setMinimumWidth(0)
                button.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
            for index, button in enumerate(buttons):
                grid.addWidget(button, index // columns, index % columns)
            for column in range(3):
                grid.setColumnStretch(column, int(column < columns))

    def refresh(self):
        jobs = self.queue.list()
        self.table.setRowCount(len(jobs))
        self._ids = [j['id'] for j in jobs]
        for row, job in enumerate(jobs):
            progress = f"{job.get('progress', 0)}% · {job.get('detail') or (str(len(job['completed'])) + '/' + str(len(job['stages'])))}"
            if job['status'] == 'completed':
                progress = '100% · Tamamlandı'
            for col, value in enumerate((job['app'], job['operation'],
                                         STATUS_LABELS.get(job['status'], job['status']),
                                         progress, job.get('error') or '')):
                cell = QTableWidgetItem(str(value))
                cell.setToolTip(str(value))
                self.table.setItem(row, col, cell)
        self.status.setText(f'{len(jobs)} kayıt · Bekleyen: {sum(j["status"] == "queued" for j in jobs)}')

    def selected_id(self):
        row = self.table.currentRow()
        return self._ids[row] if 0 <= row < len(self._ids) else None

    def enqueue(self):
        try:
            self.queue.submit(self.app_id, 'tools-check', ['check-tools'])
            self.refresh()
        except ValueError as exc:
            QMessageBox.warning(self, 'Kuyruk', str(exc))

    def enqueue_source(self):
        self.queue.submit(self.app_id, 'source-check', ['source-and-version-check'])
        self.refresh()

    def enqueue_package(self):
        if self.app_id not in VERIFIED_BUILD:
            QMessageBox.warning(self, 'Paketleme', 'Bu uygulama için doğrulanmış paketleme tarifi yok.')
            return
        choice = QMessageBox.question(self, 'Yerel test paketi',
            'GitHub kaynakları geçici alınıp kontrol edilecek, yerel TEST paketi oluşturulacak. '
            'İmzalama veya yayınlama yapılmaz. Devam edilsin mi?',
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No)
        if choice == QMessageBox.StandardButton.Yes:
            self.queue.submit(self.app_id, 'local-test-package', ['source-check-and-local-package'])
            self.refresh()

    def run_next(self):
        if self._thread is not None:
            return
        self.run_button.setEnabled(False)
        self._refresh_timer.start()
        self._thread = QThread(self)
        self._worker = QueueWorker(self.queue)
        self._worker.moveToThread(self._thread)
        self._thread.started.connect(self._worker.run)
        self._worker.finished.connect(self._finished)
        self._worker.finished.connect(self._thread.quit)
        self._thread.finished.connect(self._worker.deleteLater)
        self._thread.finished.connect(self._thread.deleteLater)
        self._thread.finished.connect(self._cleanup)
        self._thread.start()

    def _finished(self, message):
        self.status.setText(message)
        self.refresh()

    def _cleanup(self):
        self._refresh_timer.stop()
        self._thread = None
        self._worker = None
        self.run_button.setEnabled(True)
        self.refresh()

    def cancel_selected(self):
        if not self.selected_id():
            return
        try:
            self.queue.cancel_queued(self.selected_id())
        except ValueError as exc:
            QMessageBox.warning(self, 'İptal edilemedi', str(exc))
        self.refresh()

    def retry_selected(self):
        if not self.selected_id():
            return
        choice = QMessageBox.question(self, 'Çıktı kontrolü',
            'Önceki denemeden kalan çıktıları ve yan etkileri ayrıca kontrol ettiniz mi? '
            'Evet yalnızca gerçekten kontrol ettiyseniz seçilmelidir.',
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No)
        if choice != QMessageBox.StandardButton.Yes:
            return
        try:
            self.queue.retry_from_start(self.selected_id(), evidence_checked=True)
        except ValueError as exc:
            QMessageBox.warning(self, 'Yeniden deneme engellendi', str(exc))
        self.refresh()

    def open_history(self):
        callback = getattr(self, 'embedded_history_callback', None)
        if callback:
            callback()
            return
        self._history_dialog = OperationHistoryDialog(self.queue.path, parent=self)
        self._history_dialog.show()

    def open_release_status(self):
        callback = getattr(self, 'embedded_release_callback', None)
        if callback:
            callback()
            return
        self._release_status_dialog = ReleaseStatusPanelDialog(self.queue.path, parent=self)
        self._release_status_dialog.show()

    def closeEvent(self, event):
        if self._thread is not None:
            event.ignore()
            QMessageBox.information(self, 'İşlem sürüyor', 'Kontrol tamamlanmadan bu pencere kapatılamaz.')
            return
        super().closeEvent(event)
