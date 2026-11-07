"""Offline Qt inventory and render; never launches builds, installs or publishing."""
import json
import os
import sys
from pathlib import Path
from unittest.mock import patch
os.environ['QT_QPA_PLATFORM'] = 'offscreen'
root = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(root))
from PySide6.QtWidgets import QApplication, QPushButton, QToolButton
from PySide6.QtGui import QFontDatabase
import main
import operation_queue_dialog

out = root / 'docs' / 'ui-audit'
out.mkdir(parents=True, exist_ok=True)
with patch.object(main, 'CONFIG_PATH', out / 'isolated-settings.json'), \
     patch.object(operation_queue_dialog, 'QUEUE_FILE', out / 'isolated-queue.json'), \
     patch.object(main.MainWindow, '_save_config', lambda self: None):
    app = QApplication([])
    if os.name == 'nt':
        for name in ('segoeui.ttf', 'seguisb.ttf', 'seguisym.ttf', 'consola.ttf'):
            QFontDatabase.addApplicationFont(str(Path(os.environ.get('WINDIR', 'C:/Windows')) / 'Fonts' / name))
    window = main.MainWindow()
    window.resize(1280, 850)
    window.show()
    app.processEvents()
    inventory = []
    for mode in ('automatic', 'manual'):
        window._set_usage_mode(mode, persist=False)
        for category in range(window.category_choice.count()):
            window.category_choice.setCurrentIndex(category)
            for project in range(window.app_choice.count()):
                window.app_choice.setCurrentIndex(project)
                inventory.append({'mode': mode, 'category': window.category_choice.currentText(),
                    'project': window.app_choice.currentText(),
                    'page': window.stage_stack.currentIndex(),
                    'buttons': [{'label': b.text(), 'name': b.objectName(), 'enabled': b.isEnabled(),
                                 'explicitly_hidden': b.isHidden(), 'clicked_receivers': b.receivers('2clicked(bool)'),
                                 'toggled_receivers': b.receivers('2toggled(bool)')}
                                for b in window.findChildren(QPushButton)]})
        window.category_choice.setCurrentText('Windows Uygulamaları')
        index = window.app_choice.findText('RunDows')
        if index >= 0:
            window.app_choice.setCurrentIndex(index)
        app.processEvents()
        window.grab().save(str(out / (mode + '.png')))
    window._open_settings()
    app.processEvents()
    window.grab().save(str(out / 'settings.png'))
    (out / 'button-states.json').write_text(json.dumps(inventory, ensure_ascii=False, indent=2), encoding='utf-8')
    print(f'{len(inventory)} mode/category/project states; {len(window.findChildren(QPushButton))} buttons')
    window.close()
