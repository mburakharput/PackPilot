"""Compact shared Windows evidence workflow. No installer execution or publishing."""
import json
from pathlib import Path
from PySide6.QtWidgets import (QDialog, QVBoxLayout, QHBoxLayout, QLabel, QPushButton,
    QFileDialog, QMessageBox, QTableWidget, QTableWidgetItem, QHeaderView, QTextEdit, QApplication, QGridLayout, QWidget, QSizePolicy, QCheckBox)
from windows_test_workspace import create_session, read_session, verify_session
from common_windows_test_center import LABELS
from windows_install_test_gate import CHECKS
from windows_test_plan import load_plan
from windows_test_executor import execute
from PySide6.QtCore import QThread, Signal


class CommandWorker(QThread):
    completed = Signal(object)
    failed = Signal(str)

    def __init__(self, artifact, receipt, steps, output, parent=None):
        super().__init__(parent)
        self.artifact, self.receipt, self.steps, self.output = artifact, receipt, steps, output

    def run(self):
        try:
            self.completed.emit(execute(self.artifact, self.receipt, self.steps, self.output, confirmed=True))
        except Exception as exc:
            self.failed.emit(str(exc))


class IndependentTestWorker(QThread):
    completed = Signal(object)
    failed = Signal(str)

    def __init__(self, artifact, receipt, profile, parent):
        super().__init__(parent)
        self.artifact = artifact
        self.receipt = receipt
        self.profile = profile

    def run(self):
        from independent_windows_test import run
        try:
            self.completed.emit(run(self.artifact, self.receipt, self.profile))
        except Exception as exc:
            self.failed.emit(str(exc))



