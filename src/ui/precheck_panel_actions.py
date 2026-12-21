"""PackPilot main window precheck panel actions — extracted without changing method bodies."""
from pathlib import Path
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QWidget, QLabel, QFrame, QHBoxLayout, QVBoxLayout, QPushButton, QSizePolicy
from catalog import APPLICATIONS
from tool_check import check_tools
from signing_manager import key_status, SigningError
SIGNING_SETTINGS = Path.home() / '.paketleme-merkezi-signing.json'

class PrecheckPanelActionsMixin:
    def _install_precheck_panel(self):
        """Dört okunaklı durum kartı; yalnızca ön kontrol bilgisi gösterir."""
        page = self.stage_stack.widget(0)
        panel = page.widget()
        content = self._expert_stage_sections[4]['advanced']
        heading = QLabel('Paketleme Ön Kontrolü')
        heading.setObjectName('pageTitle')
        content.insertWidget(0, heading)
        description = QLabel('Seçili uygulamanın hazırlık durumunu inceleyin. Bu kontrol paket oluşturmaz, kurulum veya yayın başlatmaz.')
        description.setWordWrap(True)
        content.insertWidget(1, description)
        self.precheck_labels = {}
        self.precheck_badges = {}
        self.precheck_icons = {}
        self.precheck_rows = {}
        checks = (
            ('tools', 'Gerekli araçlar', '⚙'),
            ('github', 'GitHub bağlantısı', '⌘'),
            ('signing', 'İmza anahtarı', '◇'),
            ('config', 'Paketleme ayarları', '▣'),
        )
        cards = QWidget()
        cards.setObjectName('precheckCards')
        card_layout = QVBoxLayout(cards)
        card_layout.setContentsMargins(0, 4, 0, 4)
        card_layout.setSpacing(5)
        for key, title, symbol in checks:
            card = QFrame()
            card.setObjectName('precheckCard')
            card.setStyleSheet('QFrame#precheckCard { border: 1px solid palette(mid); border-radius: 9px; }')
            row = QHBoxLayout(card)
            row.setContentsMargins(9, 6, 9, 6)
            row.setSpacing(8)
            icon = QLabel(symbol)
            icon.setObjectName('precheckIcon_' + key)
            icon.setAlignment(Qt.AlignCenter)
            icon.setFixedSize(27, 27)
            icon.setStyleSheet('font-size: 17px; font-weight: bold;')
            row.addWidget(icon)
            text_column = QVBoxLayout()
            text_column.setSpacing(3)
            title_label = QLabel(title)
            title_label.setObjectName('precheckTitle_' + key)
            title_label.setStyleSheet('font-weight: 600; font-size: 13px;')
            text_column.addWidget(title_label)
            detail = QLabel('Henüz kontrol edilmedi.')
            detail.setObjectName('precheck_' + key)
            detail.setWordWrap(True)
            text_column.addWidget(detail)
            row.addLayout(text_column, 1)
            badge = QLabel('Kontrol gerekli')
            badge.setObjectName('precheckBadge_' + key)
            badge.setAlignment(Qt.AlignCenter)
            badge.setMinimumWidth(92)
            badge.setSizePolicy(QSizePolicy.Fixed, QSizePolicy.Preferred)
            row.addWidget(badge)
            card_layout.addWidget(card)
            self.precheck_labels[key] = detail
            self.precheck_badges[key] = badge
            self.precheck_icons[key] = icon
            self.precheck_rows[key] = card
        content.insertWidget(2, cards)
        cards.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Maximum)
        actions = QHBoxLayout()
        refresh = QPushButton('Ön kontrolleri yenile')
        refresh.setObjectName('precheckRefresh')
        refresh.setMinimumWidth(0)
        refresh.setMaximumWidth(190)
        refresh.clicked.connect(lambda: self._refresh_prechecks(force=True))
        settings = QPushButton('Gerekli araçlar ve ayarlar')
        settings.setMinimumWidth(0)
        settings.setMaximumWidth(220)
        settings.clicked.connect(self._open_required_tools_settings)
        actions.addWidget(refresh)
        actions.addWidget(settings)
        content.insertLayout(3, actions)
        # Compact, read-only packaging preparation summary in the main stage.
        # Detailed checks remain in the packaging stage's Advanced tools.
        self.precheck_compact_summary = QLabel('Paketleme hazırlık durumu · Henüz kontrol edilmedi')
        self.precheck_compact_summary.setObjectName('packagePrecheckCompactSummary')
        self.precheck_compact_summary.setWordWrap(True)
        self._expert_stage_sections[4]['details'].insertWidget(0, self.precheck_compact_summary)
    def _set_precheck(self, key, detail, state):
        """Durum açıklaması ve etiketi aynı doğrulanmış veriye dayanır."""
        self.precheck_labels[key].setText(detail)
        badge = self.precheck_badges[key]
        badge.setText(state)
        if hasattr(self, 'precheck_compact_summary') and len(self.precheck_badges) == 4:
            readiness = ' · '.join(
                label + ': ' + self.precheck_badges[key].text()
                for key, label in (('tools', 'Araçlar'), ('config', 'Paketleme')))
            self.precheck_compact_summary.setText('Paketleme hazırlık durumu · ' + readiness)
        colors = {
            'Eksik': ('#7d2733', '#ffdddd'),
            'Bağlı': ('#176047', '#d7fae8'),
            'Hazır': ('#176047', '#d7fae8'),
            'Kısmi': ('#6c4b0f', '#fff0bd'),
            'Kontrol gerekli': ('#344863', '#e8f0ff'),
            'Uygulanmaz': ('#414954', '#f0f1f3'),
        }
        background, foreground = colors.get(state, colors['Kontrol gerekli'])
        badge.setStyleSheet('QLabel { background-color: %s; color: %s; padding: 4px 6px; border-radius: 7px; font-size: 11px; font-weight: 600; }' % (background, foreground))
    def _on_precheck_tools(self, result):
        import time
        self._precheck_tools_pending = False
        self._precheck_tools = result
        self._precheck_tools_time = time.monotonic()
        self._refresh_prechecks()

    def _refresh_prechecks(self, *, force=False):
        """No network calls on GUI thread; external GitHub check remains explicit."""
        if not hasattr(self, 'precheck_labels'):
            return
        app = APPLICATIONS.get(self.app_choice.currentText())
        extension = self.category_choice.currentText() == 'Chrome / Edge Eklentileri'
        actions_mode = self.execution_mode == 'actions' and not extension
        import time
        status = getattr(self, '_precheck_tools', None)
        if force or time.monotonic() - getattr(self, '_precheck_tools_time', 0) > 60:
            from tool_preview_worker import start_tool_preview
            start_tool_preview(self)
        required = ['git'] if self.source_mode == 'github' else []
        if actions_mode:
            required.append('gh')
        elif not extension:
            required.extend(['python', 'iscc'])
        available = [status[key]['name'] for key in required if status[key]['installed']] if status else []
        missing = [status[key]['name'] for key in required if not status[key]['installed']] if status else []
        detail = []
        if available:
            detail.append('Hazır: ' + ', '.join(available))
        if missing:
            detail.append('Eksik: ' + ', '.join(missing))
        self._set_precheck('tools', ' · '.join(detail) or 'Bu iş akışında ek araç gerekmiyor.',
                           'Eksik' if missing else 'Hazır' if available else 'Uygulanmaz')
        if status is None:
            self._set_precheck('tools', 'Araç bilgileri arka planda kontrol ediliyor…', 'Kontrol gerekli')
        github_info = getattr(self, '_last_github_connection', None)
        if github_info is None:
            github_detail = 'GitHub bağlantısı: Kontrol edilmedi. Kaynak / Sürüm ekranından “Bağlantıyı Kontrol Et” ile doğrulayın.'
            github_state = 'Kontrol gerekli'
        elif github_info.get('connected'):
            github_detail = 'GitHub bağlantısı doğrulandı. Hesap: ' + str(github_info.get('account') or 'GitHub')
            github_state = 'Bağlı'
        else:
            github_detail = 'GitHub bağlantısı doğrulanamadı. Üstteki “Kontrol et / Yenile” düğmesinden tekrar deneyin.'
            github_state = 'Bağlı değil'
        self._set_precheck('github', github_detail, github_state)
        if not app:
            for key in ('signing', 'config'):
                self._set_precheck(key, 'Bu kontrol için bir uygulama veya eklenti seçin.', 'Kontrol gerekli')
            return
        if extension:
            signing = 'Mağaza ZIP hazırlığı için bu kontrol uygulanmaz.'
            signing_state = 'Uygulanmaz'
        else:
            try:
                record = key_status(SIGNING_SETTINGS, app)
                signing = ('Anahtar kayıtlı; içeriği henüz doğrulanmadı.' if record else
                           'Seçili uygulama için anahtar tanıtılmadı; imzalama aşamasında gerekebilir.')
                signing_state = 'Kısmi' if record else 'Eksik'
            except (SigningError, OSError, ValueError) as exc:
                signing = 'İmza anahtarı kontrol edilemedi (' + type(exc).__name__ + ').'
                signing_state = 'Kontrol gerekli'
        self._set_precheck('signing', signing, signing_state)
        repo = self.source.text().strip()
        version = self.version.text().strip()
        if repo and '/' in repo:
            summary = f'Depo {repo} · ' + (
                f'Beklenen sürüm {version}' if version else 'Beklenen sürüm girilmedi (isteğe bağlı)')
            summary += ' · Derleme tarifi ayrıca doğrulanmalıdır.'
            config_state = 'Kısmi'
        else:
            summary = 'Geçerli kaynak depo seçilmedi.'
            config_state = 'Eksik'
        self._set_precheck('config', summary, config_state)
