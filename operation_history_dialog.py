"""History browser for the shared operation queue."""
from action_layout import ActionGridLayout
import json
from PySide6.QtWidgets import (QDialog, QVBoxLayout, QHBoxLayout, QTableWidget,
    QTableWidgetItem, QHeaderView, QPushButton, QLabel, QFileDialog, QMessageBox, QTextEdit)
from operation_history import OperationHistory
from operation_verified_evidence import VerifiedEvidence

STATUS_LABELS = {
    'completed': 'Tamamlandı', 'failed': 'Başarısız',
    'running': 'Çalışıyor', 'queued': 'Sırada',
    'cancelled': 'Durduruldu', 'interrupted': 'Yarım kaldı',
    'skipped': 'Atlandı', 'waiting': 'Bekliyor',
}


class OperationHistoryDialog(QDialog):
    def __init__(self, queue_path, app_id=None, parent=None):
        super().__init__(parent)
        self.history = OperationHistory(queue_path)
        self.app_id = app_id
        self.setWindowTitle('İşlem Geçmişi ve Kanıt Merkezi')
        self.resize(920, 580)
        layout = QVBoxLayout(self)
        introduction = QLabel('Kayıtlı sonuçları ve doğrulanmış kanıtları inceleyin. Bu ekran imzalama veya yayınlama başlatmaz.')
        introduction.setObjectName('releaseChooserSubtitle')
        introduction.setWordWrap(True)
        layout.addWidget(introduction)
        self.table = QTableWidget(0, 5)
        self.table.setObjectName('operationHistoryTable')
        self.table.setAlternatingRowColors(True)
        self.table.setShowGrid(False)
        self.table.verticalHeader().setDefaultSectionSize(34)
        self.table.verticalHeader().setVisible(False)
        self.table.setWordWrap(False)
        self.table.setHorizontalScrollMode(QTableWidget.ScrollMode.ScrollPerPixel)
        self.table.setHorizontalHeaderLabels(['Uygulama', 'İşlem', 'Durum', 'Deneme', 'Son güncelleme'])
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        self.table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.table.itemSelectionChanged.connect(self.show_details)
        layout.addWidget(self.table)
        self.view_hint = QLabel('')
        self.view_hint.setWordWrap(True)
        layout.addWidget(self.view_hint)
        buttons = ActionGridLayout()
        refresh = QPushButton('Yenile')
        refresh.clicked.connect(self.refresh)
        buttons.addWidget(refresh)
        copy_log = QPushButton('İşlem günlüğünü kopyala')
        copy_log.clicked.connect(self.copy_selected_log)
        buttons.addWidget(copy_log)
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
        self.evidence_buttons = (record, sign, remote)
        self.details = QTextEdit()
        self.details.setReadOnly(True)
        layout.addWidget(self.details)
        self.refresh()

    def set_view(self, mode):
        evidence = mode == 'evidence'
        self.view_hint.setText(
            'Seçili işin dosya, imza ve uzak yayın kanıtlarını ayrı ayrı inceleyin.' if evidence else
            'Geçmiş işlemler ve sonuçları. Kayıtlı başarı, yeni kaynak için test kanıtı değildir.')
        for button in self.evidence_buttons:
            button.setVisible(evidence)
        self.details.setMinimumHeight(160 if evidence else 90)

    def refresh(self):
        selected = self.selected_job()
        selected_id = selected['id'] if selected else None
        self._jobs = self.history.jobs(self.app_id)
        self.table.setRowCount(len(self._jobs))
        for i, job in enumerate(self._jobs):
            for col, value in enumerate((job['app'], job['operation'], STATUS_LABELS.get(job['status'], job['status']),
                                         job['attempt'], job.get('updated_at', ''))):
                self.table.setItem(i, col, QTableWidgetItem(str(value)))
            if job['id'] == selected_id:
                self.table.selectRow(i)
        if selected_id is None and self._jobs:
            self.table.selectRow(0)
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
                 f"İşlem: {job['operation']}", f"Durum: {STATUS_LABELS.get(job['status'], job['status'])}",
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
        try:
            log = self.history.read_log(job['id'])
        except (OSError, ValueError, UnicodeError) as exc:
            log = 'Günlük okunamadı: ' + str(exc)
        # Keep the Qt text widget responsive even for multi-megabyte pip/build logs.
        preview = ('[Görüntüleme sınırı: günlüğün son 120.000 karakteri gösteriliyor; '
                   'tamamını kopyalamak için İşlem günlüğünü kopyala düğmesini kullanın.]\n'
                   + log[-120_000:]) if log is not None and len(log) > 120_000 else log
        lines.extend(['', 'İşlem günlüğü:', preview if preview is not None else
                      'Bu işlem için ayrıntılı günlük kaydedilmemiş (eski kayıt).'])
        self.details.setPlainText('\n'.join(lines))

    def copy_selected_log(self):
        from PySide6.QtWidgets import QApplication
        job = self.selected_job()
        if job is None:
            return
        try:
            log = self.history.read_log(job['id'])
        except (OSError, ValueError, UnicodeError) as exc:
            QMessageBox.warning(self, 'İşlem günlüğü', str(exc))
            return
        if log is None:
            QMessageBox.information(self, 'İşlem günlüğü', 'Bu işlem için kayıtlı günlük bulunmuyor.')
            return
        QApplication.clipboard().setText(log)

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
