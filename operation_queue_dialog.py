"""Shared queue UI: explicitly allowlisted source checks and local TEST packaging.

Signing and publishing are not available here.
"""
from pathlib import Path

from PySide6.QtCore import QObject, QThread, Signal, Slot, QTimer
from PySide6.QtWidgets import (QDialog, QVBoxLayout, QHBoxLayout, QLabel,
                               QPushButton, QTableWidget, QTableWidgetItem,
                               QMessageBox, QHeaderView)
from common_operation_queue import OperationQueue
from queue_local_runner import registered_operations
from operation_history_dialog import OperationHistoryDialog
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
        root.addWidget(QLabel('Kaynak kontrolü ve yerel TEST paketi · imzalama ve yayın yapılmaz.'))
        self.table = QTableWidget(0, 5)
        self.table.setHorizontalHeaderLabels(['Uygulama', 'İşlem', 'Durum', 'İlerleme', 'Hata'])
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        self.table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        root.addWidget(self.table)
        controls = QHBoxLayout()
        self.add_button = QPushButton('Araç kontrolünü sıraya ekle')
        self.add_button.clicked.connect(self.enqueue)
        controls.addWidget(self.add_button)
        self.source_button = QPushButton('Kaynak kontrolünü sıraya ekle')
        self.source_button.clicked.connect(self.enqueue_source)
        controls.addWidget(self.source_button)
        self.package_button = QPushButton('Yerel TEST paketini sıraya ekle')
        self.package_button.setEnabled(app_id in VERIFIED_BUILD)
        self.package_button.clicked.connect(self.enqueue_package)
        controls.addWidget(self.package_button)
        self.run_button = QPushButton('Sıradaki güvenli işlemi çalıştır')
        self.run_button.clicked.connect(self.run_next)
        controls.addWidget(self.run_button)
        self.cancel_button = QPushButton('Bekleyeni iptal et')
        self.cancel_button.clicked.connect(self.cancel_selected)
        controls.addWidget(self.cancel_button)
        self.retry_button = QPushButton('Kanıt kontrolü sonrası yeniden dene')
        self.retry_button.clicked.connect(self.retry_selected)
        controls.addWidget(self.retry_button)
        root.addLayout(controls)
        self.history_button = QPushButton("İşlem Geçmişi ve Kanıt Merkezi")
        self.history_button.clicked.connect(self.open_history)
        root.addWidget(self.history_button)
        self.release_status_button = QPushButton("Sürüm Durumu ve Yayına Hazırlık")
        self.release_status_button.clicked.connect(self.open_release_status)
        root.addWidget(self.release_status_button)
        self._refresh_timer = QTimer(self)
        self._refresh_timer.setInterval(350)
        self._refresh_timer.timeout.connect(self.refresh)
        self.status = QLabel('')
        root.addWidget(self.status)
        self.queue.recover_interrupted()
        self.refresh()

    def refresh(self):
        jobs = self.queue.list()
        self.table.setRowCount(len(jobs))
        self._ids = [j['id'] for j in jobs]
        for row, job in enumerate(jobs):
            progress = f"{job.get('progress', 0)}% · {job.get('detail') or (str(len(job['completed'])) + '/' + str(len(job['stages'])))}"
            if job['status'] == 'completed':
                progress = '100% · Tamamlandı'
            for col, value in enumerate((job['app'], job['operation'], job['status'],
                                         progress, job.get('error') or '')):
                self.table.setItem(row, col, QTableWidgetItem(str(value)))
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
