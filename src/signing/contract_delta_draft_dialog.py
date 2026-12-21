"""Qt review/approval dialog for a signed DELTA_ONLY draft.

No GitHub write is possible until the CLI has independently verified every
submitted evidence file and returned an exact target-bound approval phrase.
The same CLI independently rechecks the evidence before making a draft.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

from PySide6.QtCore import QProcess, Qt
from PySide6.QtWidgets import (QDialog, QVBoxLayout, QFormLayout, QHBoxLayout,
    QLabel, QLineEdit, QPushButton, QFileDialog, QMessageBox, QInputDialog,
    QPlainTextEdit, QScrollArea, QWidget, QComboBox)

ROOT = Path(__file__).resolve().parents[2]

FIELDS = (
    ('queue-file', 'Sözleşmeli iş kuyruğu (JSON)', 'file'),
    ('receipt-dir', 'Devir makbuzları klasörü', 'directory'),
    ('job-id', 'Sözleşmeli iş kimliği', 'text'),
    ('repository-id', 'Kayıtlı GitHub depo numarası', 'text'),
    ('capability', 'İmzalı güncelleme yeteneği', 'file'),
    ('capability-signature', 'Yetenek Ed25519 imzası', 'file'),
    ('public-key', 'Kayıtlı Ed25519 açık anahtarı', 'file'),
    ('installed-updater', 'Doğrulanan kurulu güncelleyici', 'file'),
    ('trust-profile', 'Önceden kayıtlı güven profili (JSON)', 'file'),
)


def draft_cli_command(values, *, approval=None, expected_app=None, executable=None, frozen=None):
    """Build argv without shell interpolation; require every evidence input."""
    if set(values) != {item[0] for item in FIELDS}:
        raise ValueError('Taslak için zorunlu kanıt alanları eksik veya fazla')
    args = []
    for name, _label, _kind in FIELDS:
        value = values[name]
        if not isinstance(value, str) or not value.strip() or '\0' in value:
            raise ValueError('Zorunlu taslak kanıtı eksik: ' + name)
        args.extend(('--' + name, value.strip()))
    if expected_app is not None:
        if not isinstance(expected_app, str) or not expected_app.strip():
            raise ValueError('Seçilen uygulama kimliği gerekli')
        args.extend(('--expected-app', expected_app.strip()))
    if approval is not None:
        if not isinstance(approval, str) or not approval:
            raise ValueError('Açık taslak onayı gerekli')
        args.extend(('--approve-draft', approval))
    executable = executable or sys.executable
    if frozen is None:
        frozen = bool(getattr(sys, 'frozen', False))
    return ([str(executable), '--packpilot-delta-draft', *args] if frozen else
            [str(executable), str(ROOT / 'src' / 'signing' / 'contract_delta_draft_cli.py'), *args])


class DeltaDraftDialog(QDialog):
    """Review-only QProcess, then an explicit approval handed to host worker."""
    def __init__(self, parent=None, *, expected_app='', active_job=False):
        super().__init__(parent)
        self.setWindowTitle('İmzalı Delta İşinden GitHub Taslağı')
        self.resize(650, 630)
        self.expected_app = expected_app
        self.process = None
        self.review = None
        self.command = None
        self._review_snapshot = None
        outer = QVBoxLayout(self)
        info = QLabel('Yalnızca tamamlanmış DELTA_ONLY sözleşmeli işlerden taslak oluşturulur. '
                      'Seçilen güven profili uygulama tarafından önceden kayıtlı olmalıdır. '
                      'Taslak oluşturmak herkese açık yayın yapmak değildir.')
        info.setWordWrap(True)
        outer.addWidget(info)
        area = QScrollArea(self)
        area.setWidgetResizable(True)
        content = QWidget()
        form = QFormLayout(content)
        form.setFieldGrowthPolicy(QFormLayout.AllNonFixedFieldsGrow)
        self.inputs = {}
        for key, title, kind in FIELDS:
            field = QLineEdit(content)
            field.setObjectName('deltaDraft_' + key.replace('-', '_'))
            field.textChanged.connect(self._invalidate_review)
            self.inputs[key] = field
            if kind == 'text':
                form.addRow(title, field)
            else:
                line = QHBoxLayout()
                line.setSpacing(6)
                line.addWidget(field, 1)
                choose = QPushButton('Seç…', content)
                choose.setMaximumWidth(86)
                choose.clicked.connect(lambda checked=False, k=key, t=title, d=kind: self._browse(k, t, d))
                line.addWidget(choose)
                form.addRow(title, line)
        outer.addWidget(area, 1)
        area.setWidget(content)
        # Queue discovery only preselects a candidate: CLI performs all trust checks.
        discovery = QHBoxLayout()
        self.find_jobs = QPushButton('Tamamlanan Delta İşlerini Bul', self)
        self.find_jobs.clicked.connect(self._discover_jobs)
        discovery.addWidget(self.find_jobs)
        self.job_candidates = QComboBox(self)
        self.job_candidates.setMinimumWidth(180)
        self.job_candidates.setToolTip('Bir iş seçin; birden fazla aday otomatik seçilmez.')
        self.job_candidates.currentIndexChanged.connect(self._choose_job)
        discovery.addWidget(self.job_candidates, 1)
        outer.addLayout(discovery)
        self.status = QLabel('Ön inceleme yapılmadı.')
        self.status.setWordWrap(True)
        outer.addWidget(self.status)
        self.details = QPlainTextEdit(self)
        self.details.setReadOnly(True)
        self.details.setMaximumHeight(100)
        self.details.setPlaceholderText('Taslak hedefi ve doğrulanan dosyalar burada gösterilecek.')
        outer.addWidget(self.details)
        buttons = QHBoxLayout()
        self.check = QPushButton('Ön İncele ve Doğrula', self)
        self.check.clicked.connect(self._start_review)
        buttons.addWidget(self.check)
        self.create = QPushButton('Onayla ve GitHub Taslağı Oluştur', self)
        self.create.setEnabled(False)
        self.create.clicked.connect(self._accept_approval)
        buttons.addWidget(self.create)
        cancel = QPushButton('Kapat', self)
        cancel.clicked.connect(self.reject)
        buttons.addWidget(cancel)
        outer.addLayout(buttons)
        self.inputs['queue-file'].setText(str(Path.home() / '.paketleme-merkezi-operation-queue.json'))
        if active_job:
            self.status.setText('Önce devam eden paketleme/yayın işlemini tamamlayın.')
            self.check.setEnabled(False)

    def _discover_jobs(self):
        from contract_delta_job_discovery import discover_delta_draft_jobs
        try:
            jobs = discover_delta_draft_jobs(
                self.inputs['queue-file'].text().strip(),
                self.inputs['receipt-dir'].text().strip() or None, app_id=self.expected_app)
        except (ValueError, OSError, TypeError) as exc:
            QMessageBox.warning(self, 'Delta işleri', str(exc))
            return
        self.job_candidates.blockSignals(True)
        self.job_candidates.clear()
        self.job_candidates.addItem('Doğrulanacak işi seçin…', '')
        for job in jobs:
            self.job_candidates.addItem(
                f"{job['base_version']} → {job['target_version']} · {job['job_id'][:8]}",
                {'job_id': job['job_id'], 'receipt_dir': job['receipt_dir']})
        self.job_candidates.blockSignals(False)
        self.status.setText(
            f'{len(jobs)} tamamlanmış delta iş adayı bulundu. '
            'Bağımsız imza doğrulaması için ayrıca Ön İncele çalıştırılmalı.'
            if jobs else 'Bu uygulama için doğrulanabilir tamamlanmış delta iş adayı bulunamadı.')

    def _choose_job(self, _index):
        job = self.job_candidates.currentData()
        if isinstance(job, dict) and job.get('job_id'):
            self.inputs['receipt-dir'].setText(job['receipt_dir'])
            self.inputs['job-id'].setText(job['job_id'])

    def _browse(self, key, title, kind):
        if kind == 'directory':
            chosen = QFileDialog.getExistingDirectory(self, title, str(Path.home()))
        else:
            chosen, _ = QFileDialog.getOpenFileName(self, title, str(Path.home()))
        if chosen:
            self.inputs[key].setText(chosen)

    def _values(self):
        return {key: field.text().strip() for key, field in self.inputs.items()}

    def _invalidate_review(self, *_args):
        self.review = None
        self._review_snapshot = None
        self.create.setEnabled(False)
        self.details.clear()

    def _start_review(self):
        if self.process is not None:
            return
        try:
            values = self._values()
            command = draft_cli_command(values, expected_app=self.expected_app)
        except ValueError as exc:
            QMessageBox.warning(self, 'Kanıt gerekli', str(exc))
            return
        self.status.setText('İmzalar ve iş kayıtları arka planda doğrulanıyor…')
        self.check.setEnabled(False)
        self.process = QProcess(self)
        self.process.setProgram(command[0])
        self.process.setArguments(command[1:])
        self.process.finished.connect(self._review_finished)
        self.process.errorOccurred.connect(self._review_error)
        self._review_snapshot = values
        self.process.start()

    def _review_error(self, _error):
        self.status.setText('Ön inceleme işlemi başlatılamadı.')

    def _review_finished(self, exit_code, _status):
        process = self.process
        self.process = None
        self.check.setEnabled(True)
        stdout = bytes(process.readAllStandardOutput()).decode('utf-8', errors='replace')
        stderr = bytes(process.readAllStandardError()).decode('utf-8', errors='replace')
        process.deleteLater()
        if exit_code != 0:
            self.status.setText('Taslak ön incelemesi reddedildi. Kanıt dosyalarını kontrol edin.')
            self.details.setPlainText(stderr[-1200:])
            return
        try:
            data = json.loads(stdout)
            if (not isinstance(data, dict) or data.get('status') != 'review_only'
                    or not isinstance(data.get('approval'), str)
                    or 'DELTA_ONLY' not in data['approval']
                    or not isinstance(data.get('repository'), str)
                    or not isinstance(data.get('tag'), str)
                    or not isinstance(data.get('assets'), list)
                    or len(data['assets']) != 3
                    or any(not isinstance(a, str) for a in data['assets'])):
                raise ValueError('Ön inceleme sonucu beklenen biçimde değil')
            if self._values() != self._review_snapshot:
                raise ValueError('Ön inceleme sırasında kanıt alanları değişti')
        except (ValueError, TypeError) as exc:
            self.status.setText('Geçersiz ön inceleme sonucu: ' + str(exc))
            return
        self.review = data
        self.status.setText('Ön inceleme başarılı. Taslak oluşturmak için ayrıca açık onay gerekir.')
        self.details.setPlainText('Depo: ' + data['repository'] + '\nEtiket: ' + data['tag'] +
                                  '\nDosyalar:\n' + '\n'.join(data['assets']))
        self.create.setEnabled(True)

    def _accept_approval(self):
        if self.process is not None or self.review is None or self._values() != self._review_snapshot:
            QMessageBox.warning(self, 'İnceleme gerekli', 'Ön incelemeyi yeniden çalıştırın.')
            return
        exact = self.review['approval']
        typed, accepted = QInputDialog.getText(
            self, 'Hedefe özel GitHub taslak onayı',
            'Taslağı oluşturmak için aşağıdaki metni aynen yazın:\n\n' + exact)
        if not accepted or typed != exact:
            if accepted:
                QMessageBox.warning(self, 'Onay uyuşmuyor', 'Tam hedefe özel onay metni girilmedi.')
            return
        self.command = draft_cli_command(self._review_snapshot, approval=typed, expected_app=self.expected_app)
        self.accept()

    def reject(self):
        if self.process is not None:
            self.process.kill()
            self.process.waitForFinished(2000)
            self.process = None
        return super().reject()
