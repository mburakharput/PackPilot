"""DPI-independent journal badges, without relying on symbol fonts."""
from PySide6.QtCore import Qt, QRectF, QSize, QEvent
from PySide6.QtGui import QColor, QPainter, QPainterPath, QPen, QFont, QFontMetrics, QPalette
from PySide6.QtWidgets import QLabel, QSizePolicy, QStylePainter, QToolTip


class JournalPhaseLabel(QLabel):
    """Keep the status percentage clear of a long phase name."""
    def setText(self, text):
        # Journal title is already visible and elided when space is limited.
        # Avoid the duplicated native (yellow) tooltip on hover.
        super().setText(text)
        self.setToolTip('')

    def paintEvent(self, event):
        rect = self.contentsRect()
        painter = QStylePainter(self)
        text = self.fontMetrics().elidedText(self.text(), Qt.ElideRight, rect.width())
        painter.drawItemText(rect, Qt.AlignLeft | Qt.AlignVCenter, self.palette(),
                             self.isEnabled(), text, QPalette.WindowText)


class OperationStatusLabel(QLabel):
    """Compact result badge; numeric progress remains plain text."""
    def _badge_font(self):
        font = QFont(self.font())
        font.setPixelSize(12)
        font.setBold(False)
        return font

    def sizeHint(self):
        if self.property('statusBadge'):
            return QSize(min(160, QFontMetrics(self._badge_font()).horizontalAdvance(self.text())+38), 26)
        return super().sizeHint()

    def minimumSizeHint(self):
        return self.sizeHint() if self.property('statusBadge') else super().minimumSizeHint()

    def event(self, event):
        if event.type() == QEvent.DynamicPropertyChange and bytes(event.propertyName()) == b'statusBadge':
            self.updateGeometry()
            self.update()
        return super().event(event)

    def paintEvent(self, event):
        if not self.property('statusBadge'):
            return super().paintEvent(event)
        state = self.property('progressState')
        color = {'finished': '#22a06b', 'cancelled': '#c58a16', 'waiting': '#c58a16',
                 'failed': '#d84a5d'}.get(state, '#8190a5')
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        background = QColor(color)
        background.setAlpha(28)
        painter.setPen(Qt.NoPen)
        painter.setBrush(background)
        painter.drawRoundedRect(QRectF(self.rect()), 7, 7)
        painter.setBrush(Qt.NoBrush)
        painter.setPen(QPen(QColor(color), 1.6))
        x, y = 13, self.height() // 2
        painter.drawEllipse(QRectF(x-6, y-6, 12, 12))
        if state == 'finished':
            painter.drawLine(x-3, y, x-1, y+2)
            painter.drawLine(x-1, y+2, x+3, y-2)
        elif state == 'failed':
            painter.drawLine(x-2, y-2, x+2, y+2)
            painter.drawLine(x-2, y+2, x+2, y-2)
        else:
            painter.drawLine(x-2, y-3, x-2, y+3)
            painter.drawLine(x+2, y-3, x+2, y+3)
        painter.setFont(self._badge_font())
        label = QFontMetrics(self._badge_font()).elidedText(self.text(), Qt.ElideRight, max(0, self.width()-35))
        painter.drawText(QRectF(27, 0, self.width()-35, self.height()), Qt.AlignLeft | Qt.AlignVCenter, label)


