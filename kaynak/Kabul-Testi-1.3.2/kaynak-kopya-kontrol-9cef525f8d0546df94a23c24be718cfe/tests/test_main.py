import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication

from main import create_window


def test_window_shows_expected_text():
    app = QApplication.instance() or QApplication([])
    window = create_window()
    try:
        window.show()
        app.processEvents()
        assert window.isVisible()
        assert window.text() == "Paketleme kabul testi"
        assert window.windowTitle() == "Yerel PySide6 Ornegi"
    finally:
        window.close()
