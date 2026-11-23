"""Optional, read-only replay of REAL Automatic Mode substep events.

Never changes worker timing, approval, receipts or stage completion.
"""
from dataclasses import dataclass, field
from datetime import datetime
from workflow_substep_journal import ACTIVITIES, ROUTES, TITLES, substep_footer_message


@dataclass
class AutomaticAuditTrail:
    enabled: bool = False
    records: list = field(default_factory=list)
    max_records: int = 1500

    def start(self, enabled):
        self.enabled = bool(enabled)
        self.records.clear()

    def observe(self, ledger, changed):
        if not self.enabled or ledger is None:
            return 0
        additions = 0
        for route in dict.fromkeys(changed):
            if route not in ROUTES:
                continue
            rows = ledger.rows(route)
            # Only a real recorded state change; no fictitious intermediate frames.
            fingerprint = (route, tuple((r['key'], r['status'], r['detail']) for r in rows))
            if self.records and self.records[-1]['fingerprint'] == fingerprint:
                continue
            if len(self.records) >= self.max_records:
                # Preserve bounded memory, signal the cap rather than silently drop proof.
                break
            latest_key = next((key for recorded_route, key in reversed(ledger.events)
                               if recorded_route == route), None)
            current = next((r for r in rows if r['key'] == latest_key), None)
            if current is None:
                continue
            self.records.append({
                'time': datetime.now().strftime('%H:%M:%S.%f')[:-3],
                'route': route, 'stage': TITLES[ROUTES.index(route)],
                'rows': [dict(row) for row in rows],
                'active': current['key'],
                'message': substep_footer_message(route, current),
                'fingerprint': fingerprint,
            })
            additions += 1
        return additions

    def view(self, route=None):
        return [x for x in self.records if route is None or x['route'] == route]


def show_review(parent, trail):
    """Qt is imported lazily so recording/model tests do not require PySide6."""
    from PySide6.QtCore import Qt
    from PySide6.QtWidgets import (QDialog, QVBoxLayout, QHBoxLayout, QLabel,
                                   QComboBox, QPushButton, QScrollArea, QWidget)
    dlg = QDialog(parent)
    dlg.setWindowTitle('Otomatik Mod · Aşama denetimi')
    dlg.setMinimumSize(620, 430)
    layout = QVBoxLayout(dlg)
    intro = QLabel('Gerçek işlem olaylarının kaydıdır. İşlemler tekrar çalıştırılmaz; kayıt bulunmayan aşama tamamlanmış sayılmaz.')
    intro.setWordWrap(True)
    layout.addWidget(intro)
    choice = QComboBox(dlg)
    choice.addItem('Tüm aşamalar · zaman sırası', None)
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
    previous = QPushButton('← Önceki olay')
    following = QPushButton('Sonraki olay →')
    close = QPushButton('Kapat')
    controls.addWidget(previous)
    controls.addWidget(following)
    controls.addStretch()
    controls.addWidget(close)
    layout.addLayout(controls)
    pos = [0]

    def render():
        events = trail.view(choice.currentData())
        if not events:
            counter.setText('Kayıt yok')
            details.setText('Bu aşamada kaydedilmiş gerçek bir işlem olayı bulunmuyor.')
            previous.setEnabled(False)
            following.setEnabled(False)
            return
        pos[0] = max(0, min(pos[0], len(events)-1))
        record = events[pos[0]]
        counter.setText(f'Olay {pos[0]+1}/{len(events)} · {record["time"]} · {record["stage"]}')
        descriptions = []
        for n, row in enumerate(record['rows'], 1):
            marker = {'Tamamlandı':'✓', 'Çalışıyor':'●', 'Başarısız':'✕', 'Durduruldu':'■',
                      'İşlem bekleniyor':'◷', 'Atlandı':'–'}.get(row['status'], '○')
            descriptions.append(f'{n:02d} {marker}  {row["title"]} — {row["status"]}')
        details.setText('\n'.join(descriptions) + '\n\nAçıklama: ' + record['message'])
        previous.setEnabled(pos[0] > 0)
        following.setEnabled(pos[0] < len(events)-1)

    def select(_index):
        pos[0] = 0
        render()
    choice.currentIndexChanged.connect(select)
    previous.clicked.connect(lambda: (pos.__setitem__(0, pos[0]-1), render()))
    following.clicked.connect(lambda: (pos.__setitem__(0, pos[0]+1), render()))
    close.clicked.connect(dlg.accept)
    render()
    return dlg.exec()
