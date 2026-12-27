"""Windows/PySide6 smoke test for the PR target selector and verify action.

Runs fully offline; simulates the read-only GitHub result instead of contacting a
private repository. Live connectivity still requires manual verification.
"""
import os
import pytest

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
QtWidgets = pytest.importorskip('PySide6.QtWidgets')
from PySide6.QtCore import Qt


def test_repository_verify_is_clickable_without_an_app(qtbot):
    """The action provides immediate guidance instead of being inert."""
    from release_center_panel import ReleaseCenterPanel
    # Bypass full application initialization: verify no-selection branch with
    # an object containing exactly the Qt controls invoked by this action.
    class MinimalHost:
        thread = None
        def selected_application_id(self):
            return None
    class VerifyHarness:
        _private_repo_check_worker = None
        host = MinimalHost()
        source_repo_verification_status = QtWidgets.QLabel()
        source_app_choice = QtWidgets.QComboBox()
        def _verify_private_source_repository(self):
            return ReleaseCenterPanel._verify_private_source_repository(self)
    harness = VerifyHarness()
    harness.source_app_choice.addItem('Uygulama seçin…', '')
    button = QtWidgets.QPushButton('Depoyu doğrula')
    qtbot.addWidget(button)
    button.clicked.connect(harness._verify_private_source_repository)
    assert button.isEnabled()
    qtbot.mouseClick(button, Qt.LeftButton)
    assert 'Önce yukarıdaki Uygulama alanından' in harness.source_repo_verification_status.text()
