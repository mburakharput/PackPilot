import os
from pathlib import Path
import pytest

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')


@pytest.fixture
def window(tmp_path, monkeypatch):
    import main
    from PySide6.QtWidgets import QApplication
    from catalog import APPLICATIONS
    monkeypatch.setattr(main, 'CONFIG_PATH', tmp_path / 'settings.json')
    monkeypatch.setattr(main.MainWindow, '_load_config', lambda self: {'saved_project_profiles': list(APPLICATIONS.values())})
    app = QApplication.instance() or QApplication([])
    widget = main.MainWindow()
    widget.category_choice.setCurrentText('Windows Uygulamaları')
    widget.app_choice.setCurrentText('RunDows')
    yield widget
    widget.close()
    app.processEvents()


def test_brand_and_all_original_symbols_render(window):
    from PySide6.QtGui import QImage
    from PySide6.QtWidgets import QPushButton
    from visual_identity import APP_NAME, LOGO, SHAPES, PROJECT_ICONS, icon
    assert APP_NAME == 'Package Pilotage'
    assert window.windowTitle().startswith(APP_NAME)
    assert QImage(str(LOGO)).hasAlphaChannel()
    assert not window.windowIcon().isNull()
    for name in SHAPES:
        assert not icon(name).isNull(), name
    for name in PROJECT_ICONS.values():
        assert name in SHAPES
    for button in window.findChildren(QPushButton):
        assert not button.icon().isNull(), button.text()


def test_catalog_renders_bundled_repository_logos(window):
    from PySide6.QtGui import QIcon
    from app_badges import LOGO_SOURCES, PROJECT_LOGOS
    from catalog import CATEGORIES

    for category, projects in CATEGORIES.items():
        window.category_choice.setCurrentText(category)
        for name, project_id in projects.items():
            if project_id not in LOGO_SOURCES:
                continue
            expected = QIcon(str(PROJECT_LOGOS / LOGO_SOURCES[project_id]['file'])).pixmap(24, 24)
            actual = window.app_choice.itemIcon(window.app_choice.findText(name)).pixmap(24, 24)
            assert not expected.isNull(), project_id
            assert actual.toImage() == expected.toImage(), project_id


def test_local_release_card_routes_to_authorized_candidate_upload(window, monkeypatch, tmp_path):
    import main
    source = tmp_path / 'original'
    source.mkdir()
    entry = source / 'main.py'
    entry.write_text('print("personal source")')
    window._set_source_mode('computer')
    window._local_source_folders['rundows'] = str(source)
    window._local_source_entries['rundows'] = str(entry)
    window.version.setText('1.2.3')
    approvals = []
    def yes(parent, title, text, *args):
        approvals.append(text)
        return main.QMessageBox.Yes
    monkeypatch.setattr(main.QMessageBox, 'question', yes)
    calls = []
    monkeypatch.setattr(window, '_launch', lambda command, *a, **kw: calls.append(command))
    assert window.automatic_action_cards['Yeni sürüm hazırla'].isEnabled()
    window._prepare_full_draft()
    assert len(calls) == 1 and Path(calls[0][1]).name == 'local_delivery.py'
    assert '--approve-draft' in calls[0]
    assert calls[0][calls[0].index('--source') + 1] == str(source)
    assert approvals and 'imzasız TEST adayı' in approvals[0]
    assert 'Kaynak kodu ve .env' in approvals[0]


def test_rejecting_local_upload_dialog_launches_nothing(window, monkeypatch, tmp_path):
    import main
    folder = tmp_path / 'source'
    folder.mkdir()
    entry = folder / 'main.py'
    entry.write_text('print(1)')
    window._set_source_mode('computer')
    window._local_source_folders['rundows'] = str(folder)
    window._local_source_entries['rundows'] = str(entry)
    window.version.setText('1.2.3')
    monkeypatch.setattr(main.QMessageBox, 'question', lambda *_: main.QMessageBox.No)
    monkeypatch.setattr(window, '_launch', lambda *_a, **_kw: pytest.fail('unapproved command'))
    window._prepare_local_draft()


def test_old_settings_and_key_locations_are_retained():
    import main
    assert main.CONFIG_PATH.name == '.paketleme-merkezi.json'
    assert main.SIGNING_SETTINGS.name == '.paketleme-merkezi-signing.json'

def test_self_packaging_uses_local_source_and_disables_github(window, monkeypatch):
    import main
    window.app_choice.setCurrentText('Package Pilotage')
    window.automatic_mode_button.click()
    assert window.source_mode == 'computer'
    assert window.version.text() == (main.ROOT / 'VERSION.txt').read_text(encoding='utf-8').strip()
    assert not window.automatic_github_source_button.isEnabled()
    assert not window.automatic_action_cards['Yeni sürüm hazırla'].isEnabled()
    commands = []
    monkeypatch.setattr(window, '_launch', lambda command, *args, **kwargs: commands.append(command))
    previous = window.stage_stack.currentWidget()
    window.automatic_action_cards['Kurulum dosyası oluştur'].click()
    assert len(commands) == 1
    assert commands[0][commands[0].index('--source') + 1] == str(main.ROOT / 'main.py')
    assert window.stage_stack.currentWidget() is previous
