"""Read-only, privacy-filtered and persistent replay of Automatic Mode events."""
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
import json
import os
from pathlib import Path
import uuid

from workflow_substep_journal import ROUTES, TITLES


def default_audit_path():
    root = Path(os.environ.get('LOCALAPPDATA') or (Path.home() / 'AppData' / 'Local'))
    return root / 'PaketlemeMerkezi' / 'PackPilot' / 'audit' / 'automatic-audit.jsonl'


def _safe_record(record):
    """Persist only allowlisted labels/status; free-form paths/details never leave memory."""
    if not isinstance(record, dict):
        raise TypeError('Invalid audit record')
    allowed_status = {'Bekliyor', 'Çalışıyor', 'Tamamlandı', 'Başarısız',
                      'Durduruldu', 'İşlem bekleniyor', 'Atlandı'}
    rows = record.get('rows', [])
    if not isinstance(rows, list):
        rows = []
    return {
        'schema': 1,
        'operation_id': str(record.get('operation_id') or ''),
        'time': str(record.get('time') or ''),
        'route': str(record.get('route') or ''),
        'stage': str(record.get('stage') or ''),
        'active': str(record.get('active') or ''),
        'rows': [{'key': str(row.get('key') or ''),
                  'title': str(row.get('title') or '')[:160],
                  'status': str(row.get('status') or '') if str(row.get('status') or '') in allowed_status else 'Bilinmiyor'}
                 for row in rows if isinstance(row, dict)],
    }


@dataclass
class AutomaticAuditTrail:
    enabled: bool = False
    records: list = field(default_factory=list)
    max_records: int = 10000
    storage_path: Path | None = None
    operation_id: str = ''
    storage_error: bool = False

    def __post_init__(self):
        self.storage_path = Path(self.storage_path) if self.storage_path else default_audit_path()
        self.load()

    def load(self, *, now=None):
        """Load retained JSONL records; corrupt lines are ignored and never exposed."""
        cutoff = (now or datetime.now(timezone.utc)) - timedelta(days=90)
        loaded = []
        try:
            with self.storage_path.open('r', encoding='utf-8') as stream:
                for line in stream:
                    try:
                        row = _safe_record(json.loads(line))
                        stamp = datetime.fromisoformat(row['time'].replace('Z', '+00:00'))
                        if stamp.tzinfo is None:
                            stamp = stamp.replace(tzinfo=timezone.utc)
                        if stamp >= cutoff and row['route'] in ROUTES:
                            row['fingerprint'] = None
                            row['message'] = 'Kaydedilmiş işlem olayı.'
                            loaded.append(row)
                    except (ValueError, TypeError, AttributeError, json.JSONDecodeError):
                        continue
        except FileNotFoundError:
            pass
        except OSError:
            self.storage_error = True
        self.records = loaded[-self.max_records:]
        # Enforce retention on disk too, but leave a new/disabled audit path
        # untouched when there has never been a persistent history file.
        if self.storage_path.exists() and len(loaded) != self._line_count():
            self.clean(now=now)
        return len(self.records)

    def _line_count(self):
        try:
            with self.storage_path.open('r', encoding='utf-8') as stream:
                return sum(1 for _ in stream)
        except OSError:
            self.storage_error = True
            return len(self.records)

    def start(self, enabled):
        self.enabled = bool(enabled)
        self.operation_id = str(uuid.uuid4()) if self.enabled else ''

    def observe(self, ledger, changed):
        if not self.enabled or ledger is None:
            return 0
        additions = 0
        from workflow_substep_journal import substep_footer_message
        for route in dict.fromkeys(changed):
            if route not in ROUTES:
                continue
            rows = ledger.rows(route)
            fingerprint = (self.operation_id, route,
                           tuple((r['key'], r['status'], r.get('detail', '')) for r in rows))
            if self.records and self.records[-1].get('fingerprint') == fingerprint:
                continue
            latest_key = next((key for recorded_route, key in reversed(ledger.events)
                               if recorded_route == route), None)
            current = next((r for r in rows if r['key'] == latest_key), None)
            if current is None:
                continue
            record = {
                'operation_id': self.operation_id,
                'time': datetime.now(timezone.utc).isoformat(timespec='milliseconds'),
                'route': route, 'stage': TITLES[ROUTES.index(route)],
                'rows': [dict(row) for row in rows], 'active': current['key'],
                'message': substep_footer_message(route, current),
                'fingerprint': fingerprint,
            }
            self.records.append(record)
            additions += 1
            self._append(record)
        if len(self.records) > self.max_records:
            self.records = self.records[-self.max_records:]
        return additions

    def _append(self, record):
        try:
            self.storage_path.parent.mkdir(parents=True, exist_ok=True)
            with self.storage_path.open('a', encoding='utf-8', newline='\n') as stream:
                stream.write(json.dumps(_safe_record(record), ensure_ascii=False) + '\n')
        except OSError:
            self.storage_error = True

    def export(self, destination):
        """Export sanitized retained records, excluding arbitrary message/detail text."""
        destination = Path(destination)
        destination.parent.mkdir(parents=True, exist_ok=True)
        with destination.open('w', encoding='utf-8', newline='\n') as stream:
            for record in self.records:
                stream.write(json.dumps(_safe_record(record), ensure_ascii=False) + '\n')
        return destination

    def clean(self, *, now=None):
        """Remove records older than 90 days from memory and persistent history."""
        cutoff = (now or datetime.now(timezone.utc)) - timedelta(days=90)
        kept = []
        for record in self.records:
            try:
                stamp = datetime.fromisoformat(record['time'].replace('Z', '+00:00'))
                if stamp.tzinfo is None:
                    stamp = stamp.replace(tzinfo=timezone.utc)
                if stamp >= cutoff:
                    kept.append(record)
            except (ValueError, TypeError):
                continue
        self.records = kept
        try:
            self.storage_path.parent.mkdir(parents=True, exist_ok=True)
            temp = self.storage_path.with_suffix('.jsonl.tmp')
            with temp.open('w', encoding='utf-8', newline='\n') as stream:
                for record in kept:
                    stream.write(json.dumps(_safe_record(record), ensure_ascii=False) + '\n')
            temp.replace(self.storage_path)
        except OSError:
            self.storage_error = True
        return len(kept)

    def view(self, route=None, operation_id=None):
        return [x for x in self.records
                if (route is None or x['route'] == route)
                and (operation_id is None or x.get('operation_id') == operation_id)]


