"""Background in-app update check; no installation or trust enrollment here."""
from runtime_version import installed_runtime_version
from pathlib import Path
import tempfile
import sys
import time
import threading
from PySide6.QtCore import QObject, QThread, Signal, QTimer
from PySide6.QtWidgets import QWidget, QVBoxLayout, QLabel, QPushButton, QMessageBox


class UpdateWorker(QThread):
    completed = Signal(object, str)

    def __init__(self, root, candidate=None, parent_directory=None, parent=None):
        super().__init__(parent)
        self.root, self.candidate, self.parent_directory = root, candidate, parent_directory

    def run(self):
        from secure_update import check, stage
        try:
            current = installed_runtime_version(self.root)
            policy = self.root / 'update-policy.json'
            result = (check(policy, current) if self.candidate is None else
                      stage(policy, current, self.parent_directory, self.candidate))
            self.completed.emit(result, '')
        except Exception as exc:
            self.completed.emit(None, str(exc))


class DeltaPreviewWorker(QThread):
    """Background, read-only delta preview; leaves no staged files behind."""
    completed = Signal(object, str)

    def __init__(self, root, candidate, parent=None):
        super().__init__(parent)
        self.root, self.candidate = root, candidate

    def run(self):
        try:
            from delta_preflight import preview_delta_candidate
            current = installed_runtime_version(self.root)
            result = preview_delta_candidate(self.root / 'update-policy.json', current,
                                             self.candidate, self.root)
            self.completed.emit(result, '')
        except Exception as exc:
            self.completed.emit(None, str(exc))


class PassiveUpdateCheck(QObject):
    """Read-only startup/manual check. Daemon thread cannot hold the window open.

    It must never stage a download or launch a setup. Receiver destruction
    automatically disconnects Qt signals when closing the main window.
    """
    completed = Signal(object, str)
    finished = Signal()

    def __init__(self, root, parent=None):
        super().__init__(parent)
        self.root = root
        self._thread = None

    def start(self):
        self._thread = threading.Thread(target=self._run, daemon=True, name='packpilot-update-check')
        self._thread.start()

    def isRunning(self):
        # Pure read-only checks must never block main-window close.
        return False

    def _run(self):
        try:
            from secure_update import check
            current = installed_runtime_version(self.root)
            result = check(self.root / 'update-policy.json', current)
            if result is not None:
                # Delta discovery runs in this daemon thread; never block Qt UI.
                # Only the exact already-verified published release may advertise it.
                try:
                    from delta_release import inspect_delta_release
                    result['delta'] = inspect_delta_release(
                        self.root / 'update-policy.json', current, result,
                        result.get('release_assets', []), installed_root=self.root)
                except Exception as exc:
                    # An invalid advertised delta must never become selectable.
                    # Signed full Setup remains a separate, permitted option.
                    result['delta'] = None
                    result['delta_error'] = str(exc)
            self.completed.emit(result, '')
        except Exception as exc:
            try:
                self.completed.emit(None, str(exc))
            except RuntimeError:
                pass
        finally:
            try:
                self.finished.emit()
            except RuntimeError:
                pass


