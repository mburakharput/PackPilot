"""Central trust records management and Ed25519 key rotation dialog."""
from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import Qt, QUrl
from PySide6.QtGui import QColor, QDesktopServices
from PySide6.QtWidgets import (
    QApplication,
    QDialog,
    QFileDialog,
    QFormLayout,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from packpilot_core.errors import SecurityError
from packpilot_core.services import key_rotation_service
from packpilot_core.services.trust_records_service import (
    apply_key_rotation,
    list_trust_records,
    preview_key_rotation,
    summarize_trust_records,
)


_STATUS_COLORS = {
    'Eşleşti': '#10b981',
    'Anahtar Eksik': '#eab308',
    'Güven Kaydı Yok': '#94a3b8',
    'Uyumsuz': '#ef4444',
    'Geçersiz Kayıt': '#ef4444',
}


class TrustRecordsDialog(QDialog):
    """Unified dialog for inspecting per-app release trust and rotating keys."""

    def __init__(self, parent, *, root, config, signing_settings, projects=None):
        super().__init__(parent)
        self.root = Path(root)
        self.config = config if isinstance(config, dict) else {}
        self.signing_settings = Path(signing_settings) if signing_settings is not None else None
        self.projects = projects if projects is not None else {}
        self._records: list[dict] = []
        self._preview_ready = None

        self.setWindowTitle('Merkezi Güven Kayıtları ve Anahtar Rotasyonu')
        self.resize(940, 600)
        self.setMinimumSize(700, 460)

        outer = QVBoxLayout(self)
        outer.setContentsMargins(16, 16, 16, 16)
        outer.setSpacing(10)

        title = QLabel('Yayın Güven Kayıtları ve Anahtar Yönetimi')
        title.setObjectName('releaseChooserHeading')
        outer.addWidget(title)

        subtitle = QLabel(
            'Uygulamalara özel Ed25519 güven profillerini tek merkezden görüntüleyin ve '
            'imzalı şema-2 rotasyon belgeleriyle güvenli anahtar geçişi yapın.'
        )
        subtitle.setObjectName('releaseChooserSubtitle')
        subtitle.setWordWrap(True)
        outer.addWidget(subtitle)

        self.tabs = QTabWidget(self)
        self.tabs.setObjectName('trustRecordsTabs')
        outer.addWidget(self.tabs, 1)

        self._build_records_tab()
        self._build_rotation_tab()

        footer = QHBoxLayout()
        footer.addStretch(1)
        close_btn = QPushButton('Kapat', self)
        close_btn.setObjectName('secondaryButton')
        close_btn.setProperty('skipButtonStandardization', True)
        close_btn.setMinimumHeight(36)
        close_btn.setMinimumWidth(104)
        close_btn.clicked.connect(self.accept)
        footer.addWidget(close_btn)
        outer.addLayout(footer)

        self.refresh_records()
        self._update_active_fingerprint()

    def _build_records_tab(self):
        tab = QWidget(self)
        layout = QVBoxLayout(tab)
        layout.setContentsMargins(12, 12, 12, 12)
        layout.setSpacing(10)

        self.summary_label = QLabel('Yükleniyor…', tab)
        self.summary_label.setObjectName('trustRecordsSummary')
        self.summary_label.setWordWrap(True)
        layout.addWidget(self.summary_label)

        self.table = QTableWidget(0, 6, tab)
        self.table.setObjectName('trustRecordsTable')
        self.table.setHorizontalHeaderLabels([
            'Uygulama',
            'Durum',
            'Güven Profili',
            'Açık Anahtar (SHA-256)',
            'Özel Anahtar',
            'Rotasyon',
        ])
        self.table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QTableWidget.SelectionMode.SingleSelection)
        self.table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.table.verticalHeader().setVisible(False)
        header = self.table.horizontalHeader()
        header.setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        header.setSectionResizeMode(1, QHeaderView.ResizeMode.ResizeToContents)
        header.setSectionResizeMode(2, QHeaderView.ResizeMode.Stretch)
        header.setSectionResizeMode(3, QHeaderView.ResizeMode.Stretch)
        header.setSectionResizeMode(4, QHeaderView.ResizeMode.ResizeToContents)
        header.setSectionResizeMode(5, QHeaderView.ResizeMode.ResizeToContents)
        self.table.itemSelectionChanged.connect(self._update_record_buttons)
        layout.addWidget(self.table, 1)

        actions = QHBoxLayout()
        actions.setSpacing(8)
        self.refresh_btn = QPushButton('Yenile', tab)
        self.refresh_btn.setObjectName('secondaryButton')
        self.refresh_btn.setProperty('skipButtonStandardization', True)
        self.refresh_btn.setMinimumHeight(36)
        self.refresh_btn.clicked.connect(self.refresh_records)

        self.open_folder_btn = QPushButton('Kayıt klasörünü aç', tab)
        self.open_folder_btn.setObjectName('secondaryButton')
        self.open_folder_btn.setProperty('skipButtonStandardization', True)
        self.open_folder_btn.setMinimumHeight(36)
        self.open_folder_btn.clicked.connect(self._open_selected_folder)

        self.copy_fp_btn = QPushButton('Parmak izini kopyala', tab)
        self.copy_fp_btn.setObjectName('secondaryButton')
        self.copy_fp_btn.setProperty('skipButtonStandardization', True)
        self.copy_fp_btn.setMinimumHeight(36)
        self.copy_fp_btn.clicked.connect(self._copy_selected_fingerprint)

        self.use_in_rotation_btn = QPushButton('Rotasyon sekmesine aktar', tab)
        self.use_in_rotation_btn.setObjectName('secondaryButton')
        self.use_in_rotation_btn.setProperty('skipButtonStandardization', True)
        self.use_in_rotation_btn.setMinimumHeight(36)
        self.use_in_rotation_btn.clicked.connect(self._send_selected_to_rotation)

        for btn in (self.refresh_btn, self.open_folder_btn, self.copy_fp_btn, self.use_in_rotation_btn):
            actions.addWidget(btn)
        actions.addStretch(1)
        layout.addLayout(actions)

        self.tabs.addTab(tab, 'Güven Kayıtları')

    def _build_rotation_tab(self):
        tab = QWidget(self)
        layout = QVBoxLayout(tab)
        layout.setContentsMargins(12, 12, 12, 12)
        layout.setSpacing(10)

        notice = QLabel(
            'Güvenlik ilkesi: Mevcut güncelleyicilerin güvendiği Ed25519 anahtarı hiçbir zaman '
            'sessizce değiştirilmez. Yalnız mevcut güvenilir anahtarla imzalanmış şema-2 '
            'rotasyon belgesi kabul edilir.'
        )
        notice.setObjectName('trustRotationNotice')
        notice.setWordWrap(True)
        layout.addWidget(notice)

        form = QFormLayout()
        form.setHorizontalSpacing(12)
        form.setVerticalSpacing(10)

        default_policy = self.root / 'update-policy.json'
        self.policy_input = QLineEdit(str(default_policy) if default_policy.is_file() else '', tab)
        self.policy_input.setObjectName('trustPolicyPathInput')
        self.policy_input.setPlaceholderText('update-policy.json dosya yolu')
        self.policy_input.textChanged.connect(self._on_rotation_input_changed)
        policy_row = QHBoxLayout()
        policy_row.addWidget(self.policy_input, 1)
        policy_browse = QPushButton('Seç…', tab)
        policy_browse.setProperty('skipButtonStandardization', True)
        policy_browse.setMinimumHeight(34)
        policy_browse.clicked.connect(self._browse_policy)
        policy_row.addWidget(policy_browse)
        form.addRow('Politika dosyası', policy_row)

        self.active_fp_input = QLineEdit(tab)
        self.active_fp_input.setObjectName('trustActiveFingerprintInput')
        self.active_fp_input.setReadOnly(True)
        self.active_fp_input.setPlaceholderText('Geçerli politika seçildiğinde hesaplanır')
        form.addRow('Aktif anahtar parmak izi', self.active_fp_input)

        self.rotation_doc_input = QLineEdit(tab)
        self.rotation_doc_input.setObjectName('trustRotationDocInput')
        self.rotation_doc_input.setPlaceholderText('İmzalı şema-2 rotasyon belgesi (*.json)')
        self.rotation_doc_input.textChanged.connect(self._on_rotation_input_changed)
        doc_row = QHBoxLayout()
        doc_row.addWidget(self.rotation_doc_input, 1)
        doc_browse = QPushButton('Seç…', tab)
        doc_browse.setProperty('skipButtonStandardization', True)
        doc_browse.setMinimumHeight(34)
        doc_browse.clicked.connect(self._browse_rotation_doc)
        doc_row.addWidget(doc_browse)
        form.addRow('Rotasyon belgesi', doc_row)

        self.installed_version_input = QLineEdit(tab)
        self.installed_version_input.setObjectName('trustInstalledVersionInput')
        self.installed_version_input.setPlaceholderText('Örn. 1.3.29 (imzalanmış köprü sürümü)')
        self.installed_version_input.textChanged.connect(self._on_rotation_input_changed)
        form.addRow('Köprü / kurulu sürüm', self.installed_version_input)

        layout.addLayout(form)

        btn_row = QHBoxLayout()
        btn_row.setSpacing(8)
        self.preview_btn = QPushButton('Önizle ve Doğrula', tab)
        self.preview_btn.setObjectName('secondaryButton')
        self.preview_btn.setProperty('skipButtonStandardization', True)
        self.preview_btn.setMinimumHeight(38)
        self.preview_btn.clicked.connect(self._preview_rotation)

        self.apply_btn = QPushButton('Onayla ve Uygula', tab)
        self.apply_btn.setObjectName('primaryButton')
        self.apply_btn.setProperty('skipButtonStandardization', True)
        self.apply_btn.setMinimumHeight(38)
        self.apply_btn.setEnabled(False)
        self.apply_btn.clicked.connect(self._apply_rotation)

        btn_row.addWidget(self.preview_btn)
        btn_row.addWidget(self.apply_btn)
        btn_row.addStretch(1)
        layout.addLayout(btn_row)

        self.preview_output = QPlainTextEdit(tab)
        self.preview_output.setObjectName('trustRotationPreviewOutput')
        self.preview_output.setReadOnly(True)
        self.preview_output.setPlaceholderText('Doğrulama özeti burada görüntülenecektir.')
        layout.addWidget(self.preview_output, 1)

        self.tabs.addTab(tab, 'Anahtar Değiştirme ve Geçiş')

    def refresh_records(self):
        self._records = list_trust_records(self.root, self.config, self.signing_settings, self.projects)
        stats = summarize_trust_records(self._records)
        self.summary_label.setText(
            f"Toplam: {stats['total']}  ·  Eşleşen: {stats['matched']}  ·  "
            f"Güven Kaydı Yok: {stats['missing_trust']}  ·  "
            f"Anahtar Eksik: {stats['missing_key']}  ·  "
            f"Uyumsuz/Geçersiz: {stats['mismatch']}"
        )
        self.table.setRowCount(len(self._records))
        for row, rec in enumerate(self._records):
            app_item = QTableWidgetItem(f"{rec['name']} ({rec['app_id']})" if rec['name'] != rec['app_id'] else rec['app_id'])
            app_item.setToolTip(rec['repository'] or rec['app_id'])
            status_item = QTableWidgetItem(rec['status'])
            color = _STATUS_COLORS.get(rec['status'])
            if color:
                status_item.setForeground(QColor(color))
            if rec['error']:
                status_item.setToolTip(rec['error'])
            profile_text = Path(rec['profile_path']).name if rec['profile_path'] else '—'
            profile_item = QTableWidgetItem(profile_text)
            profile_item.setToolTip(rec['profile_path'] or 'Güven profili bulunamadı')
            fp = rec['fingerprint']
            fp_short = (fp[:16] + '…' + fp[-8:]) if len(fp) > 28 else (fp or '—')
            fp_item = QTableWidgetItem(fp_short)
            fp_item.setToolTip(fp or 'Açık anahtar parmak izi yok')
            key_item = QTableWidgetItem(rec['private_key_status'])
            rot_item = QTableWidgetItem(str(rec['rotation_count']))
            rot_item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
            for col, item in enumerate((app_item, status_item, profile_item, fp_item, key_item, rot_item)):
                self.table.setItem(row, col, item)
        self._update_record_buttons()

    def _selected_record(self):
        row = self.table.currentRow()
        if 0 <= row < len(self._records):
            return self._records[row]
        return None

    def _update_record_buttons(self):
        rec = self._selected_record()
        has_path = bool(rec and (rec['profile_path'] or rec['public_key_path']))
        self.open_folder_btn.setEnabled(has_path)
        self.copy_fp_btn.setEnabled(bool(rec and rec['fingerprint']))
        self.use_in_rotation_btn.setEnabled(bool(rec and rec['policy_path']))

    def _open_selected_folder(self):
        rec = self._selected_record()
        if not rec:
            return
        raw = rec['profile_path'] or rec['public_key_path']
        target = Path(raw).parent if raw else None
        if target and target.is_dir():
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(target)))

    def _copy_selected_fingerprint(self):
        rec = self._selected_record()
        if rec and rec['fingerprint']:
            clipboard = QApplication.clipboard()
            if clipboard is not None:
                clipboard.setText(rec['fingerprint'])

    def _send_selected_to_rotation(self):
        rec = self._selected_record()
        if rec and rec['policy_path']:
            self.policy_input.setText(rec['policy_path'])
            self.tabs.setCurrentIndex(1)

    def _browse_policy(self):
        path, _ = QFileDialog.getOpenFileName(
            self, 'Politika dosyasını seç', str(self.root), 'JSON dosyaları (*.json);;Tüm dosyalar (*)'
        )
        if path:
            self.policy_input.setText(path)

    def _browse_rotation_doc(self):
        path, _ = QFileDialog.getOpenFileName(
            self, 'Rotasyon belgesini seç', str(self.root), 'JSON dosyaları (*.json);;Tüm dosyalar (*)'
        )
        if path:
            self.rotation_doc_input.setText(path)

    def _on_rotation_input_changed(self):
        self._preview_ready = None
        self.apply_btn.setEnabled(False)
        self._update_active_fingerprint()

    def _update_active_fingerprint(self):
        raw = self.policy_input.text().strip()
        if not raw or not Path(raw).is_file():
            self.active_fp_input.clear()
            return
        try:
            self.active_fp_input.setText(key_rotation_service.active_fingerprint(raw))
        except Exception:
            self.active_fp_input.setText('Politika okunamadı')

    def _preview_rotation(self):
        policy = self.policy_input.text().strip()
        doc = self.rotation_doc_input.text().strip()
        version = self.installed_version_input.text().strip()
        if not policy or not doc or not version:
            QMessageBox.warning(self, 'Eksik bilgi', 'Politika dosyası, rotasyon belgesi ve sürüm alanlarını doldurun.')
            return
        try:
            result = preview_key_rotation(policy, doc, version)
        except (SecurityError, ValueError, OSError) as exc:
            self._preview_ready = None
            self.apply_btn.setEnabled(False)
            self.preview_output.setPlainText('Doğrulama başarısız:\n' + str(exc))
            return
        self._preview_ready = (policy, doc, version)
        self.apply_btn.setEnabled(True)
        self.preview_output.setPlainText('Doğrulama başarılı — onay bekleniyor:\n\n' + result['summary'])

    def _apply_rotation(self):
        if self._preview_ready is None:
            return
        policy, doc, version = self._preview_ready
        answer = QMessageBox.question(
            self,
            'Anahtar rotasyonunu onayla',
            'Doğrulanan şema-2 rotasyon belgesi politika dosyasına eklenecek.\n\n'
            'Devam etmek istiyor musunuz?',
        )
        if answer != QMessageBox.StandardButton.Yes:
            return
        try:
            info = apply_key_rotation(policy, doc, version, approved=True)
        except (SecurityError, ValueError, OSError) as exc:
            QMessageBox.warning(self, 'Rotasyon uygulanamadı', str(exc))
            return
        self._preview_ready = None
        self.apply_btn.setEnabled(False)
        self._update_active_fingerprint()
        self.refresh_records()
        self.preview_output.setPlainText(
            'Anahtar rotasyonu uygulandı.\n\n'
            f"Uygulama: {info['app']}\nYeni parmak izi: {info['new_fingerprint']}"
        )
        QMessageBox.information(self, 'Anahtar rotasyonu', 'Anahtar geçişi başarıyla uygulandı.')
