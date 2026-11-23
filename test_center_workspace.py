"""Standalone Test Merkezi chooser. Reuses real test handlers; never simulates results.

The project-test stage remains in Expert Mode. The older embedded Windows
Test Center is not cloned: its one instance and persisted sessions are reused.
"""
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QWidget, QVBoxLayout, QScrollArea, QGridLayout, QFrame
from expert_chooser_card import ExpertChooserCard
from responsive_layout_rules import expert_card_columns

# name, brief capability description, icon (shared Expert visual vocabulary)
# Source and package checks reuse existing validated operations. New categories
# without a dedicated runner have honest, read-only detail pages (no fake pass).
# route, heading, description, Expert icon, implementation status
TEST_AREAS = (
    ('tests-source', 'Kaynak Kod Testleri',
     'pytest, Jest, Vitest, xUnit, Cargo test, Go test', 'expert-test', 'connected'),
    ('tests-package', 'Paket Testleri',
     'ZIP, EXE, bağımlılıklar, paket içeriği, SHA-256', 'expert-package', 'connected'),
    ('tests-windows', 'Windows Testleri',
     'Başlatma, çökme, izinler, mimari ve uyumluluk', 'expert-build', 'connected'),
    ('tests-install', 'Kurulum Testleri',
     'Temiz kurulum, güncelleme, kaldırma, kalıntılar', 'expert-package', 'connected'),
    ('tests-security', 'Güvenlik Testleri',
     'İmza, manifest, gizli bilgiler, dosya bütünlüğü', 'expert-sign', 'connected'),
    ('tests-ci', 'GitHub / CI Testleri',
     'Workflow, PR, commit ve kontrol sonuçları', 'expert-release', 'available'),
    ('tests-performance', 'Performans Testleri',
     'Başlatma süresi, CPU, RAM, disk kullanımı', 'expert-build', 'available'),
    ('tests-release', 'Yayın Öncesi Kontrol',
     'Test sonuçları, paket ve yayın uygunluğu', 'expert-release', 'available'),
)

# Progress is never inferred from a card visit: these are feature capabilities.
TEST_AREA_STATUS = {
    route: ('Mevcut işlev bağlantısı' if state == 'connected'
            else 'Bağımsız, salt okunur kontrol; işlem başlatmadan önce girdi gerekir')
    for route, _title, _hint, _icon, state in TEST_AREAS
}


def open_test_center_overview(host):
    """Show the approved eight equal Test Merkezi cards, as in Expert Mode."""
    _open_legacy_test_area_chooser(host)


def _open_legacy_test_area_chooser(host):
    if not hasattr(host, 'test_center_overview_page'):
        page = QWidget(host.stage_stack)
        page.setObjectName('testCenterChooser')
        outer = QVBoxLayout(page)
        outer.setContentsMargins(16, 12, 16, 12)
        outer.setSpacing(12)
        scroll = QScrollArea(page)
        scroll.setObjectName('testCenterChooserScroll')
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        panel = QWidget(scroll)
        panel.setObjectName('testCenterChooserBody')
        content = QVBoxLayout(panel)
        content.setContentsMargins(0, 4, 6, 4)
        content.setSpacing(0)
        grid = QGridLayout()
        grid.setContentsMargins(0, 0, 0, 0)
        grid.setHorizontalSpacing(12)
        grid.setVerticalSpacing(12)
        content.addLayout(grid)
        content.addStretch(1)
        host.test_center_cards = []
        for route, title, hint, icon_route, state in TEST_AREAS:
            card = ExpertChooserCard(icon_route, title, description=hint,
                dark=host.theme.currentIndex() == 0, featured=False)
            card.setProperty('navigationRoute', route)
            card.setToolTip(TEST_AREA_STATUS[route])
            card.clicked.connect(lambda checked=False, r=route:
                                 host._navigation_activate_route(r))
            grid.addWidget(card, len(host.test_center_cards), 0)
            host.test_center_cards.append(card)
        scroll.setWidget(panel)
        outer.addWidget(scroll, 1)
        host.test_center_grid = grid
        host.test_center_overview_page = page
        host.stage_stack.addWidget(page)
    host.stage_stack.setCurrentWidget(host.test_center_overview_page)
    host.work_surface.show()
    host.result_panel.hide()
    host.sidebar.hide()
    host.current_stage_title.hide()
    host.current_stage_hint.hide()
    host.section_navigation.show()
    host._mark_primary_navigation('test-center', route='tests-home')
    reflow_test_center_cards(host)
    host._refresh_button_presentation()
    host._enable_navigation_controls()


