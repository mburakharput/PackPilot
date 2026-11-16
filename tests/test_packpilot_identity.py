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
    monkeypatch.setattr('output_paths.desktop_path', lambda: tmp_path)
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
    assert APP_NAME == 'PackPilot'
    assert window.windowTitle().startswith(APP_NAME)
    assert QImage(str(LOGO)).hasAlphaChannel()
    assert not window.windowIcon().isNull()
    for name in SHAPES:
        assert not icon(name).isNull(), name
    for name in PROJECT_ICONS.values():
        assert name in SHAPES
    from expert_chooser_card import ExpertChooserCard, ExpertStageMark
    cards = window.findChildren(ExpertChooserCard)
    assert cards
    assert all(isinstance(card.mark, ExpertStageMark) for card in cards)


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


def test_local_release_card_routes_to_signed_common_draft_pipeline(window, monkeypatch, tmp_path):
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
    import signing_manager
    monkeypatch.setattr(signing_manager, 'key_status', lambda *args: {'fingerprint': 'test'})
    monkeypatch.setattr(window, '_release_public_key', lambda: str(tmp_path / 'trusted.pem'))
    calls = []
    monkeypatch.setattr(window, '_launch', lambda command, *a, **kw: calls.append(command))
    assert window.automatic_action_cards['Yeni sürüm hazırla'].isEnabled()
    window._prepare_full_draft()
    assert len(calls) == 1 and Path(calls[0][1]).name == 'automatic_draft_pipeline.py'
    assert '--approve-draft' in calls[0]
    assert calls[0][calls[0].index('--source') + 1] == str(source)
    assert '--trusted-key' in calls[0]
    assert approvals and 'Ed25519' in approvals[0]
    assert 'RESMÎ YAYIN YAPILMAZ' in approvals[0]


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

def test_self_packaging_preserves_both_source_choices(window, monkeypatch, tmp_path, qtbot):
    import main
    from shutil import copy2
    from packpilot_package import SOURCE_BUILD_FILES
    window.app_choice.setCurrentText('PackPilot')
    window.automatic_mode_button.click()
    window._set_source_mode('github')
    assert window.source_mode == 'github'
    assert window.automatic_github_source_button.isEnabled()
    assert window.automatic_action_cards['Yeni sürüm hazırla'].isEnabled()
    assert window.source.text() == 'mburakharput/PackPilot'
    window._set_source_mode('computer')
    window._set_local_self_version(main.ROOT)
    assert window.version.text() == (main.ROOT / 'VERSION.txt').read_text(encoding='utf-8').strip()
    source = tmp_path / 'local-packpilot'
    source.mkdir()
    for name in SOURCE_BUILD_FILES | {'VERSION.txt', 'PACKAGE_INFO.json', 'packpilot-package.json', 'main.py'}:
        target = source / name
        target.parent.mkdir(parents=True, exist_ok=True)
        copy2(main.ROOT / name, target)
    assert window._accept_automatic_local_source(str(source))
    commands = []
    monkeypatch.setattr(window, '_launch', lambda command, *args, **kwargs: commands.append(command))
    previous = window.stage_stack.currentWidget()
    window._automatic_build()
    qtbot.waitUntil(lambda: window._automatic_stages is None, timeout=12000)
    assert not window._expert_source_error, window.expert_profile_inspection_warning.text()
    assert len(commands) == 1
    assert commands[0][commands[0].index('--source') + 1] == str(source)
    assert '--test-only' in commands[0] and '--preflight-build' in commands[0]
    assert window.stage_stack.currentWidget() is previous



def test_self_local_source_exposes_review_and_draft_actions(window, monkeypatch, tmp_path):
    window.app_choice.setCurrentText('PackPilot')
    window._set_source_mode('computer')
    window._local_source_folders['packpilot'] = str(tmp_path)
    window._local_source_entries['packpilot'] = str(tmp_path / 'main.py')
    window._navigation_activate_route('publish-source')
    window.release_center_panel.source_folder.setText(str(tmp_path))
    window.show()
    from PySide6.QtWidgets import QApplication
    QApplication.instance().processEvents()
    assert not window.local_pr_review_button.isVisible()
    assert not window.local_pr_upload_button.isVisible()
    calls = []
    monkeypatch.setattr(window, '_launch', lambda command, *args, **kwargs: calls.append(command))
    window.release_center_panel._source_action(False)
    assert len(calls) == 1
    assert '--upload' not in calls[0]
    assert '--require-private' in calls[0]
    assert calls[0][calls[0].index('--source')+1] == str(tmp_path)
    assert calls[0][calls[0].index('--app')+1] == 'packpilot'
