"""Local, read-only overview; no auto execution, installation or network checks."""
from pathlib import Path
from PySide6.QtCore import Signal, QTimer, Qt, QSize
from navigation_icons import navigation_icon
from PySide6.QtWidgets import QScrollArea, QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton, QFileDialog, QGroupBox, QProgressBar, QFrame, QGridLayout, QSizePolicy


class HomeDashboard(QScrollArea):
    prepare = Signal(str)

    def __init__(self, host, source_field_factory):
        super().__init__(host.stage_stack)
        self.host = host
        self.setWidgetResizable(True)
        self.setFrameShape(QScrollArea.NoFrame)
        content = QWidget()
        self.setWidget(content)
        layout = QVBoxLayout(content)
        layout.setContentsMargins(8, 5, 8, 8)
        layout.setSpacing(6)
        # Modern Ana Sayfa: all data comes from registered projects and actual jobs.
        hero = self._panel('dashboardHero')
        hero_row = QHBoxLayout(hero)
        hero_row.setContentsMargins(12, 6, 12, 6)
        hero_copy = QVBoxLayout()
        # The application brand is already visible in the permanent top bar.
        # Avoid a second oversized brand banner in the dashboard content.
        title = QLabel('Çalışma özeti')
        title.setObjectName('dashboardHeroTitle')
        subtitle = QLabel('Kayıtlı projeler, son işlemler ve hızlı erişim')
        subtitle.setObjectName('dashboardSubtitle')
        subtitle.setWordWrap(True)
        hero_copy.addWidget(title)
        hero_copy.addWidget(subtitle)
        hero_row.addLayout(hero_copy, 1)
        self.system_status = QLabel('Sistem durumu: Kontrol edilmedi')
        self.system_status.setObjectName('dashboardSystemStatus')
        hero_row.addWidget(self.system_status, 0, Qt.AlignTop)
        layout.addWidget(hero)

        # Legacy source controls stay attached to the host for backwards-compatible
        # automation, but never create a second visible package form on the dashboard.
        source_group = QGroupBox('Yeni Paket Oluştur')
        group = QVBoxLayout(source_group)
        self.source = source_field_factory()
        self.source.setPlaceholderText('Klasör / ZIP bırak veya GitHub adresini yapıştır')
        group.addWidget(self.source)
        choices = QHBoxLayout()
        self.folder = QPushButton('Klasör seç')
        self.folder.clicked.connect(lambda: self.source.setText(QFileDialog.getExistingDirectory(self, 'Kaynak klasörü') or self.source.text()))
        self.file = QPushButton('ZIP / dosya seç')
        self.file.clicked.connect(lambda: self.source.setText(QFileDialog.getOpenFileName(self, 'Kaynak seç', '', 'Kaynak (*.zip *.py *.7z *.rar);;Tüm dosyalar (*)')[0] or self.source.text()))
        self.start = QPushButton('Paketi hazırla')
        self.start.clicked.connect(lambda: self.prepare.emit(self.source.text().strip()))
        for button in (self.folder, self.file, self.start): choices.addWidget(button)
        group.addLayout(choices)
        self.readiness = QLabel('Kaynak seçildiğinde bilgiler burada görünür.')
        group.addWidget(self.readiness)
        layout.addWidget(source_group)
        source_group.hide()
        self._inspect_timer = QTimer(self)
        self._inspect_timer.setSingleShot(True)
        self._inspect_timer.setInterval(300)
        self._inspect_timer.timeout.connect(self.inspect_source)
        self.source.textChanged.connect(lambda: self._inspect_timer.start())

        mode_grid = QGridLayout()
        mode_grid.setSpacing(7)
        mode_entries = (
            ('Otomatik Mod', 'Hızlı ve sihirbaz destekli paketleme.', 'automatic', '#247BD5', 'automatic'),
            ('Uzman Modu', 'Yedi aşamayı ayrıntılı yönetin.', 'manual', '#755CE3', 'manual'),
            ('Uygulamalarım', 'GitHub depolarını ve kayıtları yönetin.', 'projects', '#15997D', 'release-center'),
        )
        self.mode_cards = []
        self._mode_accents = []
        self.mode_grid = mode_grid
        initial_dark = host.theme.currentIndex() == 0
        for index, (name, description, mode, accent, symbol) in enumerate(mode_entries):
            card = QPushButton(f'{name}\n\n{description}    →')
            card.setIcon(navigation_icon(symbol, dark=initial_dark))
            card.setIconSize(QSize(24, 24))
            card.setObjectName('dashboardModeCard')
            card.setProperty('navigationOnly', True)
            card.setAccessibleName(name)
            card.setMinimumHeight(70)
            card.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
            card.setCursor(Qt.PointingHandCursor)
            card.setStyleSheet(self._card_css(accent, dark=initial_dark))
            if mode == 'projects':
                card.clicked.connect(lambda checked=False: host._open_recovery())
            else:
                card.clicked.connect(lambda checked=False, value=mode: host._set_usage_mode(value))
            mode_grid.addWidget(card, 0, index)
            self.mode_cards.append(card)
            self._mode_accents.append(accent)
        layout.addLayout(mode_grid)

        self.metrics_grid = QGridLayout()
        self.metrics_grid.setSpacing(6)
        self.metric_values = {}
        self.metric_panels = []
        for column, (key, label, accent) in enumerate((
            ('projects', 'Kayıtlı proje', '#3D9BFF'),
            ('completed', 'Tamamlanan işlem', '#32CDA1'),
            ('tests', 'Test çalışması', '#E6AD36'),
            ('packages', 'Gösterilen paket', '#9D8BFF'),
        )):
            panel = self._panel('dashboardMetric')
            column_layout = QVBoxLayout(panel)
            column_layout.setContentsMargins(10, 6, 10, 6)
            value = QLabel('—')
            value.setStyleSheet(f'font-size: 21px; font-weight: 700; color: {accent}; background: transparent;')
            label_widget = QLabel(label)
            label_widget.setObjectName('dashboardMetricLabel')
            column_layout.addWidget(value)
            column_layout.addWidget(label_widget)
            self.metrics_grid.addWidget(panel, 0, column)
            self.metric_panels.append(panel)
            self.metric_values[key] = value
        layout.addLayout(self.metrics_grid)

        tools_title = QLabel('Hızlı İşlemler')
        tools_title.setObjectName('dashboardSectionTitle')
        layout.addWidget(tools_title)
        quick_grid = QGridLayout()
        quick_grid.setSpacing(6)
        # Distinct destinations only: Automatic Mode is already on the cards
        # above, so do not show the same action twice under different names.
        tool_actions = (
            ('Uygulamalarım', 'release-center', lambda: host._open_recovery()),
            ('Test Merkezi', 'test-center', lambda: host._navigation_activate_route('tests-home')),
            ('İşlem Geçmişi', 'history', host._open_history_page),
            ('Yayın Merkezi', 'release-center', host._open_release_center),
        )
        self.quick_buttons = []
        for index, (text, icon_key, handler) in enumerate(tool_actions):
            button = QPushButton(text)
            button.setIcon(navigation_icon(icon_key, dark=host.theme.currentIndex() == 0))
            button.setIconSize(QSize(19, 19))
            button.setProperty('navigationOnly', True)
            button.setObjectName('dashboardQuickAction')
            button.setMinimumHeight(36)
            button.clicked.connect(handler)
            quick_grid.addWidget(button, 0, index)
            button.setMinimumWidth(0)
            button.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
            self.quick_buttons.append(button)
        self.quick_grid = quick_grid
        layout.addLayout(quick_grid)

        self.activity = QGroupBox('Devam Eden İşlem')
        activity = QVBoxLayout(self.activity)
        self.activity_text = QLabel('Şu anda çalışan işlem yok.')
        self.progress = QProgressBar()
        self.progress.setRange(0, 100)
        self.progress.hide()
        activity.addWidget(self.activity_text)
        activity.addWidget(self.progress)
        self.log_button = QPushButton('İşlem günlüğünü aç')
        self.log_button.setProperty('navigationOnly', True)
        self.log_button.clicked.connect(lambda: host._set_detail_log_visible(True))
        activity.addWidget(self.log_button)
        layout.addWidget(self.activity)

        bottom_grid = QGridLayout()
        self.bottom_grid = bottom_grid
        bottom_grid.setSpacing(7)
        recent = QGroupBox('Son Çalışmalar')
        self.recent_layout = QVBoxLayout(recent)
        bottom_grid.addWidget(recent, 0, 0)
        result = QGroupBox('Son İşlem Özeti')
        results = QVBoxLayout(result)
        self.last_result = QLabel('Henüz kayıtlı işlem yok.')
        self.last_result.setWordWrap(True)
        results.addWidget(self.last_result)
        history = QPushButton('İşlem geçmişini aç')
        history.setProperty('navigationOnly', True)
        history.clicked.connect(host._open_history_page)
        self.retry = QPushButton('Aynı kaynakla yeniden hazırla')
        self.retry.clicked.connect(lambda: self.prepare.emit(self.last_source))
        results.addWidget(history)
        results.addWidget(self.retry)
        bottom_grid.addWidget(result, 0, 1)
        layout.addLayout(bottom_grid)
        outputs = QGroupBox('Oluşturulan Paketler')
        self.output_layout = QVBoxLayout(outputs)
        layout.addWidget(outputs)
        for section in (source_group, self.activity, recent, result, outputs):
            section.setObjectName('dashboardSection')
        layout.addStretch(1)
        self._apply_dashboard_style(dark=initial_dark)
        self.last_source = ''
        self.can_retry = False
        self.recent_buttons = []

    def refresh_navigation_icons(self, dark):
        self._apply_dashboard_style(dark=dark)
        for card, key, accent in zip(self.mode_cards, ('automatic', 'manual', 'release-center'), self._mode_accents):
            card.setIcon(navigation_icon(key, dark=dark))
            card.setStyleSheet(self._card_css(accent, dark=dark))
        for button, key in zip(self.quick_buttons, ('release-center', 'test-center', 'history', 'release-center')):
            button.setIcon(navigation_icon(key, dark=dark))

    @staticmethod
    def _panel(name):
        frame = QFrame()
        frame.setObjectName(name)
        return frame

    @staticmethod
    def _card_css(accent, dark=True):
        if dark:
            return (f'QPushButton#dashboardModeCard {{ background-color: #152841; '
                    f'border: 1px solid {accent}; border-radius: 15px; '
                    'color: #F4F8FF; text-align: left; padding: 9px 12px; '
                    'font-size: 15px; font-weight: 700; }'
                    f'QPushButton#dashboardModeCard:hover {{ background-color: #203D61; border: 2px solid {accent}; }}')
        return (f'QPushButton#dashboardModeCard {{ background-color: #ffffff; '
                f'border: 1px solid {accent}; border-radius: 15px; '
                'color: #19293b; text-align: left; padding: 9px 12px; '
                'font-size: 15px; font-weight: 700; }'
                f'QPushButton#dashboardModeCard:hover {{ background-color: #ebf2fa; border: 2px solid {accent}; }}')

    def _apply_dashboard_style(self, dark=True):
        if dark:
            self.setStyleSheet("""
                QFrame#dashboardHero { background: #142640; border: 1px solid #375679;
                    border-radius: 16px; }
                QLabel#dashboardHeroTitle { color: #F4F8FF; font-size: 21px;
                    font-weight: 800; background: transparent; }
                QLabel#dashboardSubtitle { color: #C1D0E6; font-size: 12px;
                    background: transparent; }
                QLabel#dashboardSystemStatus { color: #6CE6B4; font-size: 12px;
                    font-weight: 600; background: transparent; }
                QFrame#dashboardMetric { background: #172941; border: 1px solid #344F73;
                    border-radius: 14px; }
                QLabel#dashboardMetricLabel { color: #D9E5F5; font-weight: 600;
                    font-size: 12px; background: transparent; }
                QLabel#dashboardSectionTitle { color: #F5F8FF; font-size: 15px;
                    font-weight: 700; background: transparent; }
                QPushButton#dashboardQuickAction { background: #192F4B; color: #EAF2FF;
                    border: 1px solid #375679; border-radius: 12px; font-size: 12px;
                    font-weight: 600; padding: 10px; }
                QPushButton#dashboardQuickAction:hover { background: #25466C;
                    border-color: #478DDE; }
            """)
        else:
            self.setStyleSheet("""
                QFrame#dashboardHero { background: #ffffff; border: 1px solid #cbd5e1;
                    border-radius: 16px; }
                QLabel#dashboardHeroTitle { color: #19293b; font-size: 21px;
                    font-weight: 800; background: transparent; }
                QLabel#dashboardSubtitle { color: #475569; font-size: 12px;
                    background: transparent; }
                QLabel#dashboardSystemStatus { color: #11703e; font-size: 12px;
                    font-weight: 600; background: transparent; }
                QFrame#dashboardMetric { background: #ffffff; border: 1px solid #cbd5e1;
                    border-radius: 14px; }
                QLabel#dashboardMetricLabel { color: #334155; font-weight: 600;
                    font-size: 12px; background: transparent; }
                QLabel#dashboardSectionTitle { color: #19293b; font-size: 15px;
                    font-weight: 700; background: transparent; }
                QPushButton#dashboardQuickAction { background: #ffffff; color: #19293b;
                    border: 1px solid #cbd5e1; border-radius: 12px; font-size: 12px;
                    font-weight: 600; padding: 10px; }
                QPushButton#dashboardQuickAction:hover { background: #ebf2fa;
                    border-color: #245FA8; }
            """)

    @staticmethod
    def _move_widgets(grid, widgets, columns):
        for widget in widgets:
            grid.removeWidget(widget)
        for index, widget in enumerate(widgets):
            grid.addWidget(widget, index // columns, index % columns)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if not hasattr(self, 'mode_cards') or not hasattr(self, 'quick_buttons'):
            return
        width = self.viewport().width()
        mode_cols = 1 if width < 390 else (2 if width < 540 else 3)
        quick_cols = 2 if width < 610 else 4
        if getattr(self, '_current_mode_cols', None) != mode_cols:
            self._move_widgets(self.mode_grid, self.mode_cards, mode_cols)
            self._current_mode_cols = mode_cols
        if getattr(self, '_current_quick_cols', None) != quick_cols:
            self._move_widgets(self.quick_grid, self.quick_buttons, quick_cols)
            self._current_quick_cols = quick_cols
        if width < 520 and getattr(self, '_metric_cols', None) != 2:
            self._move_widgets(self.metrics_grid, list(self.metric_panels), 2)
        elif getattr(self, '_metric_cols', None) != 4:
            self._move_widgets(self.metrics_grid, list(self.metric_panels), 4)
        self._metric_cols = 2 if width < 520 else 4

    def output_folder(self):
        from output_paths import desktop_path, configured_output_root
        return configured_output_root() or desktop_path() / 'Package-Pilotage-Ciktilar'

    def inspect_source(self):
        from package_form_metadata import preview_fields
        raw = self.source.text().strip()
        values = preview_fields(raw)
        labels = [('version','Sürüm'),('publisher','Yayıncı'),('url','Bağlantı'),('icon','Simge')]
        if not raw:
            self.readiness.setText('Kaynak seçildiğinde sürüm, yayıncı, bağlantı ve simge durumu burada görünür.')
        else:
            self.readiness.setText(' · '.join(f'{title}: {values.get(key) or "kaynak incelemesinde belirlenecek"}' for key,title in labels)
                                  + '\nAraç durumu ayrıca kontrol edilir; bu önizleme derleme yapmaz.')

    @staticmethod
    def clear(layout):
        while layout.count():
            item = layout.takeAt(0)
            widget = item.widget()
            if widget is not None:
                widget.hide()
                widget.setParent(None)
                widget.deleteLater()

    def refresh(self):
        self.clear(self.recent_layout)
        self.recent_buttons = []
        projects = self.host.config.get('recent_package_sources', [])[:4]
        if not projects:
            from catalog import SELF_APP
            projects = []
            for project in self.host.recovery_panel.items:
                if project['id'] == SELF_APP:
                    local = self.host.recovery_panel.root / 'main.py'
                    source = str(local) if local.is_file() else ''
                elif project.get('source_type') == 'local':
                    source = project.get('source_path', '')
                else:
                    source = project.get('repository', '')
                if source:
                    projects.append({'source':source, 'name':project['name']})
            projects = projects[:4]
        unique_projects = []
        seen = set()
        for project in projects:
            identity = (project.get('name') or project.get('source') or '').strip().casefold()
            if not identity or identity in seen:
                continue
            seen.add(identity)
            unique_projects.append(project)
            if len(unique_projects) == 4:
                break
        projects = unique_projects
        for project in projects:
            button = QPushButton(project.get('name') or project['source'])
            button.setToolTip(project['source'])
            button.clicked.connect(lambda checked=False, value=project['source']: self.prepare.emit(value))
            self.recent_layout.addWidget(button)
            self.recent_buttons.append(button)
        if not projects: self.recent_layout.addWidget(QLabel('Henüz proje kullanılmadı. Yeni bir kaynak seçebilirsin.'))
        self.last_source = projects[0]['source'] if projects else ''
        self.can_retry = False
        self.clear(self.output_layout)
        try:
            from operation_history import OperationHistory
            history = OperationHistory(self.host._queue_dialog.queue.path)
            jobs = history.jobs()
            if jobs:
                job = jobs[0]
                statuses = {'completed':'Tamamlandı','failed':'Başarısız','cancelled':'Durduruldu','running':'Devam ediyor','interrupted':'Yarım kaldı','queued':'Sırada'}
                self.last_result.setText(f'{job["app"]} · {statuses.get(job["status"], job["status"])}\n{job.get("detail", "")}')
                if job['status'] in ('failed', 'interrupted', 'cancelled'):
                    from github_sync import REPOSITORIES
                    if job['app'] in REPOSITORIES:
                        self.last_source = REPOSITORIES[job['app']]
                        self.can_retry = True
                    elif job['app'] == 'generic-project' and self.host.config.get('recent_package_sources'):
                        self.can_retry = bool(self.last_source)
            shown = 0
            for job in jobs:
                if job['status'] != 'completed': continue
                for evidence in history.evidence(job['id']):
                    path = Path(evidence.get('file',''))
                    if path.suffix.lower() not in ('.exe','.zip') or not path.is_file(): continue
                    button = QPushButton(path.name + ' · Klasörde göster')
                    button.setProperty('navigationOnly', True)
                    button.clicked.connect(lambda checked=False, folder=path.parent: self.host._open_output(folder))
                    self.output_layout.addWidget(button)
                    shown += 1
                    if shown == 3: break
                if shown == 3: break
            if not shown: self.output_layout.addWidget(QLabel('Henüz kayıtlı, mevcut bir paket dosyası yok.'))
        except (OSError, ValueError, KeyError):
            self.last_result.setText('İşlem geçmişi okunamadı; ayrıntılar İşlem Geçmişi bölümünde incelenebilir.')
        # Count only real records; never display mockup statistics as facts.
        registered = [item for item in self.host.recovery_panel.items if item.get('id') != 'generic-project']
        self.metric_values['projects'].setText(str(len(registered)))
        self.metric_values['completed'].setText(str(sum(1 for item in jobs if item.get('status') == 'completed')) if 'jobs' in locals() else '—')
        self.metric_values['tests'].setText('—')  # No separately verified test-run counter.
        self.metric_values['packages'].setText(str(shown) if 'shown' in locals() else '—')
        self.system_status.setText('● İşlem çalışıyor' if self.host.thread is not None else '● Beklemede')
        self.refresh_runtime()
        self.host._refresh_button_presentation()

    def refresh_runtime(self):
        busy = self.host.thread is not None or getattr(self.host, '_operation_controls_locked', False)
        self.activity.setVisible(busy)
        for widget in (self.source, self.folder, self.file, self.start, self.retry, *self.recent_buttons):
            widget.setEnabled(not busy and (widget is not self.retry or self.can_retry))
        self.log_button.setEnabled(bool(getattr(self.host,'operation_log_lines',[])))
        model = getattr(self.host,'_overall_progress',None)
        self.progress.setVisible(busy and model is not None)
        if busy:
            self.activity_text.setText(getattr(self.host,'operation_description','İşlem devam ediyor') + '\n' + self.host.progress_phase_title.text())
            if model is not None: self.progress.setValue(model.percent())
        else:
            self.activity_text.setText('Şu anda çalışan işlem yok. Sonucun ayrıntılarını günlükten inceleyebilirsin.')