def show_review(parent, trail):
    """Qt is imported lazily so recording/model tests do not require PySide6."""
    from PySide6.QtCore import Qt
    from PySide6.QtWidgets import (QDialog, QVBoxLayout, QHBoxLayout, QLabel,
                                   QComboBox, QPushButton, QScrollArea, QWidget,
                                   QFileDialog, QMessageBox)
    dlg = QDialog(parent)
    dlg.setWindowTitle('Otomatik Mod — Aşama denetimi')
    dlg.setMinimumSize(620, 430)
    layout = QVBoxLayout(dlg)
    intro_text = 'Gerçek işlem olaylarının kalıcı, salt okunur kaydıdır. Serbest metin ve kaynak yolları kayda alınmaz.'
    if trail.storage_error:
        intro_text += ' Depolama hatası algılandı; bazı yeni olaylar diske yazılamamış olabilir.'
    intro = QLabel(intro_text)
    intro.setWordWrap(True)
    layout.addWidget(intro)
    choice = QComboBox(dlg)
    choice.addItem('Tüm aşamalar — zaman sırası', None)
    for name, route in zip(TITLES, ROUTES):
        count = len(trail.view(route))
        choice.addItem(f'{ROUTES.index(route)+1}. {name} ({count} olay)', route)
    layout.addWidget(choice)
    counter = QLabel('')
    layout.addWidget(counter)
    viewport = QScrollArea(dlg)
    viewport.setWidgetResizable(True)
    content = QWidget()
    inner = QVBoxLayout(content)
    details = QLabel('')
    details.setWordWrap(True)
    details.setTextInteractionFlags(Qt.TextSelectableByMouse)
    inner.addWidget(details)
    inner.addStretch(1)
    viewport.setWidget(content)
    layout.addWidget(viewport, 1)
    controls = QHBoxLayout()
    previous = QPushButton('Önceki olay')
    following = QPushButton('Sonraki olay')
    export = QPushButton('JSONL dışa aktar')
    close = QPushButton('Kapat')
    controls.addWidget(previous)
    controls.addWidget(following)
    controls.addWidget(export)
    controls.addStretch()
    controls.addWidget(close)
    layout.addLayout(controls)
    pos = [0]

    def render():
        events = trail.view(choice.currentData())
        if not events:
            counter.setText('Kayıt yok')
            details.setText('Bu aşamada saklanan gerçek bir işlem olayı bulunmuyor.')
            previous.setEnabled(False)
            following.setEnabled(False)
            return
        pos[0] = max(0, min(pos[0], len(events)-1))
        record = events[pos[0]]
        counter.setText(f'Olay {pos[0]+1}/{len(events)} — {record["time"]} — {record["stage"]} — {record.get("operation_id", "")[:8]}')
        descriptions = [f'{n:02d}  {row["title"]} - {row["status"]}'
                        for n, row in enumerate(record['rows'], 1)]
        details.setText('\n'.join(descriptions) + '\n\nAçıklama: ' + record.get('message', ''))
        previous.setEnabled(pos[0] > 0)
        following.setEnabled(pos[0] < len(events)-1)

    def save_export():
        path, _ = QFileDialog.getSaveFileName(dlg, 'Denetim geçmişini dışa aktar',
                                             'automatic-audit.jsonl', 'JSONL (*.jsonl)')
        if path:
            try:
                trail.export(path)
            except OSError:
                QMessageBox.warning(dlg, 'Dışa aktarma başarısız', 'Denetim geçmişi dosyaya yazılamadı.')
    choice.currentIndexChanged.connect(lambda _index: (pos.__setitem__(0, 0), render()))
    previous.clicked.connect(lambda: (pos.__setitem__(0, pos[0]-1), render()))
    following.clicked.connect(lambda: (pos.__setitem__(0, pos[0]+1), render()))
    export.clicked.connect(save_export)
    close.clicked.connect(dlg.accept)
    render()
    return dlg.exec()
