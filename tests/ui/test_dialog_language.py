from PySide6.QtCore import Qt
from PySide6.QtWidgets import QDialogButtonBox, QFileDialog, QLabel, QMessageBox

from dialog_language import create_application


def test_file_pickers_and_confirmations_use_turkish_qt_text():
    app = create_application([])
    assert app.testAttribute(Qt.ApplicationAttribute.AA_DontUseNativeDialogs)
    picker = QFileDialog()
    labels = {widget.text().replace('&', '') for widget in picker.findChildren(QLabel)}
    assert {'Konum:', 'Dosya adı:', 'Dosya türü:'} <= labels
    buttons = picker.findChild(QDialogButtonBox)
    assert {button.text().replace('&', '') for button in buttons.buttons()} == {'Aç', 'İptal'}
    picker.setFileMode(QFileDialog.Directory)
    assert {button.text().replace('&', '') for button in buttons.buttons()} == {'Seç', 'İptal'}
    box = QMessageBox()
    box.setStandardButtons(QMessageBox.Yes | QMessageBox.No | QMessageBox.Cancel | QMessageBox.Ok)
    assert {button.text().replace('&', '') for button in box.buttons()} == {'Evet', 'Hayır', 'İptal', 'Tamam'}
