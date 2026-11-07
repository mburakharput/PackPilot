"""Render the actual Qt UI offline, with an isolated queue and no job execution."""
import os
import sys
from pathlib import Path
from unittest.mock import patch
os.environ['QT_QPA_PLATFORM'] = 'offscreen'
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from PySide6.QtWidgets import QApplication
from PySide6.QtGui import QFontDatabase, QImage
from PySide6.QtCore import Qt
import main
import operation_queue_dialog

folder = ROOT / 'docs' / 'package-pilotage-preview'
folder.mkdir(parents=True, exist_ok=True)
with patch.object(main, 'CONFIG_PATH', folder / 'isolated-settings.json'), \
     patch.object(operation_queue_dialog, 'QUEUE_FILE', folder / 'isolated-queue.json'), \
     patch.object(main.MainWindow, '_save_config', lambda self: None):
    app = QApplication([])
    app.setStyle('Fusion')
    for name in ('segoeui.ttf', 'seguisb.ttf', 'seguisym.ttf', 'consola.ttf'):
        QFontDatabase.addApplicationFont(str(Path(os.environ.get('WINDIR', 'C:/Windows')) / 'Fonts' / name))
    window = main.MainWindow()
    window.resize(1440, 940)
    window.show()
    window.category_choice.setCurrentText('Windows Uygulamaları')
    window.app_choice.setCurrentText('Öğretmen Asistanı')
    window._set_source_mode('computer')
    window._set_usage_mode('automatic', persist=False)
    app.processEvents()
    window._reflow_automatic_cards()
    window.grab().save(str(folder / 'package-pilotage-local.png'))
    window._set_usage_mode('manual', persist=False)
    window._select_stage(1)
    app.processEvents()
    window.grab().save(str(folder / 'package-pilotage-manual.png'))
    window._open_settings()
    app.processEvents()
    window.grab().save(str(folder / 'package-pilotage-settings.png'))
    window.theme.setCurrentIndex(1)
    window._set_usage_mode('automatic', persist=False)
    app.processEvents()
    window.grab().save(str(folder / 'package-pilotage-light.png'))
    image = QImage(str(main.LOGO)).scaled(256, 256, Qt.KeepAspectRatio, Qt.SmoothTransformation)
    assert image.save(str(ROOT / 'assets' / 'package-pilotage.ico'), 'ICO')
    window.close()
    print('Saved four actual UI previews and Windows application icon.')
