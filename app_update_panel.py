"""Background in-app update check; no installation or trust enrollment here."""
from pathlib import Path
import sys
import time
from PySide6.QtCore import QThread, Signal, QTimer
from PySide6.QtWidgets import QWidget, QVBoxLayout, QLabel, QPushButton, QFileDialog, QMessageBox


class UpdateWorker(QThread):
    completed = Signal(object, str)

    def __init__(self, root, candidate=None, parent_directory=None, parent=None):
        super().__init__(parent)
        self.root, self.candidate, self.parent_directory = root, candidate, parent_directory

    def run(self):
        from secure_update import check, stage
        try:
            current = (self.root / 'VERSION.txt').read_text(encoding='utf-8').strip()
            policy = self.root / 'update-policy.json'
            result = (check(policy, current) if self.candidate is None else
                      stage(policy, current, self.parent_directory, self.candidate))
            self.completed.emit(result, '')
        except Exception as exc:
            self.completed.emit(None, str(exc))


class AppUpdatePanel(QWidget):
    status_changed = Signal(str)

    def _set_status(self, message):
        self.status.setText(message)
        self.status_changed.emit(message)

    def __init__(self, root, parent=None):
        super().__init__(parent)
        self.root = Path(root)
        self.worker = None
        self.candidate = None
        self.operation = None
        self.staged_directory = None
        self.pending_install = None
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(QLabel('PackPilot güncellemeleri'))
        self.status = QLabel('Güncelleme kontrolü için kurulumla gelen bağımsız güven politikası gerekir.')
        self.status.setWordWrap(True)
        layout.addWidget(self.status)
        self.check_button = QPushButton('Güncellemeleri Denetle')
        self.check_button.clicked.connect(self.check)
        layout.addWidget(self.check_button)
        self.download_button = QPushButton('Doğrulanmış Güncellemeyi İndir')
        self.download_button.setEnabled(False)
        self.download_button.clicked.connect(self.download)
        layout.addWidget(self.download_button)
        self.install_button = QPushButton('Doğrula ve Güncellemeyi Kur…')
        self.install_button.setEnabled(False)
        self.install_button.clicked.connect(self.install)
        layout.addWidget(self.install_button)
        self.ready_timer = QTimer(self)
        self.ready_timer.setInterval(250)
        self.ready_timer.timeout.connect(self._wait_for_helper)
        self.startup_check_timer = QTimer(self)
        self.startup_check_timer.setSingleShot(True)
        self.startup_check_timer.setInterval(1500)
        self.startup_check_timer.timeout.connect(self.automatic_check)
        # Check once per start, only when an independently installed trust root exists.
        self.startup_check_timer.start()

    def automatic_check(self):
        if (self.root / 'update-policy.json').is_file():
            self.check()
        else:
            self._set_status('Otomatik güncelleme kapalı: kurulum güven politikası henüz tanıtılmamış.')

    def check(self):
        if self.worker is not None or self.pending_install is not None:
            return
        self.candidate = None
        self.staged_directory = None
        self.install_button.setEnabled(False)
        self.download_button.setEnabled(False)
        if not (self.root / 'update-policy.json').is_file():
            self._set_status('Güncelleme denetlenemedi: güvenilir yayın deposu ve imza anahtarı henüz tanıtılmamış.')
            return
        self._start('check')

    def download(self):
        if self.worker is not None or self.candidate is None or self.pending_install is not None:
            return
        target = QFileDialog.getExistingDirectory(self, 'Güncelleme indirme klasörünü seçin')
        if target:
            self._start('download', target)

    def _start(self, operation, target=None):
        self.operation = operation
        self._set_status('İmza ve sürüm bilgileri denetleniyor…' if operation == 'check'
                            else 'Güncelleme indiriliyor; dosya özeti doğrulanacak…')
        self.check_button.setEnabled(False)
        self.download_button.setEnabled(False)
        self.install_button.setEnabled(False)
        worker = UpdateWorker(self.root, self.candidate if operation == 'download' else None,
                              target, self)
        self.worker = worker
        worker.completed.connect(self._completed)
        worker.finished.connect(self._finished)
        worker.start()

    def _completed(self, result, error):
        if error:
            self.candidate = None
            self.staged_directory = None
            self._set_status('Güncelleme durduruldu: ' + error)
        elif self.operation == 'download':
            self.staged_directory = Path(result)
            self._set_status('İmza ve SHA-256 doğrulandı: ' + str(result) +
                '. Kurulum için ayrı onay gerekir; Setup başlatılmadan önce yeniden doğrulanacak.')
        elif result is None:
            self._set_status('Güvenilir yayın deposunda daha yeni kararlı sürüm bulunamadı.')
        else:
            self.candidate = result
            self._set_status('İmzası doğrulanmış yeni sürüm: ' + result['manifest']['version'])

    def _finished(self):
        finished = self.worker
        self.worker = None
        if finished is not None:
            finished.deleteLater()
        self.check_button.setEnabled(True)
        self.download_button.setEnabled(self.candidate is not None)
        self.install_button.setEnabled(bool(self.staged_directory) and bool(getattr(sys, 'frozen', False)))
        self.status_changed.emit(self.status.text())

    def install(self):
        if (self.worker is not None or self.pending_install is not None
                or self.staged_directory is None or not getattr(sys, 'frozen', False)):
            return
        host = self.window()
        if getattr(host, 'thread', None) is not None:
            self._set_status('Güncellemeyi kurmak için çalışan işlemin tamamlanmasını bekleyin.')
            return
        if QMessageBox.question(self, 'Doğrulanmış güncellemeyi kur',
                'İmzalı sürüm bilgisi ve Setup dosyası yeniden doğrulanacak. '
                'Windows kurulum ekranı açıldığında PackPilot kapanacak. Devam edilsin mi?',
                QMessageBox.Yes | QMessageBox.No, QMessageBox.No) != QMessageBox.Yes:
            return
        try:
            from secure_update import launch_setup
            current = (self.root / 'VERSION.txt').read_text(encoding='utf-8').strip()
            self.pending_install = launch_setup(self.root / 'update-policy.json', current,
                                                self.staged_directory, approved=True)
            self.install_button.setEnabled(False)
            self.check_button.setEnabled(False)
            self.download_button.setEnabled(False)
            self._set_status('Doğrulanmış Windows Setup başlatıldı; uygulama kapanıyor.')
            host.close()
        except Exception as exc:
            self.pending_install = None
            self._set_status('Kurulum başlamadı: ' + str(exc))

    def _wait_for_helper(self):
        # Compatibility for older callers; installation now launches standard Setup.
        self.ready_timer.stop()
