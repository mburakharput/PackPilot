"""Compact test selection, real pytest execution and durable result review."""
from pathlib import Path
import shutil

from PySide6.QtCore import QObject, Signal, Qt, QTimer
from PySide6.QtWidgets import (QWidget, QVBoxLayout, QHBoxLayout, QLabel, QLineEdit,
    QPushButton, QComboBox, QTabWidget, QTableWidget, QTableWidgetItem, QPlainTextEdit,
    QFileDialog, QMessageBox, QCheckBox, QDoubleSpinBox, QApplication, QHeaderView, QSizePolicy)

from test_center_runner import (RegressionRunner, RunRequest, discover_tests, history_reports,
                                report_markdown, SCOPES)
from packpilot_core.ui.background_workers import CallableTaskWorker
__test__ = False

ROUTES = {'tests-home': 0, 'tests-source': 1, 'tests-ui': 2, 'tests-pipeline': 3, 'tests-history': 4}
LABELS = {'completed': 'Tamamlandı', 'failed': 'Başarısız', 'blocked': 'Engellendi',
          'cancelled': 'Durduruldu', 'timeout': 'Süre sınırı', 'source': 'Kaynak/teknoloji',
          'ui': 'Arayüz', 'pipeline': 'Paketleme/yayın', 'full': 'Tam regresyon'}


class PanelSignals(QObject):
    log = Signal(str)
    result = Signal(object)
    progress = Signal(object)


