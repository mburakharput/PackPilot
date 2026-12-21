"""Shared original marks for the Expert Mode cards and stage headers."""
from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QPainter, QPen, QPolygonF
from PySide6.QtWidgets import QHBoxLayout, QLabel, QPushButton, QSizePolicy, QVBoxLayout, QWidget


STAGE_MARKS = {
    'expert-source': (
        ((3, 19), (3, 6), (8, 6), (11, 9), (21, 9), (21, 13)),
        ((3, 19), (7, 12), (22, 12), (18, 19), (3, 19)),
        ((13, 15), (16, 15)),
    ),
    'expert-config': (
        ((5, 4), (18, 4), (21, 7), (21, 20), (5, 20), (5, 4)),
        ((8, 9), (18, 9)),
        ((11, 7), (11, 11)),
        ((8, 15), (18, 15)),
        ((15, 13), (15, 17)),
    ),
    'expert-customize': (
        ((4, 6), (20, 6)), ((4, 12), (20, 12)), ((4, 18), (20, 18)),
        ((9, 3), (9, 9)), ((16, 9), (16, 15)), ((11, 15), (11, 21)),
    ),
    'expert-test': (
        ((7, 4), (17, 4)),
        ((9, 4), (9, 9), (5, 18), (7, 21), (17, 21), (19, 18), (15, 9), (15, 4)),
        ((8, 15), (10.5, 17.5), (16, 12)),
    ),
    'expert-build': (
        ((12, 3), (21, 8), (12, 13), (3, 8), (12, 3)),
        ((3, 12), (12, 17), (21, 12)),
        ((3, 16), (12, 21), (21, 16)),
        ((12, 7), (12, 10)),
    ),
    'expert-package': (
        ((4, 8), (12, 4), (20, 8), (20, 17), (12, 21), (4, 17), (4, 8), (12, 12), (20, 8)),
        ((12, 12), (12, 21)),
        ((8, 6), (16, 10), (16, 13)),
    ),
    'expert-sign': (
        ((12, 3), (20, 6), (20, 13), (17, 18), (12, 21), (7, 18), (4, 13), (4, 6), (12, 3)),
        ((8, 13), (11, 16), (16, 10)),
    ),
    'expert-release': (
        ((9, 21), (9, 18), (6, 17), (4, 15), (3.5, 12), (5, 9), (5, 4), (9, 6), (14, 6), (18, 4), (18, 9), (19.5, 11)),
        ((13, 21), (13, 18), (15.5, 17)),
        ((9, 21), (7, 21), (5, 19), (3, 19)),
        ((16, 21), (22, 15)),
        ((17, 15), (22, 15), (22, 20)),
    ),
}

STAGE_DESCRIPTIONS = {
    'expert-source': 'Yerel klasör, ZIP veya GitHub deposu seç.',
    'expert-config': 'Uygulama bilgilerini ve tarifi gözden geçir.',
    'expert-customize': 'Sürüm, kurulum, simgeler ve çıktıyı ayarla.',
    'expert-test': 'Proje testlerini ve sonuçlarını incele.',
    'expert-build': 'Derlemeyi başlat ve çıktıyı kontrol et.',
    'expert-package': 'Çıktı biçimini ve paket kanıtlarını incele.',
    'expert-sign': 'Paket bütünlüğünü ve imzayı doğrula.',
    'expert-release': 'Yayın taslağını hazırla ve doğrula.',
}


class ExpertStageMark(QWidget):
    def __init__(self, route, size, *, dark):
        super().__init__()
        self.route = route
        self.dark = dark
        self.setFixedSize(size, size)
        self.setAttribute(Qt.WA_TransparentForMouseEvents)

    def set_theme(self, dark):
        self.dark = dark
        self.update()

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        painter.setPen(Qt.NoPen)
        painter.setBrush(QColor('#1c3453' if self.dark else '#e6efff'))
        painter.drawRoundedRect(QRectF(self.rect()), 10, 10)
        edge = self.width() * .62
        margin = (self.width() - edge) / 2
        painter.translate(margin, margin)
        painter.scale(edge / 24, edge / 24)
        painter.setPen(QPen(QColor('#80baff' if self.dark else '#1759b5'),
                            1.55, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        for stroke in STAGE_MARKS[self.route]:
            painter.drawPolyline(QPolygonF([QPointF(x, y) for x, y in stroke]))


class ExpertChooserCard(QPushButton):
    """One accessible navigation button, including the featured source card."""

    def __init__(self, route, name, *, dark, description=None, featured=None, action_text='Kaynak seç  →', parent=None):
        super().__init__(parent)
        if featured is None:
            featured = False  # All navigation cards have equal visual priority.
        if description is None:
            description = STAGE_DESCRIPTIONS[route]
        self.setObjectName('expertStageCard')
        self.setProperty('navigationRoute', route)
        self.setProperty('featured', featured)
        self.setAccessibleName(name)
        self.setAccessibleDescription(description)
        self.setCursor(Qt.PointingHandCursor)
        self.setFixedHeight(80)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)

        row = QHBoxLayout(self)
        row.setContentsMargins(16, 12, 16, 12)
        row.setSpacing(12)
        self.mark = ExpertStageMark(route, 36, dark=dark)
        row.addWidget(self.mark)

        copy = QVBoxLayout()
        copy.setSpacing(3)
        for text, style in ((name, 'expertChooserCardTitle'),
                            (description, 'expertChooserCardDescription')):
            label = QLabel(text)
            label.setObjectName(style)
            label.setTextFormat(Qt.PlainText)
            label.setWordWrap(True)
            label.setAttribute(Qt.WA_TransparentForMouseEvents)
            copy.addWidget(label)
        row.addLayout(copy, 1)
        cue = QLabel('›')
        cue.setObjectName('expertChooserArrow')
        cue.setAlignment(Qt.AlignCenter)
        cue.setSizePolicy(QSizePolicy.Fixed, QSizePolicy.Fixed)
        cue.setAttribute(Qt.WA_TransparentForMouseEvents)
        row.addWidget(cue)
