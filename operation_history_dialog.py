"""History browser for the shared operation queue."""
import json
from PySide6.QtWidgets import (QDialog, QVBoxLayout, QHBoxLayout, QTableWidget,
    QTableWidgetItem, QHeaderView, QPushButton, QLabel, QFileDialog, QMessageBox, QTextEdit)
from operation_history import OperationHistory
from operation_verified_evidence import VerifiedEvidence


class OperationHistoryDialog(QDialog):
    def __init__(self, queue_path, app_id=None, parent=None):
        super().__init__(parent)
        self.history = OperationHistory(queue_path)
        self.app_id = app_id
        self.setWindowTitle('İşlem Geçmişi ve Kanıt Merkezi')
        self.resize(920, 580)
        layout = QVBoxLayout(self)
        layout.addWidget(QLabel('SHA-256, doğrulanmış imza ve GitHub yayın kanıtları ayrı kaydedilir. Doğrulama imzalama/yayınlama yapmaz.'))
        self.table = QTableWidget(0, 5)
        self.table.setHorizontalHeaderLabels(['Uygulama', 'İşlem', 'Durum', 'Deneme', 'Son güncelleme'])
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        self.table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.table.itemSelectionChanged.connect(self.show_details)
        layout.addWidget(self.table)
        buttons = QHBoxLayout()
        refresh = QPushButton('Yenile')
        refresh.clicked.connect(self.refresh)
        buttons.addWidget(refresh)
        record = QPushButton('Seçili işleme dosya SHA-256 kanıtı ekle')
        record.clicked.connect(self.add_evidence)
        buttons.addWidget(record)
        sign = QPushButton('Ed25519 imzasını doğrula')
        sign.clicked.connect(self.verify_signature)
        buttons.addWidget(sign)
        remote = QPushButton('GitHub yayınını doğrula')
        remote.clicked.connect(self.verify_publication)
        buttons.addWidget(remote)
        layout.addLayout(buttons)
        self.details = QTextEdit()
        self.details.setReadOnly(True)
        layout.addWidget(self.details)
        self.refresh()

    def refresh(self):
        selected = self.selected_job()
        selected_id = selected['id'] if selected else None
        self._jobs = self.history.jobs(self.app_id)
        self.table.setRowCount(len(self._jobs))
        for i, job in enumerate(self._jobs):
            for col, value in enumerate((job['app'], job['operation'], job['status'],
                                         job['attempt'], job.get('updated_at', ''))):
                self.table.setItem(i, col, QTableWidgetItem(str(value)))
            if job['id'] == selected_id:
                self.table.selectRow(i)
        self.show_details()

    def selected_job(self):
        row = self.table.currentRow()
        jobs = getattr(self, '_jobs', [])
        return jobs[row] if 0 <= row < len(jobs) else None

    def show_details(self):
        job = self.selected_job()
        if not job:
            self.details.setPlainText('Geçmiş kaydını seçin.')
            return
        lines = [f"İş: {job['id']}", f"Uygulama: {job['app']}",
                 f"İşlem: {job['operation']}", f"Durum: {job['status']}",
                 f"İlerleme: {job.get('progress', 0)}% · {job.get('detail', '')}",
                 f"Aşamalar: {', '.join(job.get('completed', []))}",
                 f"Hata: {job.get('error') or 'Yok'}", '', 'Dosya kanıtları:']
        entries = self.history.evidence(job['id'])
        if not entries:
            lines.append('Henüz doğrulanmış dosya kaydı yok.')
        for entry in entries:
            scope = entry.get('scope', '')
            lines += [f"Kanıt türü: {scope}", f"Dosya: {entry.get('file', '')}",
                      f"SHA-256: {entry.get('sha256', '')}"]
            if scope == 'sha256-only-not-signature-or-publication':
                lines += [f"Boyut: {entry['size']} bayt",
                          f"Şu anki dosya: {'EŞLEŞİYOR' if self.history.verify_file(entry) else 'YOK / DEĞİŞMİŞ'}"]
            if scope == 'verified-ed25519-signature':
                lines.append('Ed25519 imzası doğrulandı (yayın kanıtı değil).')
            if scope == 'verified-remote-release':
                lines.append(f"GitHub: {entry['repository']} · {entry['tag']} · yayın kimliği {entry['release_id']}")
                lines.append('Taslak yayın' if entry['draft'] else 'Yayımlanmış sürüm')
            lines.append('')
        self.details.setPlainText('\n'.join(lines))

    def add_evidence(self):
        job = self.selected_job()
        if not job or job['status'] != 'completed':
            QMessageBox.warning(self, 'Kanıt', 'Tamamlanmış bir işlem seçin.')
            return
        path, _ = QFileDialog.getOpenFileName(self, 'SHA-256 hesaplanacak dosya')
        if not path:
            return
        try:
            self.history.record_file(job['id'], path)
        except (OSError, ValueError) as exc:
            QMessageBox.warning(self, 'Kanıt kaydedilemedi', str(exc))
        self.show_details()

    def verify_signature(self):
        job = self.selected_job()
        if not job or job['status'] != 'completed':
            QMessageBox.warning(self, 'Kanıt', 'Tamamlanmış bir işlem seçin.')
            return
        artifact, _ = QFileDialog.getOpenFileName(self, 'SHA-256 kaydı bulunan kurulum dosyasını seçin')
        if not artifact:
            return
        signature, _ = QFileDialog.getOpenFileName(self, 'İmza dosyası (64 bayt)')
        if not signature:
            return
        key, _ = QFileDialog.getOpenFileName(self, 'Önceden güvenilen Ed25519 PEM açık anahtarı')
        if not key:
            return
        try:
            VerifiedEvidence(self.history.queue.path).record_signature(job['id'], artifact, signature, key)
        except (OSError, ValueError) as exc:
            QMessageBox.warning(self, 'İmza doğrulanamadı', str(exc))
        self.show_details()

    def verify_publication(self):
        job = self.selected_job()
        if not job or job['status'] != 'completed':
            QMessageBox.warning(self, 'Kanıt', 'Tamamlanmış bir işlem seçin.')
            return
        artifact, _ = QFileDialog.getOpenFileName(self, 'SHA-256 kaydı bulunan yayın dosyasını seçin')
        if not artifact:
            return
        manifest, _ = QFileDialog.getOpenFileName(self, 'Onaylı yayın envanteri JSON', filter='JSON (*.json)')
        if not manifest:
            return
        try:
            with open(manifest, encoding='utf-8') as stream:
                data = json.load(stream)
            if not isinstance(data, dict):
                raise ValueError('Yayın envanteri JSON nesnesi olmalı')
            result = QMessageBox.question(self, 'GitHub doğrulaması',
                'GitHub yayın dosyaları yeniden indirilip SHA-256 karşılaştırılacak. Taslak yayını kontrol etmek için Hayır seçin; iptal etmek için İptal.',
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No | QMessageBox.StandardButton.Cancel,
                QMessageBox.StandardButton.Cancel)
            if result == QMessageBox.StandardButton.Cancel:
                return
            VerifiedEvidence(self.history.queue.path).record_publication(
                job['id'], artifact, data, draft=(result == QMessageBox.StandardButton.No))
        except (OSError, ValueError, KeyError, TypeError, json.JSONDecodeError) as exc:
            QMessageBox.warning(self, 'Yayın doğrulanamadı', str(exc))
        self.show_details()