class DeltaStartupWorker(QObject):
    """Read-only recovery inventory off the Qt event loop."""
    completed = Signal(object)

    def __init__(self, root, parent=None):
        super().__init__(parent)
        self.root = root
        self._thread = None

    def start(self):
        self._thread = threading.Thread(target=self._run, daemon=True,
                                        name='packpilot-delta-recovery-inventory')
        self._thread.start()

    def _run(self):
        from delta_startup_status import startup_delta_status
        result = startup_delta_status(self.root)
        try:
            self.completed.emit(result)
        except RuntimeError:
            pass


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
        self.delta_candidate = None
        self.delta_recovery_blocked = True  # block until startup inventory finishes
        self.delta_startup_worker = None
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(QLabel('PackPilot güncellemeleri'))
        self.status = QLabel('Güncelleme kontrolü için kurulumla gelen bağımsız güven politikası gerekir.')
        self.status.setWordWrap(True)
        layout.addWidget(self.status)
        self.delta_recovery_notice = QLabel('')
        self.delta_recovery_notice.setWordWrap(True)
        self.delta_recovery_notice.hide()
        layout.addWidget(self.delta_recovery_notice)
        self.check_button = QPushButton('Güncellemeleri Denetle')
        self.check_button.clicked.connect(self.check)
        layout.addWidget(self.check_button)
        self.download_button = QPushButton('Doğrulanmış Güncellemeyi İndir')
        self.download_button.setEnabled(False)
        self.download_button.clicked.connect(self.download)
        layout.addWidget(self.download_button)
        self.delta_preview_button = QPushButton('Hızlı Güncellemeyi İndir ve Doğrula')
        self.delta_preview_button.setEnabled(False)
        self.delta_preview_button.clicked.connect(self.preview_delta)
        layout.addWidget(self.delta_preview_button)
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
        # Recovery inspection is read-only and asynchronous: never confirm
        # health or delete backups simply because the Qt window opened.
        self.delta_startup_worker = DeltaStartupWorker(self.root, self)
        self.delta_startup_worker.completed.connect(self._delta_startup_checked)
        self.delta_startup_worker.start()

    def _delta_startup_checked(self, result):
        self.delta_recovery_blocked = bool(result.get('blocked', True))
        message = str(result.get('message', ''))
        self.delta_recovery_notice.setText(message)
        self.delta_recovery_notice.setVisible(bool(message))
        if self.delta_recovery_blocked:
            self.delta_candidate = None
            self.delta_preview_button.setEnabled(False)
            self._set_status('Önceki hızlı güncelleme çözülmeden yeni delta işlemi engellendi.')

    def automatic_check(self):
        if (self.root / 'update-policy.json').is_file():
            self.check()
        else:
            self._set_status('Otomatik güncelleme kapalı: kurulum güven politikası henüz tanıtılmamış.')

    def check(self):
        if self.worker is not None or self.pending_install is not None:
            return
        self.candidate = None
        self.delta_candidate = None
        self.staged_directory = None
        self.delta_preview_button.setEnabled(False)
        self.install_button.setEnabled(False)
        self.download_button.setEnabled(False)
        if not (self.root / 'update-policy.json').is_file():
            self._set_status('Güncelleme denetlenemedi: güvenilir yayın deposu ve imza anahtarı henüz tanıtılmamış.')
            return
        self._start('check')

    def download(self):
        if self.worker is not None or self.candidate is None or self.pending_install is not None:
            return
        # No user-chosen download folder: the signed installer is staged only
        # inside the OS-managed temporary area, never in arbitrary user paths.
        self._start('download', Path(tempfile.gettempdir()) / 'PackPilot-Updates')

    def preview_delta(self):
        if (self.worker is not None or self.pending_install is not None
                or self.delta_candidate is None or self.delta_recovery_blocked):
            return
        self._start('delta-preview')

    def _start(self, operation, target=None):
        self.operation = operation
        self._set_status('İmza ve sürüm bilgileri denetleniyor…' if operation == 'check'
                            else 'Hızlı güncelleme geçici klasöre indiriliyor ve doğrulanıyor…'
                            if operation == 'delta-preview' else
                            'Güncelleme indiriliyor; dosya özeti doğrulanacak…')
        self.check_button.setEnabled(False)
        self.download_button.setEnabled(False)
        self.install_button.setEnabled(False)
        self.delta_preview_button.setEnabled(False)
        worker = (PassiveUpdateCheck(self.root, self) if operation == 'check' else
                  DeltaPreviewWorker(self.root, self.delta_candidate, self)
                  if operation == 'delta-preview' else
                  UpdateWorker(self.root, self.candidate, target, self))
        self.worker = worker
        worker.completed.connect(self._completed)
        worker.finished.connect(self._finished)
        worker.start()

    def _completed(self, result, error):
        if error:
            if self.operation == 'delta-preview':
                # Do not discard a separately validated full-Setup candidate.
                # A broken delta may never be installed, but the full installer
                # remains an independently authorized update method.
                self.delta_candidate = None
                self._set_status('Hızlı güncelleme doğrulanamadı: ' + error +
                                 '. Tam Setup güncellemesi kullanılabilir.')
            else:
                self.candidate = None
                self.delta_candidate = None
                self.staged_directory = None
                self._set_status('Güncelleme durduruldu: ' + error)
        elif self.operation == 'delta-preview':
            self._set_status('Hızlı güncelleme paketi doğrulandı: ' +
                str(result['base_version']) + ' → ' + str(result['version']) +
                ', ' + str(result['file_count']) + ' dosya. Geçici dosyalar temizlendi. '
                'Windows güvenli kurulum bağlantısı henüz etkin değil; tam Setup kullanılabilir.')
        elif self.operation == 'download':
            self.staged_directory = Path(result)
            self._set_status('İmza ve SHA-256 doğrulandı: ' + str(result) +
                '. Kurulum için ayrı onay gerekir; Setup başlatılmadan önce yeniden doğrulanacak.')
        elif result is None:
            self._set_status('Güvenilir yayın deposunda daha yeni kararlı sürüm bulunamadı.')
        else:
            self.candidate = result
            self.delta_candidate = result.get('delta')
            version = result['manifest']['version']
            if result.get('delta_error'):
                self._set_status('İmzalı tam Setup sürümü: ' + version +
                    '. Hızlı güncelleme kullanılamıyor: ' + result['delta_error'] +
                    '. Tam Setup seçeneği kullanılabilir.')
            elif result.get('delta'):
                self._set_status('İmzalı yeni sürüm: ' + version +
                    '. Hızlı güncelleme paketi doğrulandı; Windows uygulama bağlantısı henüz kapalı. '
                    'Güvenli tam Setup güncellemesi kullanılabilir.')
            else:
                self._set_status('İmzalı yeni sürüm: ' + version +
                    '. Hızlı güncelleme paketi yok; tam Setup kullanılabilir.')

    def _finished(self):
        finished = self.worker
        self.worker = None
        if finished is not None:
            finished.deleteLater()
        self.check_button.setEnabled(True)
        self.download_button.setEnabled(self.candidate is not None)
        self.delta_preview_button.setEnabled(self.delta_candidate is not None and
                                             not self.delta_recovery_blocked)
        self.install_button.setEnabled(bool(self.staged_directory) and bool(getattr(sys, 'frozen', False)))
        self.status_changed.emit(self.status.text())
        # The download button begins a single guided update flow. A fresh
        # explicit installation consent is still required after verification.
        if (self.operation == 'download' and self.staged_directory is not None
                and getattr(sys, 'frozen', False)):
            QTimer.singleShot(0, self.install)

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
                'Windows kurulum ekranı açıldığında PackPilot kapanacak. Kurulum başarıyla tamamlanırsa geçici dosyalar temizlenecek. Devam edilsin mi?',
                QMessageBox.Yes | QMessageBox.No, QMessageBox.No) != QMessageBox.Yes:
            return
        try:
            from secure_update import launch_managed_setup
            current = installed_runtime_version(self.root)
            self.pending_install = launch_managed_setup(self.root / 'update-policy.json', current,
                                                        self.staged_directory, approved=True)
            self.install_button.setEnabled(False)
            self.check_button.setEnabled(False)
            self.download_button.setEnabled(False)
            self._set_status('Doğrulanmış kurulum başlatılıyor. Kurulum başarıyla biterse geçici indirme dosyaları silinecek.')
            host.close()
        except Exception as exc:
            self.pending_install = None
            self._set_status('Kurulum başlamadı: ' + str(exc))

    def _wait_for_helper(self):
        # Compatibility for older callers; installation now launches standard Setup.
        self.ready_timer.stop()
