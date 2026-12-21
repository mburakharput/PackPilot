"""Read-only, bounded 12-group presentation for Expert Mode source inspection.

No reader work, file access, execution, or verification happens in this module.
The display data is always taken from the currently selected fresh snapshot.
"""
from collections.abc import Mapping

GROUPS = (
    ('identity', 'Uygulama Kimliği'), ('visuals', 'Görseller ve Simgeler'),
    ('architecture', 'Mimari ve Teknoloji'), ('structure', 'Dosya Yapısı'),
    ('dependencies', 'Bağımlılıklar'), ('quality', 'Kalite ve Test'),
    ('build', 'Derleme'), ('installer', 'Kurulum'),
    ('security', 'Güvenlik'), ('source', 'Kaynak Kanıtları'),
    ('release', 'Yayın'), ('rules', 'Diğer Kapsam'),
)
MAX_ROWS = 120
MAX_TEXT = 256
SENSITIVE = ('secret', 'password', 'token', 'private_key', 'api_key', 'credential',
             'access_key', 'authorization', 'signing_key')


def _safe(value, limit=MAX_TEXT):
    if not isinstance(value, (str, int, float, bool)):
        return ''
    return ''.join(ch for ch in str(value)[:limit] if ch.isprintable() and ch not in '<>')


def _rows(value):
    return value[:MAX_ROWS] if isinstance(value, list) else []


def presentation(snapshot):
    """Prepare a bounded view; never infer verification from missing evidence."""
    if not isinstance(snapshot, Mapping) or snapshot.get('execution_authorized') is not False:
        return {'ready': False, 'total': 0, 'technologies': 0, 'conflicts': 0,
                'groups': [{'key': k, 'title': t, 'status': 'not_ready', 'rows': []}
                           for k, t in GROUPS]}
    capabilities = snapshot.get('capabilities')
    evidence = capabilities.get('groups') if isinstance(capabilities, Mapping) else None
    if not isinstance(evidence, Mapping):
        return presentation(None)
    raw_conflicts = snapshot.get('conflicts')
    conflict_count = min(len(raw_conflicts), 99) if isinstance(raw_conflicts, (dict, list)) else 0
    tech = _safe(snapshot.get('technology', ''), 100)
    routes = capabilities.get('routing')
    families = routes.get('detected_families') if isinstance(routes, Mapping) else []
    tech_count = len(families) if isinstance(families, list) else 0
    if not tech_count and tech:
        tech_count = 1
    result = []
    for key, title in GROUPS:
        raw = snapshot.get('evidence') if key == 'identity' else evidence.get(key)
        facts = []
        for row in _rows(raw):
            if not isinstance(row, Mapping):
                continue
            field = _safe(row.get('field'), 72)
            source = _safe(row.get('source'), 160)
            rule = _safe(row.get('rule'), 100)
            value = ('[gizli değer gösterilmez]' if any(x in field.casefold() for x in SENSITIVE)
                     else _safe(row.get('value')))
            if not field and not value:
                continue
            facts.append({'field': field, 'value': value, 'source': source, 'rule': rule,
                          'confidence': _safe(row.get('confidence', 'aday'), 40)})
        result.append({'key': key, 'title': title,
                       'status': 'observed' if facts else 'not_found',
                       'rows': facts})
    return {'ready': True, 'total': sum(len(g['rows']) for g in result),
            'technologies': min(tech_count, 99), 'technology': tech,
            'conflicts': conflict_count, 'groups': result}


def summary_label(model, *, pending=False, error=False, selected=False):
    if not selected:
        return 'Kaynak Analizi  ·  Kaynak seçilmedi  ▾'
    if pending:
        return 'Kaynak Analizi  ·  İnceleniyor…  ▾'
    if error:
        return 'Kaynak Analizi  ·  Kaynak incelemesi başarısız  ▾'
    if not model['ready']:
        return 'Kaynak Analizi  ·  Henüz kanıt yok  ▾'
    return (f"Kaynak Analizi  ·  {model['total']} kanıt  ·  "
            f"{model['technologies']} teknoloji ailesi  ·  {model['conflicts']} çelişki  ▾")


