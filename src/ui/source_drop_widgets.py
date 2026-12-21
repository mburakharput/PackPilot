"""Reusable source input/drop widgets for Qt pages."""
from pathlib import Path
from PySide6.QtCore import Signal, Qt
from PySide6.QtWidgets import QLineEdit, QWidget

class ProjectSourceField(QLineEdit):
    @staticmethod
    def dropped_path(mime):
        urls = mime.urls()
        if len(urls) == 1 and urls[0].isLocalFile():
            path = Path(urls[0].toLocalFile())
            if path.is_dir() or path.is_file():
                return str(path)
        return None

    def dragEnterEvent(self, event):
        if self.dropped_path(event.mimeData()):
            event.acceptProposedAction()
        else:
            event.ignore()

    def dragMoveEvent(self, event):
        self.dragEnterEvent(event)

    def dropEvent(self, event):
        path = self.dropped_path(event.mimeData())
        if path:
            self.setText(path)
            event.acceptProposedAction()
        else:
            event.ignore()


class AutomaticSourceDropField(ProjectSourceField):
    """Single, clickable source field that also accepts file or folder drops."""
    sourceDropped = Signal(str)
    sourcePickerRequested = Signal()

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton and self.isEnabled():
            self.sourcePickerRequested.emit()
            event.accept()
            return
        super().mousePressEvent(event)

    def dropEvent(self, event):
        selected = self.dropped_path(event.mimeData())
        if selected:
            self.sourceDropped.emit(selected)
            event.acceptProposedAction()
        else:
            event.ignore()


class SetupDropField(AutomaticSourceDropField):
    @staticmethod
    def dropped_path(mime):
        selected = ProjectSourceField.dropped_path(mime)
        if selected:
            path = Path(selected)
            if path.suffix.lower() in ('.exe', '.msi') and path.is_file() and not path.is_symlink():
                return selected
        return None


class AutomaticSourceDropPage(QWidget):
    """Accept local sources on the page background, not only the path field."""
    sourceDropped = Signal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setAcceptDrops(True)

    def dragEnterEvent(self, event):
        if ProjectSourceField.dropped_path(event.mimeData()):
            event.acceptProposedAction()
        else:
            event.ignore()

    def dragMoveEvent(self, event):
        self.dragEnterEvent(event)

    def dropEvent(self, event):
        selected = ProjectSourceField.dropped_path(event.mimeData())
        if selected:
            self.sourceDropped.emit(selected)
            event.acceptProposedAction()
        else:
            event.ignore()


