"""Keep embedded tools above their layout minimum; scroll instead of overlapping."""
from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QScrollArea, QFrame, QLayout


def scrollable_content(content, parent=None):
    scroll = QScrollArea(parent)
    scroll.setObjectName('adaptiveContentScroll')
    scroll.setWidgetResizable(True)
    scroll.setFrameShape(QFrame.NoFrame)
    if content.layout() is not None:
        content.layout().setSizeConstraint(QLayout.SetMinimumSize)
    scroll.setWidget(content)
    QTimer.singleShot(0, lambda: content.updateGeometry())
    return scroll