class StageStatusLabel(QLabel):
    """Fixed-height workflow row with non-overlapping number, icon, name and state."""
    IDLE_MESSAGE = '2 dakikadır yeni çıktı alınamadı. İşlem sürüyor olabilir; bekleyebilir veya ayrıntılı günlüğü kontrol edebilirsiniz.'

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.setMouseTracking(True)
        self.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Fixed)

    def _warning_rect(self):
        return QRectF(max(76, self.width() - 176), self.height() / 2 - 7, 14, 14)

    def mouseMoveEvent(self, event):
        if self.property('idleWarning') and self._warning_rect().contains(event.position()):
            QToolTip.showText(event.globalPosition().toPoint(), self.IDLE_MESSAGE, self)
        else:
            QToolTip.hideText()
        super().mouseMoveEvent(event)

    def event(self, event):
        if event.type() == QEvent.ToolTip and self.property('idleWarning') and self._warning_rect().contains(event.pos()):
            QToolTip.showText(event.globalPos(), self.IDLE_MESSAGE, self)
            return True
        return super().event(event)

    def paintEvent(self, event):
        # QLabel must NOT draw its own text: it would overlap the status icon.
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        state = self.property('stageStatus') or 'Bekliyor'
        palette = {
            'Tamamlandı': '#4adea4', 'Çalışıyor': '#ffd66e',
            'Başarısız': '#ff8294', 'Durduruldu': '#ffd48a',
            'Bekliyor': '#94a3b8', 'Atlandı': '#94a3b8',
            'İşlem bekleniyor': '#ffd66e',
        }
        light = self.property('journalLightTheme') is True
        if light:
            palette = {
                'Tamamlandı': '#11703e', 'Çalışıyor': '#805000',
                'Başarısız': '#a1192a', 'Durduruldu': '#76500e',
                'Bekliyor': '#334155', 'Atlandı': '#475569',
                'İşlem bekleniyor': '#805000',
            }
        color = QColor(palette.get(state, '#475569' if light else '#94a3b8'))
        if state in ('Çalışıyor', 'Başarısız', 'Durduruldu', 'İşlem bekleniyor'):
            backgrounds = ({'Çalışıyor': '#fff0c7', 'Başarısız': '#ffe1e4',
                            'Durduruldu': '#fff1dc', 'İşlem bekleniyor': '#fff0c7'} if light else
                           {'Çalışıyor': '#203954', 'Başarısız': '#492a35',
                            'Durduruldu': '#3d3422', 'İşlem bekleniyor': '#203954'})
            background = QColor(backgrounds[state])
            painter.setPen(Qt.NoPen)
            painter.setBrush(background)
            painter.drawRoundedRect(QRectF(self.rect()), 5, 5)
        muted = QColor('#475569' if light else '#94a3b8')
        number = self.property('stageNumber')
        # Fixed columns: number [8..31], icon centered 46, name begins at 67,
        # status is aligned at the right. No layout width/height is changed.
        name_x = 68
        status_width = 114
        right_pad = 12
        percent_width = 42
        percent_x = self.width() - status_width - right_pad - percent_width
        name_right = max(name_x, percent_x - 22)
        center_y = self.height() / 2
        small_font = QFont(self.font())
        small_font.setPixelSize(11)
        small_font.setBold(False)
        painter.setFont(small_font)
        painter.setPen(muted)
        if isinstance(number, int) and number > 0:
            painter.drawText(QRectF(7, 0, 27, self.height()), Qt.AlignCenter, f'{number:02d}')
        icon_x = 47
        painter.setPen(QPen(color, 1.4))
        if state in ('Tamamlandı', 'Çalışıyor', 'Başarısız', 'Durduruldu'):
            painter.setBrush(color)
        else:
            painter.setBrush(Qt.NoBrush)
        # Vector geometry and rounded joints remain crisp at Windows DPI scales.
        painter.drawEllipse(QRectF(icon_x - 8, center_y - 8, 16, 16))
        painter.setBrush(Qt.NoBrush)
        glyph_pen = QPen(QColor('#ffffff' if light else '#142031')
                         if state in ('Tamamlandı', 'Çalışıyor', 'Başarısız', 'Durduruldu')
                         else color, 2.1)
        glyph_pen.setCapStyle(Qt.RoundCap)
        glyph_pen.setJoinStyle(Qt.RoundJoin)
        painter.setPen(glyph_pen)
        if state == 'Tamamlandı':
            check = QPainterPath()
            check.moveTo(icon_x - 4.2, center_y)
            check.lineTo(icon_x - 1.1, center_y + 3.0)
            check.lineTo(icon_x + 4.5, center_y - 3.3)
            painter.drawPath(check)
        elif state == 'Başarısız':
            painter.drawLine(icon_x - 3, int(center_y) - 3, icon_x + 3, int(center_y) + 3)
            painter.drawLine(icon_x - 3, int(center_y) + 3, icon_x + 3, int(center_y) - 3)
        elif state in ('Çalışıyor', 'Durduruldu', 'İşlem bekleniyor'):
            painter.drawLine(icon_x, int(center_y) - 4, icon_x, int(center_y))
            painter.drawLine(icon_x, int(center_y), icon_x + 3, int(center_y) + 2)
        title = str(self.property('stageTitle') or self.text())
        title_font = QFont(self.font())
        title_font.setPixelSize(13)
        title_font.setBold(state in ('Çalışıyor', 'Başarısız'))
        painter.setFont(title_font)
        painter.setPen(color)
        metrics = QFontMetrics(title_font)
        name_width = max(0, int(name_right - name_x))
        painter.drawText(QRectF(name_x, 0, name_width, self.height()),
                         Qt.AlignLeft | Qt.AlignVCenter,
                         metrics.elidedText(title, Qt.ElideRight, name_width))
        text = 'Devam ediyor' if state == 'Çalışıyor' else ('Onay bekliyor' if state == 'İşlem bekleniyor' else state)
        painter.setFont(small_font)
        painter.setPen(color)
        painter.drawText(QRectF(self.width() - status_width - right_pad, 0,
                                status_width, self.height()),
                         Qt.AlignRight | Qt.AlignVCenter, text)
        painter.drawText(QRectF(percent_x, 0, percent_width, self.height()),
                         Qt.AlignRight | Qt.AlignVCenter, self.property('stagePercent') or '—')
        if self.property('idleWarning'):
            rect = self._warning_rect()
            painter.setPen(Qt.NoPen)
            painter.setBrush(QColor('#eab308'))
            painter.drawEllipse(rect)
            painter.setPen(QPen(QColor('#17202e'), 1.4))
            x, y = int(rect.center().x()), int(rect.center().y())
            painter.drawLine(x, y - 4, x, y + 1)
            painter.drawPoint(x, y + 4)