def format_details(group):
    """Plain-text evidence, with no HTML interpolation or execution."""
    if not group['rows']:
        return ('Bu bilgi grubunda desteklenen okuyucularla kaynak kanıtı bulunmadı. '
                'Bu durum özelliğin projede olmadığı anlamına gelmez.')
    lines = []
    for item in group['rows']:
        lines.extend((f"{item['field']}: {item['value']}",
                      f"Kaynak: {item['source'] or 'belirtilmedi'}",
                      f"Okuyucu: {item['rule'] or 'belirtilmedi'}", ''))
    return '\n'.join(lines)


def compact_preview(group, limit=47):
    if not group['rows']:
        return 'Desteklenen statik kanıt bulunamadı'
    first = group['rows'][0]
    value = f"{first['field']}: {first['value']}"
    return value if len(value) <= limit else value[:limit - 1] + '…'


class SourceAnalysisPanel:
    """Inline, expandable 2×6 source evidence overview; never opens a dialog.

    Keeps the containing stage's primary actions in its sticky footer. Long
    evidence opens inside this panel, and is itself scrollable.
    """
    def __init__(self, parent=None):
        from PySide6.QtCore import Qt, QObject, QEvent
        from PySide6.QtWidgets import (QFrame, QWidget, QVBoxLayout, QGridLayout,
                                      QPushButton, QLabel, QScrollArea, QTextEdit,
                                      QSizePolicy)
        self.frame = QFrame(parent)
        self.frame.setObjectName('expertSourceAnalysisPanel')
        layout = QVBoxLayout(self.frame)
        layout.setContentsMargins(9, 5, 9, 6)
        layout.setSpacing(5)
        self.toggle = QPushButton(self.frame)
        self.toggle.setObjectName('expertSourceAnalysisToggle')
        self.toggle.setAccessibleName('Kaynak Analizi bilgilerini sayfa içinde aç veya kapat')
        self.toggle.setToolTip('12 grubun statik kaynak kanıtları; derleme veya yayın onayı değildir.')
        self.toggle.setFixedHeight(36)
        self.toggle.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self.toggle.setCheckable(True)
        self.toggle.setEnabled(False)
        layout.addWidget(self.toggle)

        self.body = QWidget(self.frame)
        self.body.setObjectName('expertSourceAnalysisBody')
        body_layout = QVBoxLayout(self.body)
        body_layout.setContentsMargins(1, 2, 1, 1)
        body_layout.setSpacing(4)
        self.group_scroll = QScrollArea(self.body)
        self.group_scroll.setObjectName('expertSourceAnalysisInlineScroll')
        self.group_scroll.setWidgetResizable(True)
        self.group_scroll.setFrameShape(QFrame.NoFrame)
        self.group_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.group_scroll.setVerticalScrollBarPolicy(Qt.ScrollBarAsNeeded)
        self.group_scroll.setFixedHeight(230)
        # The source editor, stage navigation and primary CTA own the rest of
        # the available height. On 800×600, only this evidence grid scrolls.
        class _StageResizeWatcher(QObject):
            def eventFilter(watcher, obj, event):
                if event.type() == QEvent.Resize:
                    self._resize_evidence()
                return False

        self._resize_watcher = _StageResizeWatcher(self.frame)
        if parent is not None:
            parent.installEventFilter(self._resize_watcher)
        # One scroll surface owns BOTH cards and the selected explanation.
        # Otherwise the fixed-height page clips the explanation over the cards.
        self.group_container = QWidget()
        self.group_container.setObjectName('expertSourceAnalysisGroupContainer')
        group_layout = QVBoxLayout(self.group_container)
        group_layout.setContentsMargins(0, 0, 0, 0)
        group_layout.setSpacing(6)
        card_container = QWidget(self.group_container)
        grid = QGridLayout(card_container)
        grid.setContentsMargins(0, 0, 0, 0)
        grid.setHorizontalSpacing(8)
        grid.setVerticalSpacing(4)
        self.group_buttons = []
        for i, (_, title) in enumerate(GROUPS):
            button = QPushButton(card_container)
            button.setObjectName('expertAnalysisGroupButton')
            button.setProperty('evidenceStatus', 'not_ready')
            button.setAccessibleName(f'{title} kaynak kanıtlarını aynı panelde göster')
            button.setToolTip('Kanıt değerlerini ve kaynak dosyalarını görmek için tıklayın.')
            button.setFixedHeight(34)
            button.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
            button.clicked.connect(lambda checked=False, index=i: self._select_group(index))
            grid.addWidget(button, i % 6, i // 6)
            self.group_buttons.append(button)
        grid.setColumnStretch(0, 1)
        grid.setColumnStretch(1, 1)
        group_layout.addWidget(card_container)
        self.group_scroll.setWidget(self.group_container)
        body_layout.addWidget(self.group_scroll)

        self.selected_caption = QLabel(self.group_container)
        self.selected_caption.setObjectName('expertAnalysisEvidenceHeading')
        self.selected_caption.setVisible(False)
        group_layout.addWidget(self.selected_caption)
        self.evidence = QTextEdit(self.group_container)
        self.evidence.setObjectName('expertAnalysisEvidenceText')
        self.evidence.setReadOnly(True)
        self.evidence.setAcceptRichText(False)
        self.evidence.setFixedHeight(110)
        self.evidence.setVisible(False)
        group_layout.addWidget(self.evidence)
        warning = QLabel('Yalnızca statik kaynak kanıtıdır; test, derleme, imza veya yayın onayı değildir.', self.body)
        warning.setObjectName('expertSourceAnalysisDisclaimer')
        warning.setWordWrap(True)
        body_layout.addWidget(warning)
        self.body.setVisible(False)
        layout.addWidget(self.body)
        self.toggle.toggled.connect(self._toggle)
        self._model = presentation(None)
        self._source_key = None
        self.update(None, selected=False)

    def _resize_evidence(self):
        page = self.frame.parentWidget()
        if page is None:
            return
        target = max(104, min(230, page.height() - 330))
        if self.group_scroll.height() != target:
            self.group_scroll.setFixedHeight(target)

    def _toggle(self, expanded):
        if expanded:
            self._resize_evidence()
        self.body.setVisible(expanded)
        if not expanded:
            self.evidence.hide()
            self.selected_caption.hide()
        self._render_header()

    def _render_header(self):
        self.toggle.setText(summary_label(self._model, pending=self._pending,
                                         error=self._error, selected=self._selected)
                            .removesuffix('  ▾') + ('  ▴' if self.toggle.isChecked() else '  ▾'))

    def update(self, snapshot, *, selected=False, pending=False, error=False):
        self._model = presentation(snapshot)
        self._selected = selected
        self._pending = pending
        self._error = error
        self.toggle.setEnabled(bool(selected) and not pending)
        self._render_header()
        self.evidence.hide()
        self.selected_caption.hide()
        for index, group in enumerate(self._model['groups']):
            status = ('Var' if group['rows'] else
                      'İncelenmedi' if not self._model['ready'] else 'Bulunamadı')
            marker = '●' if group['rows'] else '○'
            button = self.group_buttons[index]
            button.setText(f"{index + 1:02d}  {group['title']}     {marker} {status}\n"
                           f"{compact_preview(group)}")
            button.setProperty('evidenceStatus', group['status'])
            button.style().unpolish(button)
            button.style().polish(button)

    def _select_group(self, index):
        group = self._model['groups'][index]
        if self.evidence.isVisible() and self.selected_caption.property('groupIndex') == index:
            self.evidence.hide()
            self.selected_caption.hide()
            return
        self.selected_caption.setText(f"{index + 1:02d} — {group['title']} · Kaynak kanıtları")
        self.selected_caption.setProperty('groupIndex', index)
        self.evidence.setPlainText(format_details(group))
        self.selected_caption.show()
        self.evidence.show()
        # Scroll the explanation into view within the same bounded panel;
        # never overlap the remaining source cards or stage buttons.
        from PySide6.QtCore import QTimer
        QTimer.singleShot(0, lambda: self.group_scroll.ensureWidgetVisible(self.selected_caption, 0, 5))
