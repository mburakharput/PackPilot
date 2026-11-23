"""One measurable button standard for every work page."""
from PySide6.QtCore import Qt, QObject, QEvent, QRect
from PySide6.QtGui import QIcon, QPalette
from PySide6.QtWidgets import QGridLayout, QBoxLayout, QSizePolicy, QPushButton, QStyleOptionButton, QStylePainter, QStyle

ACTION_WIDTH = 320
ACTION_HEIGHT = 44
NAVIGATION_WIDTH = 144
GAP = 8


class _WrappedCaption(QObject):
    """Wrap the displayed caption while retaining the original text and handlers."""
    def eventFilter(self, button, event):
        if event.type() != QEvent.Paint:
            return False
        option = QStyleOptionButton()
        button.initStyleOption(option)
        caption, artwork = button.text(), QIcon(button.icon())
        option.text = ''
        option.icon = QIcon()
        painter = QStylePainter(button)
        painter.drawControl(QStyle.CE_PushButton, option)
        left = 12
        if not artwork.isNull():
            mode = QIcon.Normal if button.isEnabled() else QIcon.Disabled
            pixmap = artwork.pixmap(20, 20, mode)
            painter.drawItemPixmap(QRect(12, (button.height()-20)//2, 20, 20), Qt.AlignCenter, pixmap)
            left = 40
        painter.drawItemText(QRect(left, 4, button.width()-left-10, button.height()-8),
                             Qt.AlignLeft | Qt.AlignVCenter | Qt.TextWordWrap,
                             option.palette, button.isEnabled(), caption, QPalette.ButtonText)
        painter.end()
        return True


def _standardize_action_button(button):
    role = button.property('buttonRole') or 'action'
    preserve_width = bool(button.property('preserveWidth'))
    if preserve_width and button.width() > 0:
        width = button.width()
    else:
        width = NAVIGATION_WIDTH if role in ('navigation', 'compact') else ACTION_WIDTH
    if button.width() != width or button.height() != ACTION_HEIGHT or button.minimumWidth() != width or button.maximumWidth() != width:
        button.setFixedSize(width, ACTION_HEIGHT)
    if button.sizePolicy().horizontalPolicy() != QSizePolicy.Fixed or button.sizePolicy().verticalPolicy() != QSizePolicy.Fixed:
        button.setSizePolicy(QSizePolicy.Fixed, QSizePolicy.Fixed)
    if not button.toolTip():
        button.setToolTip(button.text())
    if button.accessibleName() != button.text():
        button.setAccessibleName(button.text())
    if not hasattr(button, '_caption_filter'):
        button._caption_filter = _WrappedCaption(button)
        button.installEventFilter(button._caption_filter)


class ActionGridLayout(QGridLayout):
    def __init__(self, parent=None):
        super().__init__(parent)
        self._buttons = []
        self._columns = 1
        self.setAlignment(Qt.AlignLeft | Qt.AlignTop)
        self.setHorizontalSpacing(GAP)
        self.setVerticalSpacing(GAP)

    def addWidget(self, button):
        _standardize_action_button(button)
        self._buttons.append(button)
        super().addWidget(button, len(self._buttons)-1, 0, Qt.AlignLeft)

    def setGeometry(self, rectangle):
        columns = max(1, min(4, (rectangle.width()+GAP)//(ACTION_WIDTH+GAP)))
        if columns != self._columns:
            self._columns = columns
            for button in self._buttons:
                super().removeWidget(button)
            for index, button in enumerate(self._buttons):
                super().addWidget(button, index//columns, index%columns, Qt.AlignLeft)
        super().setGeometry(rectangle)


def standardize_buttons(window):
    excluded = {'themeToggleButton', 'stageHeader', 'primaryNavigationButton',
                'sidebarUpdateButton', 'sidebarUpdateAction',
                'sectionTabButton', 'compactNavigationButton', 'logUtilityButton',
                'logToggleButton', 'logStopButton', 'logPauseButton',
                'expertStageProgressDot', 'expertStageCard', 'expertAdvancedToggle',
                'expertSourceAdvancedInline', 'expertSourceToolDisclosure',
                'expertSourceReturn', 'expertSourceNext',
                'workflowModeButton', 'journalRevealButton', 'expertGuidanceDisclosure',
                'dashboardModeCard', 'dashboardQuickAction',
                'expertPackageChooseOutputFolder', 'dashboardHeaderRefresh', 'dashboardHeaderSettings',
                'releaseTaskCard', 'releaseReturnButton', 'queueResponsiveAction', 'releaseResponsiveAction',
                'registeredClearSelectionButton', 'registeredProjectActionButton',
                'registeredApplicationFilter'}
    for button in window.findChildren(QPushButton):
        if button.objectName() in excluded or button.property('skipButtonStandardization'):
            continue
        if button.objectName() == 'automaticActionCard':
            button.setFixedSize(360, 80)
            button.setSizePolicy(QSizePolicy.Fixed, QSizePolicy.Fixed)
            continue
        if button.text() in ('Ana Sayfa', 'Geri', 'Ana Sayfaya dön', 'Önceki aşama', 'Sonraki aşama'):
            button.setProperty('buttonRole', 'navigation')
            button.setProperty('navigationOnly', True)
        if button in tuple(getattr(window, name, None) for name in ('settings_button', 'github_status_button')):
            button.setProperty('buttonRole', 'compact')
        _standardize_action_button(button)

    # Fixed dimensions must also be anchored in their layout; otherwise Qt
    # distributes empty space around fixed buttons in full-width rows.
    visited = set()
    def align_layout(layout):
        if id(layout) in visited:
            return
        visited.add(id(layout))
        snapshot = []
        for index in range(layout.count()):
            item = layout.itemAt(index)
            child = item.widget() if item.widget() is not None else item.layout()
            snapshot.append((child, child.objectName() if child is not None else ''))
            if item.layout() is not None:
                align_layout(item.layout())
        snapshot = tuple(snapshot)
        if getattr(layout, '_packpilot_aligned_items', None) == snapshot:
            return
        layout._packpilot_aligned_items = snapshot
        for index in range(layout.count()):
            item = layout.itemAt(index)
            widget = item.widget()
            if isinstance(widget, QPushButton) and widget.objectName() not in excluded:
                layout.setAlignment(widget, Qt.AlignLeft | Qt.AlignVCenter)
            if item.layout() is not None:
                align_layout(item.layout())
        if isinstance(layout, QBoxLayout):
            widgets = [layout.itemAt(i).widget() for i in range(layout.count()) if layout.itemAt(i).widget() is not None]
            if widgets and all(isinstance(widget, QPushButton) for widget in widgets):
                layout.setAlignment(Qt.AlignLeft | Qt.AlignTop)
                layout.setSpacing(GAP)
    from PySide6.QtWidgets import QWidget
    for widget in [window, *window.findChildren(QWidget)]:
        if widget.layout() is not None:
            align_layout(widget.layout())
