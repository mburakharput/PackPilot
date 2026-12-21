"""Explicit evidence chooser for signed delivery deltas in both desktop modes.

No path typed into this dialog is a trust claim; the contract CLI independently
validates the signatures, installed updater and exact release layouts.
"""
from __future__ import annotations

import sys
from pathlib import Path

from PySide6.QtWidgets import (QDialog, QDialogButtonBox, QFormLayout, QHBoxLayout,
                               QLabel, QLineEdit, QPushButton, QFileDialog, QVBoxLayout,
                               QWidget)

REQUIRED = (
    ('base_version', 'Önceki sürüm', 'text'),
    ('capability_path', 'İmzalı güncelleme yeteneği', 'file'),
    ('signature_path', 'Yetenek imzası (.sig)', 'file'),
    ('public_key', 'Güvenilir açık anahtar', 'file'),
    ('old_root', 'Önceki kurulum görüntüsü', 'directory'),
    ('new_root', 'Yeni kurulum görüntüsü', 'directory'),
    ('installed_updater', 'Kurulu güncelleyici', 'file'),
    ('signing_private_key', 'Yerel imzalama anahtarı', 'file'),
)


class SignedDeltaDialog(QDialog):
    def __init__(self, *, app_id, target_version, output_dir, parent=None):
        super().__init__(parent)
        self.setWindowTitle('Sözleşmeli Delta Üretimi')
        self.setMinimumWidth(690)
        self._fields = {}
        root = QVBoxLayout(self)
        hint = QLabel('Yalnızca gerçekten kurulmuş, imzalı güncelleyici destekli iki sürüm karşılaştırılır. '
                      'Bu işlem tam Setup oluşturmaz, GitHub’a yüklemez veya yayımlamaz.')
        hint.setWordWrap(True)
        root.addWidget(hint)
        identity = QLabel(f'Uygulama: {app_id}    Hedef sürüm: {target_version}')
        identity.setWordWrap(True)
        root.addWidget(identity)
        form = QFormLayout()
        for key, label, kind in REQUIRED:
            field = QLineEdit(self)
            field.setObjectName('signedDelta_' + key)
            self._fields[key] = field
            if kind == 'text':
                form.addRow(label, field)
                continue
            area = QWidget(self)
            row = QHBoxLayout(area)
            row.setContentsMargins(0, 0, 0, 0)
            row.addWidget(field, 1)
            browse = QPushButton('Seç', area)
            browse.setFixedWidth(74)
            def choose(_checked=False, control=field, pick=kind):
                if pick == 'directory':
                    value = QFileDialog.getExistingDirectory(self, 'Kurulum görüntüsünü seç')
                else:
                    value, _ = QFileDialog.getOpenFileName(self, 'İmzalı dosyayı seç')
                if value:
                    control.setText(value)
            browse.clicked.connect(choose)
            row.addWidget(browse)
            form.addRow(label, area)
        root.addLayout(form)
        self.status = QLabel('Dosyalar imza ve SHA-256 ile üretim sırasında yeniden doğrulanacaktır.')
        self.status.setWordWrap(True)
        root.addWidget(self.status)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        buttons.button(QDialogButtonBox.StandardButton.Ok).setText('İmzalı delta üret')
        buttons.accepted.connect(self._validate)
        buttons.rejected.connect(self.reject)
        root.addWidget(buttons)

    def _validate(self):
        missing = [label for key, label, _ in REQUIRED if not self._fields[key].text().strip()]
        if missing:
            self.status.setText('Eksik alanlar: ' + ', '.join(missing))
            return
        self.accept()

    def paths(self):
        return {key: control.text().strip() for key, control in self._fields.items()}


def signed_delta_command(*, mode, app_id, target_version, output_dir, fields,
                         queue_file, receipt_dir, script_dir):
    """Build argv; never pass secret key bytes, only a private local path."""
    if mode not in ('auto', 'delta') or not app_id or not target_version:
        raise ValueError('Delta sözleşmesi veya uygulama/sürüm kimliği eksik')
    if set(fields) != {item[0] for item in REQUIRED} or any(not isinstance(v, str) or not v.strip() for v in fields.values()):
        raise ValueError('İmzalı delta girdileri eksik')
    paths = {**fields, 'app_id': app_id, 'target_version': target_version,
             'output_dir': str(output_dir), 'queue_file': str(queue_file),
             'receipt_dir': str(receipt_dir)}
    args = ([sys.executable, '--packpilot-contract-delta'] if getattr(sys, 'frozen', False)
            else [sys.executable, str(Path(script_dir) / 'contract_delivery_command.py')])
    args.extend(['--mode', mode])
    for key, value in paths.items():
        args.extend(['--' + key.replace('_', '-'), value])
    return args