class TestCenterPanel(QWidget):
    def __init__(self, host, *, source_root=None, history_root=None):
        super().__init__(host.stage_stack)
        self.host = host
        self.setObjectName('regressionTestCenter')
        self.history_root = Path(history_root) if history_root else Path.home() / '.paketleme-merkezi' / 'test-center'
        self.signals = PanelSignals(self)
        self.signals.log.connect(self._append_log)
        self.signals.result.connect(self._finished)
        self.signals.progress.connect(self._progress)
        self.runner = RegressionRunner(on_log=self.signals.log.emit, on_result=self.signals.result.emit,
                                       on_progress=self.signals.progress.emit)
        self.run_worker = None
        self._workers = set()
        self._catalogue_id = 0
        self._catalogue_root = None
        self.running = False
        self._close_when_done = None
        self._reports = []
        self._last_report = None
        outer = QVBoxLayout(self)
        outer.setContentsMargins(16, 12, 16, 12)
        self.source_information = QLabel()
        self.source_information.setTextFormat(Qt.PlainText)
        self.source_information.setWordWrap(True)
        outer.addWidget(self.source_information)
        source_row = QHBoxLayout()
        self.source = QLineEdit(str(source_root or Path(__file__).resolve().parent))
        self.source.setAccessibleName('PackPilot test kaynak klasörü')
        self.source.editingFinished.connect(self.load_catalogue)
        choose = QPushButton('Test kaynağı seç…')
        choose.clicked.connect(self.choose_source)
        source_row.addWidget(self.source, 1)
        source_row.addWidget(choose)
        refresh = QPushButton('Yenile')
        refresh.clicked.connect(lambda: self.load_catalogue(force=True))
        source_row.addWidget(refresh)
        outer.addLayout(source_row)
        self.tabs = QTabWidget()
        self.tables = {}
        overview = QWidget()
        overview_layout = QVBoxLayout(overview)
        self.summary = QLabel('Henüz test sonucu yok. Statik keşif, test başarısı sayılmaz.')
        self.summary.setWordWrap(True)
        self.summary.setTextFormat(Qt.PlainText)
        overview_layout.addWidget(self.summary)
        self.progress_label = QLabel('')
        self.progress_label.setObjectName('testCenterProgress')
        self.progress_label.setWordWrap(True)
        self.progress_label.setTextFormat(Qt.PlainText)
        overview_layout.addWidget(self.progress_label)
        self.environment_note = QLabel('Testler ayrı bir işlemde ve geçici kullanıcı alanında çalışır. '
            'Varsayılan koşu canlı GitHub erişimi, güvenilir imza veya yayın izni vermez.')
        self.environment_note.setWordWrap(True)
        overview_layout.addWidget(self.environment_note)
        windows_checks = QPushButton('Windows ve CI kontrollerini aç')
        from test_center_workspace import _open_legacy_test_area_chooser
        windows_checks.clicked.connect(lambda: _open_legacy_test_area_chooser(host))
        overview_layout.addWidget(windows_checks)
        overview_layout.addStretch()
        self.tabs.addTab(overview, 'Genel Bakış')
        for scope, title in (('source', 'Kaynak ve Teknoloji'), ('ui', 'Uygulama ve Arayüz'),
                             ('pipeline', 'Paketleme ve Yayın')):
            page = QWidget()
            layout = QVBoxLayout(page)
            table = QTableWidget(0, 2)
            table.setHorizontalHeaderLabels(['Çalıştır', 'Test dosyası'])
            table.horizontalHeader().setSectionResizeMode(1, QHeaderView.Stretch)
            table.setSelectionBehavior(QTableWidget.SelectRows)
            table.setEditTriggers(QTableWidget.NoEditTriggers)
            self.tables[scope] = table
            layout.addWidget(table)
            if scope == 'source':
                project = QPushButton('Seçilen uygulamanın proje testlerini aç')
                project.clicked.connect(lambda: host._open_expert_section('expert-test'))
                layout.addWidget(project)
            self.tabs.addTab(page, title)
        history = QWidget()
        history_layout = QVBoxLayout(history)
        filters = QHBoxLayout()
        self.history_status = QComboBox()
        self.history_status.addItem('Bütün sonuçlar', None)
        for value in ('completed', 'failed', 'blocked', 'cancelled', 'timeout'):
            self.history_status.addItem(LABELS[value], value)
        self.history_scope = QComboBox()
        self.history_scope.addItem('Bütün kapsamlar', None)
        for value in SCOPES:
            self.history_scope.addItem(LABELS[value], value)
        self.minimum_seconds = QDoubleSpinBox()
        self.minimum_seconds.setRange(0, 7200)
        self.minimum_seconds.setSuffix(' sn ve üzeri')
        for control in (self.history_status, self.history_scope, self.minimum_seconds):
            filters.addWidget(control)
        self.history_status.currentIndexChanged.connect(self._render_history)
        self.history_scope.currentIndexChanged.connect(self._render_history)
        self.minimum_seconds.valueChanged.connect(self._render_history)
        history_layout.addLayout(filters)
        self.history_table = QTableWidget(0, 4)
        self.history_table.setHorizontalHeaderLabels(['Tarih', 'Kapsam', 'Sonuç', 'Süre'])
        self.history_table.horizontalHeader().setSectionResizeMode(0, QHeaderView.Stretch)
        self.history_table.setEditTriggers(QTableWidget.NoEditTriggers)
        self.history_table.cellClicked.connect(self._select_report)
        history_layout.addWidget(self.history_table)
        self.report_view = QPlainTextEdit()
        self.report_view.setReadOnly(True)
        history_layout.addWidget(self.report_view)
        self.tabs.addTab(history, 'Geçmiş ve Raporlar')
        outer.addWidget(self.tabs, 1)
        controls = QHBoxLayout()
        self.scope = QComboBox()
        for value in SCOPES:
            self.scope.addItem(LABELS[value], value)
        self.continue_on_failure = QCheckBox('Hata olsa da diğer testlere devam et')
        self.continue_on_failure.setChecked(False)
        self.continue_on_failure.setToolTip('Yalnızca Test Merkezi için geçerlidir; derleme testleri ilk hatada durur.')
        self.start = QPushButton('Testleri başlat')
        self.start.clicked.connect(self.start_tests)
        self.stop = QPushButton('Durdur')
        self.stop.setEnabled(False)
        self.stop.clicked.connect(self.runner.stop)
        self.export = QPushButton('Raporu kaydet…')
        self.export.clicked.connect(self.export_report)
        self.rerun_failed = QPushButton('Yalnız başarısızları tekrar çalıştır')
        self.rerun_failed.setObjectName('testCenterRerunFailedBtn')
        self.rerun_failed.clicked.connect(self.rerun_failed_tests)
        self.resume_run = QPushButton('Kesintiden devam et')
        self.resume_run.setObjectName('testCenterResumeBtn')
        self.resume_run.clicked.connect(self.resume_interrupted)
        self.category_filter = QComboBox()
        self.category_filter.setObjectName('testCenterCategoryFilter')
        self.category_filter.addItem('Tüm kategoriler (10)', None)
        from packpilot_core.services.test_center_service import TEST_CATEGORIES
        for cat_code, cat_title in TEST_CATEGORIES:
            self.category_filter.addItem(cat_title, cat_code)
        self.category_filter.currentIndexChanged.connect(self._apply_category_filter)
        for control in (self.scope, self.category_filter, self.continue_on_failure,
                        self.start, self.rerun_failed, self.resume_run, self.stop, self.export):
            controls.addWidget(control)
        outer.addLayout(controls)
        log_controls = QHBoxLayout()
        show_log = QCheckBox('İşlem günlüğünü göster')
        copy = QPushButton('Günlüğü kopyala')
        copy.clicked.connect(lambda: QApplication.clipboard().setText(self.log.toPlainText()))
        save_log = QPushButton('Günlüğü kaydet…')
        save_log.clicked.connect(self.save_log)
        for control in (show_log, copy, save_log):
            log_controls.addWidget(control)
        outer.addLayout(log_controls)
        self.log = QPlainTextEdit()
        self.log.setReadOnly(True)
        self.log.setMaximumBlockCount(5000)
        self.log.setMaximumHeight(160)
        self.log.hide()
        show_log.toggled.connect(self.log.setVisible)
        outer.addWidget(self.log)
        for button in self.findChildren(QPushButton):
            button.setProperty('skipButtonStandardization', True)
            button.setMinimumWidth(0)
            button.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Fixed)
            button.setMinimumHeight(36)
        self.tabs.currentChanged.connect(self._tab_changed)
        self.refresh_source_information()
        self.load_catalogue()
        self.load_history()

    def refresh_source_information(self):
        from source_intelligence_summary import shared_evidence_summary, shared_group_details
        information = self.host.current_source_information()
        self.source_information.setText(shared_evidence_summary(information))
        self.source_information.setToolTip(shared_group_details(information))

    def _tab_changed(self, index):
        route = next((key for key, value in ROUTES.items() if value == index), 'tests-home')
        self.host._mark_primary_navigation('test-center', route=route)
        if index in (1, 2, 3):
            self.scope.setCurrentIndex(self.scope.findData({1: 'source', 2: 'ui', 3: 'pipeline'}[index]))

    def choose_source(self):
        selected = QFileDialog.getExistingDirectory(self, 'PackPilot test kaynak klasörünü seç', self.source.text())
        if selected:
            self.source.setText(selected)
            self.load_catalogue()

    def _apply_category_filter(self, _index=0):
        selected_cat = self.category_filter.currentData()
        from packpilot_core.services.test_center_service import classify_test_file
        for table in self.tables.values():
            for row in range(table.rowCount()):
                item = table.item(row, 1)
                if item is None:
                    continue
                visible = (selected_cat is None) or (classify_test_file(item.text()) == selected_cat)
                table.setRowHidden(row, not visible)

    def _catalogue_files(self):
        return {table.item(row, 1).text() for table in self.tables.values()
                for row in range(table.rowCount()) if table.item(row, 1) is not None}

    def _launch(self, request):
        self.log.clear()
        self.running = True
        self.start.setEnabled(False)
        self.stop.setEnabled(True)
        self.source.setEnabled(False)
        self.continue_on_failure.setEnabled(False)
        self.progress_label.setText('Test toplama başladı; toplam sayı henüz bilinmiyor.')
        self.summary.setText('Testler çalışıyor. Sonuç raporu bekleniyor…')
        try:
            self.runner.prepare(request)
            worker = CallableTaskWorker(lambda: self.runner.run_prepared(request),
                                        context=('run', 0), parent=self)
            worker.completed.connect(self._task_completed)
            self._workers.add(worker)
            worker.finished.connect(self._worker_finished)
            self.run_worker = worker
            worker.start()
        except (ValueError, OSError) as exc:
            self.running = False
            self.start.setEnabled(True)
            self.stop.setEnabled(False)
            self.source.setEnabled(True)
            self.continue_on_failure.setEnabled(True)
            self.summary.setText(str(exc))

    def _worker_finished(self):
        worker = self.sender()
        self._workers.discard(worker)
        if self.run_worker is worker:
            self.run_worker = None
        if worker is not None:
            worker.deleteLater()
        self._maybe_close_after_run()

    def _maybe_close_after_run(self):
        worker_active = any(worker.isRunning() for worker in self._workers)
        if self._close_when_done is not None and not self.running and not worker_active:
            callback, self._close_when_done = self._close_when_done, None
            QTimer.singleShot(0, callback)

    def _progress(self, data):
        total = data.get('total')
        if total:
            remaining = max(0, total - data['done'])
            text = f"{data['done']}/{total} test (%{data['percent']}) · kalan {remaining} · "
        else:
            text = f"{data['done']} test tamamlandı · kalan bilinmiyor (toplam bilinmiyor) · "
        text += (f"başarılı {data['passed']} · başarısız {data['failed']} · "
                 f"hata {data.get('errors', 0)} · atlanan {data['skipped']}")
        if data.get('current'):
            text += '\nSon tamamlanan: ' + data['current']
        self.progress_label.setText(text)

    def rerun_failed_tests(self):
        failed = []
        if isinstance(self._last_report, dict):
            for entry in self._last_report.get('failed_tests', ()) or ():
                nodeid = entry.get('nodeid') if isinstance(entry, dict) else str(entry)
                if nodeid:
                    failed.append(nodeid)
            if not failed:
                from test_center_runner import failed_nodeids
                failed = failed_nodeids(self._last_report.get('cases'),
                                        self._last_report.get('selected_files') or self._catalogue_files())
        if not failed:
            QMessageBox.information(self, 'Test Merkezi', 'Tekrar çalıştırılacak başarısız test kaydı bulunamadı.')
            return []
        from packpilot_core.services.test_center_service import build_rerun_failed_command
        cmd = build_rerun_failed_command(failed)
        self.log.appendPlainText('Yalnız başarısız testler komutu: ' + ' '.join(cmd))
        known = self._catalogue_files()
        if not self.running and all(n.split('::', 1)[0] in known for n in failed):
            files = tuple(dict.fromkeys(n.split('::', 1)[0] for n in failed))
            self._launch(RunRequest(Path(self.source.text().strip()), self.history_root, scope='full',
                selected=files, nodeids=tuple(failed), authorized=True,
                source_information=self.host.current_source_information() or {},
                continue_on_failure=True))
        return cmd

    def resume_interrupted(self):
        from test_center_runner import completed_nodeids, test_sources_digest
        report = next((r for r in self._reports if r.get('status') in ('cancelled', 'timeout')
                       and r.get('report_directory') and r.get('selected_files')), None)
        if self.running or report is None:
            QMessageBox.information(self, 'Test Merkezi', 'Devam edilecek kesintiye uğramış çalışma bulunamadı.')
            return None
        known = self._catalogue_files()
        files = tuple(f for f in report['selected_files'] if f in known)
        if len(files) != len(report['selected_files']):
            QMessageBox.information(self, 'Test Merkezi', 'Kesilen çalışmanın test dosyaları güncel kaynakla eşleşmiyor.')
            return None
        try:
            current_digest = test_sources_digest(Path(self.source.text().strip()), files)
        except OSError:
            QMessageBox.information(self, 'Test Merkezi', 'Kesilen çalışmanın test kaynakları okunamıyor; devam edilemedi.')
            return None
        if not report.get('test_sources_sha256') or current_digest != report['test_sources_sha256']:
            QMessageBox.information(self, 'Test Merkezi',
                'Kesilen çalışmanın test içeriği değişmiş. Eski sonuçlar atlanmadan yeni bir koşu başlatın.')
            return None
        done = tuple(completed_nodeids(Path(report['report_directory']) / 'journal.log'))
        self.log.appendPlainText(f'Kesintiden devam: {len(done)} tamamlanmış test yeniden çalıştırılmayacak.')
        self._launch(RunRequest(Path(self.source.text().strip()), self.history_root, scope='full',
            selected=files, deselect=done, authorized=True,
            source_information=self.host.current_source_information() or {},
            continue_on_failure=self.continue_on_failure.isChecked(),
            expected_test_sources_sha256=report['test_sources_sha256']))
        return done

    def load_catalogue(self, *, force=False):
        if not force and self.source.text().strip() == self._catalogue_root:
            return
        self._catalogue_root = self.source.text().strip()
        self._catalogue_id += 1
        generation, root = self._catalogue_id, self.source.text().strip()
        self.start.setEnabled(False)
        self.start.setToolTip('Test dosyaları arka planda listeleniyor…')
        worker = CallableTaskWorker(lambda: discover_tests(root),
                                    context=('catalogue', generation), parent=self)
        worker.completed.connect(self._task_completed)
        worker.finished.connect(self._worker_finished)
        self._workers.add(worker)
        worker.start()

    def _task_completed(self, context, result, error):
        kind, generation = context
        if error is not None:
            if kind == 'run':
                self.running = False
                self.start.setEnabled(True)
                self.stop.setEnabled(False)
                self.source.setEnabled(True)
                self.continue_on_failure.setEnabled(True)
                self.summary.setText('Test koşusu başlatılamadı: ' + str(error))
                self._maybe_close_after_run()
                return
            result = str(error)
        if kind == 'catalogue':
            self._catalogue_loaded(generation, result)
        elif kind == 'history':
            self._history_loaded(result if isinstance(result, list) else [])

    def _catalogue_loaded(self, generation, rows):
        if generation != self._catalogue_id:
            return
        for table in self.tables.values():
            table.setRowCount(0)
        if isinstance(rows, str):
            self.summary.setText('Test kaynağı kullanılamıyor: ' + rows)
            return
        for record in rows:
            table = self.tables[record['scope']]
            row = table.rowCount()
            table.insertRow(row)
            check = QTableWidgetItem()
            check.setFlags(Qt.ItemIsEnabled | Qt.ItemIsUserCheckable)
            check.setCheckState(Qt.Checked)
            table.setItem(row, 0, check)
            table.setItem(row, 1, QTableWidgetItem(record['path']))
        self.start.setEnabled(bool(rows) and not self.running)
        self.start.setToolTip('Seçilen test kodunu ayrı pytest işlemiyle çalıştır')
        if rows and self._last_report is None:
            self.summary.setText(f'{len(rows)} test dosyası listelendi. Henüz test çalıştırılmadı.')
        if not rows:
            self.summary.setText('Bu kurulumda test kaynakları yok. Testleri içeren PackPilot kaynak klasörünü seçin.')

    def start_tests(self):
        if self.running:
            return
        scope = self.scope.currentData()
        selected = []
        for key, table in self.tables.items():
            if scope != 'full' and key != scope:
                continue
            selected.extend(table.item(row, 1).text() for row in range(table.rowCount())
                            if scope == 'full' or table.item(row, 0).checkState() == Qt.Checked)
        if not selected:
            QMessageBox.information(self, 'Test seçimi gerekli', 'Çalıştırılacak test dosyalarını seçin.')
            return
        information = self.host.current_source_information() or {}
        request = RunRequest(Path(self.source.text().strip()), self.history_root,
            scope=scope, selected=tuple(selected), authorized=True, source_information=information,
            continue_on_failure=self.continue_on_failure.isChecked())
        self._launch(request)

    def _append_log(self, text):
        self.log.appendPlainText(text.rstrip())

    def _finished(self, report):
        self.running = False
        self.start.setEnabled(True)
        self.stop.setEnabled(False)
        self.source.setEnabled(True)
        self.continue_on_failure.setEnabled(True)
        self._last_report = report
        counts = report.get('counts')
        summary = LABELS.get(report['status'], report['status']) + f" · {report['seconds']:.1f} sn"
        if counts is None:
            summary += ' · Sonuç sayıları bilinmiyor; günlük ve ortam engelini inceleyin.'
        else:
            summary += ('\nBaşarılı: {passed} · Başarısız: {failed} · Hata: {errors} · '
                        'Atlanan: {skipped} · Beklenen başarısızlık: {xfail} · '
                        'Beklenmeyen başarı: {xpass} · Ortam engeli: {blocked}').format(**counts)
        if report.get('reason'):
            summary += '\n' + report['reason']
        self.summary.setText(summary)
        self.report_view.setPlainText(report_markdown(report))
        self.load_history()
        self._maybe_close_after_run()

    def load_history(self):
        worker = CallableTaskWorker(lambda: history_reports(self.history_root),
                                    context=('history', 0), parent=self)
        worker.completed.connect(self._task_completed)
        worker.finished.connect(self._worker_finished)
        self._workers.add(worker)
        worker.start()

    def _history_loaded(self, reports):
        self._reports = reports
        self._render_history()

    def _render_history(self, *_args):
        self.history_table.setRowCount(0)
        for report in self._reports:
            if (self.history_status.currentData() not in (None, report['status'])
                    or self.history_scope.currentData() not in (None, report['scope'])
                    or report.get('seconds', 0) < self.minimum_seconds.value()):
                continue
            row = self.history_table.rowCount()
            self.history_table.insertRow(row)
            for column, value in enumerate((report['started_at'], LABELS.get(report['scope']),
                                           LABELS.get(report['status']), f"{report.get('seconds', 0):.2f} sn")):
                item = QTableWidgetItem(str(value))
                item.setData(Qt.UserRole, report)
                self.history_table.setItem(row, column, item)

    def _select_report(self, row, column):
        report = self.history_table.item(row, column).data(Qt.UserRole)
        self._last_report = report
        self.report_view.setPlainText(report_markdown(report))

    def export_report(self):
        if not self._last_report:
            QMessageBox.information(self, 'Test raporu', 'Önce bir test çalıştırın veya geçmişten sonuç seçin.')
            return
        target, _ = QFileDialog.getSaveFileName(self, 'Test raporunu kaydet', 'PackPilot-Test-Raporu.json',
            'JSON raporu (*.json);;Markdown raporu (*.md);;JUnit XML raporu (*.xml)')
        if not target:
            return
        source = Path(self._last_report['report_directory']) / ({'.xml': 'junit.xml', '.md': 'report.md'}.get(Path(target).suffix.lower(), 'report.json'))
        try:
            shutil.copyfile(source, target)
        except OSError:
            QMessageBox.warning(self, 'Rapor kaydedilemedi', 'Bu çalışma için seçilen rapor biçimi oluşmamış veya hedefe yazılamıyor.')

    def save_log(self):
        target, _ = QFileDialog.getSaveFileName(self, 'Test günlüğünü kaydet', 'PackPilot-Test-Gunlugu.txt', 'Metin dosyası (*.txt)')
        if target:
            try:
                Path(target).write_text(self.log.toPlainText(), encoding='utf-8')
            except OSError:
                QMessageBox.warning(self, 'Günlük kaydedilemedi', 'Hedef dosyaya yazılamıyor.')

    def request_close(self, callback):
        worker_active = any(worker.isRunning() for worker in self._workers)
        if self.running or worker_active:
            self._close_when_done = callback
            if self.running:
                self.runner.stop()
            return False
        return True


def open_regression_tests(host, route):
    if not hasattr(host, 'regression_test_panel'):
        host.regression_test_panel = TestCenterPanel(host)
        host.stage_stack.addWidget(host.regression_test_panel)
    panel = host.regression_test_panel
    panel.refresh_source_information()
    panel.tabs.setCurrentIndex(ROUTES[route])
    if route in ('tests-source', 'tests-ui', 'tests-pipeline'):
        panel.scope.setCurrentIndex(panel.scope.findData({'tests-source': 'source', 'tests-ui': 'ui', 'tests-pipeline': 'pipeline'}[route]))
    host.stage_stack.setCurrentWidget(panel)
    host.work_surface.show()
    host.result_panel.hide()
    host.sidebar.hide()
    host.current_stage_title.hide()
    host.current_stage_hint.hide()
    host.section_navigation.show()
    host._mark_primary_navigation('test-center', route=route)
    host._enable_navigation_controls()
