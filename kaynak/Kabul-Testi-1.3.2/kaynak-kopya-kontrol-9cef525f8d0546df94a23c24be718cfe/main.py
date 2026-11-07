import sys

from PySide6.QtWidgets import QApplication, QLabel


def create_window():
    window = QLabel("Paketleme kabul testi")
    window.setWindowTitle("Yerel PySide6 Ornegi")
    window.resize(320, 100)
    return window


def main():
    app = QApplication(sys.argv)
    window = create_window()
    window.show()
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
