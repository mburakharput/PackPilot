"""Read-only release evidence overview for every app in the shared queue."""
from PySide6.QtWidgets import (QDialog, QVBoxLayout, QLabel, QPushButton,
    QTableWidget, QTableWidgetItem, QHeaderView, QTextEdit)
from common_release_lifecycle import lifecycle, STEPS


class ReleaseStatusPanelDialog(QDialog):
    def __init__(self, queue_path, parent=None):
        super().__init__(parent)
        self.queue_path = queue_path
        self.setWindowTitle('Ortak Sürüm Yaşam Döngüsü ve Kanıt Durumu')
        self.resize(1080, 640)
        layout = QVBoxLayout(self)
        layout.addWidget(QLabel('Salt okunur kanıt özeti. Bu ekran imzalama, yayın veya yayın onayı vermez.'))
        self.table = QTableWidget(0, 7)
        self.table.setHorizontalHeaderLabels(['Uygulama', 'Kaynak', 'Test', 'Paket', 'İmza', 'Yayın', 'Son durum'])
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        self.table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.table.itemSelectionChanged.connect(self.details_for_selection)
        layout.addWidget(self.table)
        button = QPushButton('Kanıt durumunu yenile')
        button.clicked.connect(self.refresh)
        layout.addWidget(button)
        self.details = QTextEdit()
        self.details.setReadOnly(True)
        layout.addWidget(self.details)
        self.refresh()

    def refresh(self):
        self.records = lifecycle(self.queue_path)
        self.table.setRowCount(len(self.records))
        for row, record in enumerate(self.records):
            labels = (record['app'], *(record['steps'][step] for step in STEPS), record['last_status'])
            for col, label in enumerate(labels):
                self.table.setItem(row, col, QTableWidgetItem(label))
        self.details_for_selection()

    def details_for_selection(self):
        row = self.table.currentRow()
        if row < 0 or row >= len(self.records):
            self.details.setPlainText('Ayrıntıları görmek için bir uygulama seçin.')
            return
        item = self.records[row]
        self.details.setPlainText('Uygulama: ' + item['app'] + '\nSon işlem: ' + item['last_updated']
            + '\nTamamlanan işlem sayısı: ' + str(item['completed_jobs'])
            + '\n\nEksik / ayrıca kontrol edilecek:\n- ' + '\n- '.join(item['missing'])
            + '\n\nÖnerilen sonraki adım: ' + item['next_step']
            + '\n\nYayına hazır kararı: VERİLMEDİ. Bağımsız test, imza ve yayın onayı ayrıca gereklidir.')
