"""Turkish text for Qt confirmation dialogs and file pickers."""
from PySide6.QtCore import QLibraryInfo, QLocale, Qt, QTranslator
from PySide6.QtWidgets import QApplication


FILE_DIALOG_TEXT = {
    '&Look in:': 'Kon&um:',
    'Files of &type:': 'Dosya &türü:',
    'Select Directory': 'Klasör seç',
    'Choose Directory': 'Klasör seç',
    'Show hidden files': 'Gizli dosyaları göster',
    'Show &hidden files': '&Gizli dosyaları göster',
    'File not found': 'Dosya bulunamadı',
    'File not found.\nPlease verify the correct file name was given.':
        'Dosya bulunamadı.\nDosya adını kontrol edin.',
}
STANDARD_BUTTON_TEXT = {
    'OK': 'Tamam', 'Cancel': 'İptal', '&Yes': '&Evet', '&No': '&Hayır',
    'Yes': 'Evet', 'No': 'Hayır', 'Close': 'Kapat', 'Save': 'Kaydet',
    '&Save': '&Kaydet', 'Open': 'Aç', '&Open': '&Aç', 'Select': 'Seç', '&Choose': '&Seç',
}


class TurkishQtTranslator(QTranslator):
    def isEmpty(self):
        return False  # The fallback strings are available without a catalog.

    def translate(self, context, sourceText, disambiguation=None, n=-1):
        if context == 'QFileDialog' and sourceText in FILE_DIALOG_TEXT:
            return FILE_DIALOG_TEXT[sourceText]
        translated = super().translate(context, sourceText, disambiguation, n)
        if not translated and context in ('QFileDialog', 'QPlatformTheme', 'QDialogButtonBox'):
            return STANDARD_BUTTON_TEXT.get(sourceText, sourceText)
        return translated or sourceText


def create_application(argv):
    # Native Windows pickers use the OS display language.
    QApplication.setAttribute(Qt.ApplicationAttribute.AA_DontUseNativeDialogs)
    QLocale.setDefault(QLocale(QLocale.Language.Turkish, QLocale.Country.Turkey))
    app = QApplication.instance() or QApplication(argv)
    translator = TurkishQtTranslator(app)
    translations = QLibraryInfo.path(QLibraryInfo.LibraryPath.TranslationsPath)
    app.dialog_catalog_loaded = translator.load('qtbase_tr', translations)
    app.installTranslator(translator)
    app.dialog_translator = translator
    return app