def reflow_test_center_cards(host):
    cards = getattr(host, 'test_center_cards', ())
    grid = getattr(host, 'test_center_grid', None)
    if not cards or grid is None:
        return
    columns = expert_card_columns(host.stage_stack.width())
    if getattr(host, '_test_center_columns', None) == columns:
        return
    host._test_center_columns = columns
    for card in cards:
        grid.removeWidget(card)
    for i, card in enumerate(cards):
        grid.addWidget(card, i // columns, i % columns)
    for col in range(2):
        grid.setColumnStretch(col, 1 if col < columns else 0)


def _open_extra_check_area(host, route):
    """Dedicated check page with an explicit start and a non-blocking worker."""
    from PySide6.QtWidgets import (QLabel, QPushButton, QLineEdit, QSpinBox,
                                    QPlainTextEdit, QHBoxLayout, QFileDialog)
    from PySide6.QtCore import QObject, QThread, Signal
    entries = {area[0]: area for area in TEST_AREAS}
    _, title, hint, _icon, _state = entries[route]
    pages = getattr(host, '_test_center_detail_pages', None)
    if pages is None:
        pages = host._test_center_detail_pages = {}
    if route not in pages:
        page = QWidget(host.stage_stack)
        page.setObjectName('testCenterDetailPage')
        layout = QVBoxLayout(page)
        layout.setContentsMargins(20, 18, 20, 18)
        layout.setSpacing(10)
        heading = QLabel(title, page)
        heading.setObjectName('sectionHeading')
        layout.addWidget(heading)
        description = QLabel(hint, page)
        description.setWordWrap(True)
        layout.addWidget(description)
        fields = QHBoxLayout()
        inputs = []
        if route == 'tests-ci':
            app = QLineEdit(page)
            app.setPlaceholderText('Kayıtlı uygulama kimliği')
            number = QSpinBox(page)
            number.setRange(1, 99999999)
            number.setPrefix('PR #')
            inputs = [app, number]
        elif route == 'tests-performance':
            pid = QSpinBox(page)
            pid.setRange(1, 2**31 - 1)
            pid.setPrefix('PID: ')
            inputs = [pid]
        else:
            for caption in ('EXE/ZIP dosyasını seç', 'paket-kaydi.json dosyasını seç'):
                field = QLineEdit(page)
                field.setPlaceholderText(caption)
                browse = QPushButton('Seç…', page)
                browse.clicked.connect(lambda checked=False, f=field: f.setText(
                    QFileDialog.getOpenFileName(page, 'Dosya seç')[0] or f.text()))
                fields.addWidget(field, 2)
                fields.addWidget(browse, 0)
                inputs.append(field)
        for field in inputs if route in {'tests-ci', 'tests-performance'} else ():
            fields.addWidget(field)
        layout.addLayout(fields)
        result = QPlainTextEdit(page)
        result.setReadOnly(True)
        result.setPlaceholderText('Kontrol henüz başlatılmadı.')
        result.setObjectName('testCenterReadOnlyResult')
        layout.addWidget(result, 1)
        buttons = QHBoxLayout()
        start = QPushButton('Kontrol Et', page)
        start.setObjectName('testCenterRunCheck')
        back = QPushButton('← Test alanlarına dön', page)
        back.setObjectName('testCenterReturnButton')
        back.clicked.connect(lambda checked=False: host._open_test_center_overview())
        buttons.addWidget(back)
        buttons.addWidget(start)
        layout.addLayout(buttons)

        class CheckWorker(QObject):
            finished = Signal(str)
            failed = Signal(str)

            def __init__(self, args):
                super().__init__()
                self.args = args

            def execute(self):
                try:
                    from test_center_extra_checks import github_pr_status, process_snapshot, package_preflight
                    if route == 'tests-ci':
                        message = github_pr_status(*self.args)
                    elif route == 'tests-performance':
                        message = process_snapshot(*self.args)
                    else:
                        message = package_preflight(*self.args)
                except Exception as exc:
                    self.failed.emit(str(exc))
                else:
                    self.finished.emit(message)

        def start_check():
            if getattr(page, '_running_thread', None) is not None:
                return
            arguments = ((inputs[0].text().strip(), inputs[1].value()) if route == 'tests-ci'
                         else (inputs[0].value(),) if route == 'tests-performance'
                         else (inputs[0].text().strip(), inputs[1].text().strip()))
            start.setEnabled(False)
            result.setPlainText('Kontrol çalışıyor…')
            thread = QThread(page)
            worker = CheckWorker(arguments)
            worker.moveToThread(thread)
            page._running_thread = thread
            page._running_worker = worker
            thread.started.connect(worker.execute)
            worker.finished.connect(lambda text: result.setPlainText(text))
            worker.failed.connect(lambda text: result.setPlainText('Kontrol tamamlanamadı: ' + text))
            worker.finished.connect(thread.quit)
            worker.failed.connect(thread.quit)
            thread.finished.connect(worker.deleteLater)
            def cleanup():
                page._running_thread = None
                page._running_worker = None
                start.setEnabled(True)
            thread.finished.connect(cleanup)
            thread.start()

        start.clicked.connect(start_check)
        host.stage_stack.addWidget(page)
        pages[route] = page
    host.stage_stack.setCurrentWidget(pages[route])
    host.work_surface.show()
    host.result_panel.hide()
    host.sidebar.hide()
    host.current_stage_title.hide()
    host.current_stage_hint.hide()
    host.section_navigation.show()
    host._mark_primary_navigation('test-center', route=route)
    host._refresh_button_presentation()
    host._enable_navigation_controls()


def open_test_center_route(host, route):
    from test_center_panel import ROUTES, open_regression_tests
    if route == 'tests-home':
        open_test_center_overview(host)
        return
    if route in ROUTES:
        open_regression_tests(host, route)
        return
    if route not in {area[0] for area in TEST_AREAS}:
        raise ValueError('Bilinmeyen test alanı: ' + str(route))
    if route in ('tests-ci', 'tests-performance', 'tests-release'):
        _open_extra_check_area(host, route)
        return
    # Existing verified Windows test-session implementation is reused.
    # Each capability has a focused entry; no test is started by navigation.
    host._open_windows_test_center()
    tool = host._windows_test_dialog
    if route == 'tests-install':
        tool.table.setCurrentCell(0, 0)
    elif route == 'tests-package':
        tool.table.setCurrentCell(1, 0)
    elif route == 'tests-security':
        tool.extra_files_toggle.setChecked(True)
    host._mark_primary_navigation('test-center', route=route)