class WindowsTestCenterDialog(QDialog):
    release_requested = Signal(str, object)
    independent_profile_changed = Signal(str)
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle('Windows Kurulum ve Güncelleme Test Merkezi')
        self.resize(820, 590)
        self.paths = {}
        self._linked_setup = None
        self.worker = None
        self._verified_evidence = None
        self.independent_profile = ''
        layout = QVBoxLayout(self)
        intro = QLabel('Önce Setup dosyasını ve ona ait paket kaydını seçin. Test oturumu oluşturmak kurulumu başlatmaz. Yerel test komutları yalnız açık onayla çalıştırılır.')
        intro.setWordWrap(True)
        layout.addWidget(intro)
        file_grid = QGridLayout()
        file_grid.setHorizontalSpacing(14)
        file_grid.setVerticalSpacing(5)
        self.extra_files = QWidget()
        extra_grid = QGridLayout(self.extra_files)
        extra_grid.setContentsMargins(0, 0, 0, 0)
        extra_grid.setHorizontalSpacing(14)
        extra_grid.setVerticalSpacing(8)
        self.extra_files_toggle = QCheckBox('Ek doğrulama dosyaları · test tarifi, bağımsız kanıt ve imza')
        self.extra_files_toggle.toggled.connect(self.extra_files.setVisible)
        for field_index, (key, label, filter_text) in enumerate((
            ('artifact', 'Kurulum EXE', 'EXE (*.exe)'),
            ('receipt', 'Paket kaydı (JSON)', 'JSON (*.json)'),
            ('evidence', 'Bağımsız Windows test kanıtı', 'JSON (*.json)'),
            ('signature', 'Kanıt imzası', 'Tüm dosyalar (*)'),
            ('test_key', 'Güvenilir test açık anahtarı', 'Tüm dosyalar (*)'),
            ('plan', 'Yerel test komut tarifi', 'JSON (*.json)'),
        )):
            line = QHBoxLayout()
            button = QPushButton(label + ' seç')
            button.clicked.connect(lambda _, k=key, f=filter_text: self.pick(k, f))
            status = QLabel('Seçilmedi')
            status.setWordWrap(True)
            line.addWidget(button)
            line.addWidget(status, 1)
            if field_index < 2:
                file_grid.addLayout(line, 0, field_index)
            else:
                extra_grid.addLayout(line, (field_index - 2) // 2, (field_index - 2) % 2)
            self.paths[key] = (None, status)
        layout.addLayout(file_grid)
        layout.addWidget(self.extra_files_toggle)
        layout.addWidget(self.extra_files)
        self.extra_files.hide()
        self.table = QTableWidget(len(CHECKS), 2)
        self.table.setHorizontalHeaderLabels(['Windows testi', 'Durum'])
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        for row, key in enumerate(CHECKS):
            self.table.setItem(row, 0, QTableWidgetItem(LABELS[key]))
            self.table.setItem(row, 1, QTableWidgetItem('Çalıştırılmadı'))
        self.table.setMinimumHeight(170)
        self.table.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        layout.addWidget(self.table, 3)
        self.action_grid = QGridLayout()
        self.action_grid.setContentsMargins(0, 12, 0, 6)
        self.action_grid.setHorizontalSpacing(8)
        self.action_grid.setVerticalSpacing(8)
        self.action_buttons = []
        for title, method in (('Test oturumu oluştur', self.prepare),
                              ('Kayıtlı oturumu aç', self.open_session),
                              ('İmzalı kanıtı doğrula', self.check_evidence)):
            button = QPushButton(title)
            button.clicked.connect(method)
            self.action_buttons.append(button)
        self.run_button = QPushButton('Onayla ve yerel test komutlarını çalıştır')
        self.run_button.clicked.connect(self.run_commands)
        self.action_buttons.append(self.run_button)
        self.independent_button = QPushButton('Bağımsız Windows testini çalıştır')
        self.independent_button.clicked.connect(self.start_independent)
        self.action_buttons.append(self.independent_button)
        self.independent_settings = QPushButton('Bağımsız test ortamını seç…')
        self.independent_settings.clicked.connect(self.select_independent_profile)
        extra_grid.addWidget(self.independent_settings, 2, 0, 1, 2)
        layout.addLayout(self.action_grid)
        self.release_button = QPushButton('Bu paketle yayın hazırlığına dön')
        self.release_button.clicked.connect(self._continue_release)
        self.release_button.hide()
        layout.addWidget(self.release_button)
        self._reflow_action_buttons()
        self.details = QTextEdit()
        self.details.setReadOnly(True)
        self.details.setPlainText('1. Setup ve paket kaydını seçin.\n2. Test oturumu oluşturun veya kayıtlı oturumu açın.\n3. Yerel test için Ek doğrulama dosyaları bölümünden test tarifini seçin.\nİmzalı bağımsız kanıt ayrı değerlendirilir; bu ekran yayın yapmaz.')
        self.details.setMinimumHeight(60)
        layout.addWidget(self.details, 1)

    def _reflow_action_buttons(self):
        if not hasattr(self, 'action_buttons'):
            return
        columns = 4 if self.width() >= 1100 else 2 if self.width() >= 650 else 1
        for index, button in enumerate(self.action_buttons):
            self.action_grid.removeWidget(button)
            self.action_grid.addWidget(button, index // columns, index % columns)
        for column in range(4):
            self.action_grid.setColumnStretch(column, 1 if column < columns else 0)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._reflow_action_buttons()

    def pick(self, key, filter_text):
        filename, _ = QFileDialog.getOpenFileName(self, 'Dosya seç', '', filter_text)
        if filename:
            if key == 'artifact':
                self.use_setup(filename)
            else:
                self.set_file(key, filename)
                if key == 'receipt':
                    self.release_button.setVisible(self._linked_setup == (self.paths['artifact'][0], filename))

    def set_file(self, key, filename):
        if self.paths[key][0] != filename:
            self._verified_evidence = None
        _, label = self.paths[key]
        self.paths[key] = (filename, label)
        label.setText(Path(filename).name if filename else 'Seçilmedi')
        label.setToolTip(filename or '')

    def use_setup(self, filename):
        from release_from_result import setup_receipt_path

        filename = str(filename)
        self._linked_setup = None
        if self.paths['artifact'][0] != filename:
            for key in ('receipt', 'evidence', 'signature', 'test_key', 'plan'):
                self.set_file(key, None)
            for row in range(len(CHECKS)):
                self.table.item(row, 1).setText('Çalıştırılmadı')
        self.set_file('artifact', filename)
        try:
            _, receipt = setup_receipt_path(filename)
        except (OSError, ValueError):
            self.release_button.hide()
            self.details.setPlainText('Setup seçildi. İlgili paket kaydını seçin.')
        else:
            self.set_file('receipt', str(receipt))
            self._linked_setup = (filename, str(receipt))
            self.release_button.show()
            self.details.setPlainText('Setup ve paket kaydı seçildi. Test oturumu oluşturabilirsiniz.')

    def _continue_release(self):
        if self._linked_setup and self._linked_setup == tuple(self.paths[key][0] for key in ('artifact', 'receipt')):
            self.release_requested.emit(self._linked_setup[0], self._verified_evidence or {})

    def select_independent_profile(self):
        from independent_windows_test import load_profile

        filename, _ = QFileDialog.getOpenFileName(self, 'Bağımsız Windows test ortamı', '', 'Test ortamı profili (*.json)')
        if not filename:
            return False
        try:
            load_profile(filename)
        except (OSError, ValueError, KeyError, TypeError) as exc:
            QMessageBox.warning(self, 'Test ortamı doğrulanamadı', str(exc))
            return False
        self.independent_profile = filename
        self.independent_profile_changed.emit(filename)
        return True

    def start_independent(self, *, return_to_release=False):
        from independent_windows_test import load_profile

        if self.worker is not None and self.worker.isRunning():
            return
        try:
            artifact, receipt = self.required('artifact', 'receipt')
            if not self.independent_profile and not self.select_independent_profile():
                return
            endpoint, _, _ = load_profile(self.independent_profile)
            if QMessageBox.question(self, 'Bağımsız Windows testi',
                    f'{Path(artifact).name} dosyası {endpoint.netloc} test ortamına gönderilsin mi?',
                    QMessageBox.Yes | QMessageBox.No, QMessageBox.No) != QMessageBox.Yes:
                return
            self.worker = IndependentTestWorker(artifact, receipt, self.independent_profile, self)
            self.worker.return_to_release = return_to_release
            self.worker.completed.connect(self.independent_completed)
            self.worker.failed.connect(self.commands_failed)
            self.worker.finished.connect(lambda: self.setEnabled(True))
            self.details.setPlainText('Setup bağımsız Windows ortamında test ediliyor.')
            self.setEnabled(False)
            self.worker.start()
        except (OSError, ValueError, KeyError, TypeError) as exc:
            QMessageBox.warning(self, 'Bağımsız test başlatılamadı', str(exc))

    def independent_completed(self, result):
        if (self.worker.artifact, self.worker.receipt) != tuple(
                self.paths[key][0] for key in ('artifact', 'receipt')):
            return
        for key, value in result.items():
            self.set_file(key, value)
        self._verified_evidence = result
        for row in range(len(CHECKS)):
            self.table.item(row, 1).setText('İmzalı kanıt doğrulandı')
        self.details.setPlainText('Bağımsız Windows test kanıtı doğrulandı. Aynı Setup ile yayın hazırlığına dönebilirsiniz.')
        if self.worker.return_to_release:
            self._continue_release()

    def required(self, *keys):
        paths = [self.paths[k][0] for k in keys]
        if any(not p for p in paths):
            raise ValueError('Önce gerekli dosyaların tamamını seçin: ' + ', '.join(keys))
        return paths

    def prepare(self):
        try:
            artifact, receipt = self.required('artifact', 'receipt')
            if (artifact, receipt) == self._linked_setup:
                from windows_test_workspace import resume_package_session
                session, target = resume_package_session(artifact, receipt)
            else:
                target, _ = QFileDialog.getSaveFileName(self, 'Yeni oturum kaydı', '', 'JSON (*.json)')
                if not target:
                    return
                session = create_session(artifact, receipt, target)
            self.show_session(session)
            self.details.setPlainText(f'Test oturumu hazır · {target}\nWindows testleri çalıştırılmayı bekliyor.')
        except Exception as exc:
            QMessageBox.warning(self, 'Oturum oluşturulamadı', str(exc))

    def open_session(self):
        target, _ = QFileDialog.getOpenFileName(self, 'Test oturumu aç', '', 'JSON (*.json)')
        if not target:
            return
        try:
            session = read_session(target)
            self.show_session(session)
            self.details.setPlainText('Oturum: ' + session['session_id'] + '\nPaket SHA-256: ' + session['artifact_sha256'] + '\nBağımsız test onayı yok.')
        except Exception as exc:
            QMessageBox.warning(self, 'Oturum okunamadı', str(exc))

    def show_session(self, session):
        for row, key in enumerate(CHECKS):
            self.table.item(row, 1).setText('Çalıştırılmadı')

    def check_evidence(self):
        try:
            artifact, receipt, evidence, signature, key = self.required('artifact', 'receipt', 'evidence', 'signature', 'test_key')
            result = verify_session(artifact, receipt, evidence, signature, key)
            self._verified_evidence = {'evidence': evidence, 'signature': signature, 'test_key': key}
            for row in range(len(CHECKS)):
                self.table.item(row, 1).setText('İmzalı kanıt doğrulandı')
            self.details.setPlainText('Bağımsız test kanıtı doğrulandı.\nOturum: ' + result['session_id']
                + '\nPaket SHA-256: ' + result['artifact_sha256']
                + '\nYayın yetkisi verilmedi. Yayın için ayrı onay gereklidir.')
        except Exception as exc:
            self._verified_evidence = None
            for row in range(len(CHECKS)):
                self.table.item(row, 1).setText('Doğrulanmadı')
            self.details.setPlainText('Doğrulama başarısız: ' + str(exc))
            QMessageBox.warning(self, 'İmzalı kanıt doğrulanamadı', str(exc))

    def run_commands(self):
        if self.worker is not None and self.worker.isRunning():
            return
        try:
            artifact, receipt_path, plan_path = self.required('artifact', 'receipt', 'plan')
            from windows_test_workspace import load_receipt
            receipt = load_receipt(receipt_path, artifact)
            steps = load_plan(plan_path, artifact, receipt)
            summary = '\n'.join(f"{step['check']}: {' '.join(step['command'])}" for step in steps)
            response = QMessageBox.question(self, 'Windows test komutları için onay',
                'Bu komutlar bilgisayarınızda değişiklik yapabilir.\n\n' + summary +
                '\n\nKomutları çalıştırmayı açıkça onaylıyor musunuz?',
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No)
            if response != QMessageBox.StandardButton.Yes:
                return
            target, _ = QFileDialog.getSaveFileName(self, 'Yeni komut çalıştırma kaydı', '', 'JSON (*.json)')
            if not target:
                return
            if Path(target).exists():
                raise FileExistsError('Mevcut kayıt üzerine yazılamaz')
            self.worker = CommandWorker(artifact, receipt, steps, target, self)
            self.worker.completed.connect(self.commands_completed)
            self.worker.failed.connect(self.commands_failed)
            self.worker.finished.connect(lambda: self.run_button.setEnabled(True))
            self.run_button.setEnabled(False)
            self.details.setPlainText('Yerel Windows komutları çalışıyor. Bu sonuç bağımsız test kanıtı değildir.')
            self.worker.start()
        except Exception as exc:
            QMessageBox.warning(self, 'Komutlar başlatılamadı', str(exc))

    def commands_completed(self, result):
        for row, key in enumerate(CHECKS):
            entry = result['checks'].get(key)
            if entry:
                status = {'command_succeeded': 'Komut başarılı (ölçüm yok)', 'command_failed': 'Komut başarısız', 'observations_passed': 'Dosya ölçümleri geçti (bağımsız değil)', 'observations_failed': 'Dosya ölçümü başarısız'}.get(entry['status'], 'Bilinmeyen durum')
                self.table.item(row, 1).setText(status)
        self.details.setPlainText('Komut yürütme tamamlandı. Bağımsız test kanıtı yok; yayın izni verilmedi.\n' +
            json.dumps(result['checks'], ensure_ascii=False, indent=2))

    def commands_failed(self, message):
        self.details.setPlainText('Komut yürütme başlatılamadı: ' + message + '\nYayın izni verilmedi.')

    def closeEvent(self, event):
        if self.worker is not None and self.worker.isRunning():
            QMessageBox.warning(self, 'Devam eden test', 'Test komutları çalışırken pencere kapatılamaz.')
            event.ignore()
            return
        super().closeEvent(event)
