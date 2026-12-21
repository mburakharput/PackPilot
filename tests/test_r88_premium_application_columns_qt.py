"""Live Qt check of the soft, aligned project row (Windows/desktop runner)."""
import os
from types import SimpleNamespace
import pytest

pytest.importorskip('PySide6')
from PySide6.QtCore import Qt
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import QApplication, QLabel, QListWidget


def test_premium_project_row_has_separate_cell_labels_and_no_input_capture():
    from recovery_panel import RecoveryPanel
    app = QApplication.instance() or QApplication([])
    listing = QListWidget()
    host = SimpleNamespace(projects=listing)
    project = {'name': 'Öğretmen Asistanı', 'kind': 'windows', 'repository': 'mburakharput/Ogretmen-Asistani'}
    row = RecoveryPanel._project_row(host, project, QIcon())
    labels = [w.text() for w in row.findChildren(QLabel)]
    assert 'Öğretmen Asistanı' in labels
    kind_widget = row.findChild(QLabel, 'registeredApplicationKind')
    assert kind_widget is not None
    assert not kind_widget.pixmap().isNull()
    assert 'Windows uygulaması' in kind_widget.toolTip()
    assert 'mburakharput/Ogretmen-Asistani' in labels
    assert row.testAttribute(Qt.WA_TransparentForMouseEvents)
    assert row.minimumWidth() == 0
    listing.close()
