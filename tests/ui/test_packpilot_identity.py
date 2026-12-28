import os
from pathlib import Path
import pytest

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')


@pytest.fixture
def window(tmp_path, monkeypatch):
    import main
    from PySide6.QtWidgets import QApplication
    from project_registry import save_project
    registry = tmp_path / 'projects.json'
    save_project(registry, {'id': 'packpilot', 'name': 'PackPilot',
                            'repository': 'mburakharput/PackPilot', 'kind': 'windows'})
    save_project(registry, {'id': 'fixture-extension', 'name': 'Fixture Extension',
                            'repository': 'owner/extension', 'kind': 'extension'})
    monkeypatch.setattr(main, 'registry_path', lambda: registry)
    monkeypatch.setattr('project_registry.registry_path', lambda: registry)
    monkeypatch.setattr('github_sync.registry_path', lambda: registry)
    monkeypatch.setattr('operation_queue_dialog.QUEUE_FILE', tmp_path / 'queue.json')
    test_temp = tmp_path / 'runtime'
    test_temp.mkdir()
    monkeypatch.setattr('tempfile.tempdir', str(test_temp))
    monkeypatch.setattr(main.QMessageBox, 'warning', lambda *_: main.QMessageBox.Ok)
    monkeypatch.setattr(main, 'CONFIG_PATH', tmp_path / 'settings.json')
    monkeypatch.setattr('output_paths.desktop_path', lambda: tmp_path)
    monkeypatch.setattr(main.MainWindow, '_load_config', lambda self: {'github_registry_migrated': True})
    app = QApplication.instance() or QApplication([])
    widget = main.MainWindow()
    widget.category_choice.setCurrentText('Windows Uygulamaları')
    widget.app_choice.setCurrentText('PackPilot')
    yield widget
    widget.close()
    app.processEvents()


def test_brand_and_all_original_symbols_render(window):
    from PySide6.QtGui import QImage
    from PySide6.QtWidgets import QPushButton
    from visual_identity import APP_NAME, LOGO, SHAPES, icon
    assert APP_NAME == 'PackPilot'
    assert window.windowTitle().startswith(APP_NAME)
    assert QImage(str(LOGO)).hasAlphaChannel()
    assert not window.windowIcon().isNull()
    for name in SHAPES:
        assert not icon(name).isNull(), name
    from expert_chooser_card import ExpertChooserCard, ExpertStageMark
    cards = window.findChildren(ExpertChooserCard)
    assert cards
    assert all(isinstance(card.mark, ExpertStageMark) for card in cards)


def test_catalog_uses_source_logo_or_generated_initials(window, tmp_path):
    from PySide6.QtGui import QIcon
    from app_badges import make_app_icon
    from shutil import copyfile
    from visual_identity import LOGO

    source_logo = tmp_path / 'source-logo.png'
    copyfile(LOGO, source_logo)
    expected = QIcon(str(source_logo)).pixmap(24, 24).toImage()
    actual = make_app_icon('Fixture', 'fixture', logo_path=source_logo).pixmap(24, 24).toImage()
    assert actual == expected

    missing = make_app_icon('Fixture', 'fixture', logo_path=tmp_path / 'missing.png')
    initials = make_app_icon('Fixture', 'fixture')
    assert not initials.isNull()
    assert missing.pixmap(24, 24).toImage() == initials.pixmap(24, 24).toImage()


def test_local_release_card_routes_to_common_setup_pipeline():
    from release_workflow_actions import ReleaseWorkflowActionsMixin

    class Host(ReleaseWorkflowActionsMixin):
        def _start_automatic_stages(self, **options):
            return options

    assert Host()._prepare_full_draft() == {'release': True, 'setup': True}


def test_application_row_uses_a_separate_technology_cell(window):
    from PySide6.QtGui import QIcon
    from PySide6.QtWidgets import QLabel

    row = window.recovery_panel._project_row({
        'name': 'Fixture', 'kind': 'windows', 'repository': 'owner/fixture',
        'source_facts': {'technology': 'Python + Node.js + PowerShell'},
    }, QIcon())
    kind = row.findChild(QLabel, 'registeredApplicationKind')
    assert not kind.text()
    assert not kind.pixmap().isNull()
    assert kind.accessibleName() == kind.toolTip() == 'Windows uygulaması'
    technology = row.findChild(QLabel, 'registeredApplicationTechnology')
    assert technology.text() == technology.toolTip() == 'Python + Node.js + PowerShell'


def test_projects_heading_uses_release_task_layout(window):
    from expert_chooser_card import ExpertStageMark
    from PySide6.QtWidgets import QFrame, QLabel, QPushButton

    header = window.recovery_panel.findChild(QFrame, 'releaseTaskCompactHeader')
    assert header.findChild(QLabel, 'releaseTaskHeading').text() == 'Uygulamalarım'
    assert header.findChild(ExpertStageMark) is not None
    assert [button.text() for button in header.findChildren(QPushButton)] == ['Geri', 'Yenile', 'Ana Sayfa']


def test_expert_category_change_waits_for_explicit_source(window, monkeypatch):
    imports = []
    monkeypatch.setattr('source_inspection_worker.start_source_inspection',
                        lambda **options: imports.append(options['context']))
    window.category_choice.setCurrentText('Tarayıcı Eklentileri')
    assert window.expert_app_selection.currentIndex() == 0
    assert window.automatic_app_selection.currentIndex() == 0
    assert window._expert_profile_context() == ('', 'github', '')
    assert not window._expert_source_pending
    assert imports == []

    window.expert_app_selection.setCurrentText('Fixture Extension')
    assert imports == [('fixture-extension', 'github', 'owner/extension')]
    window.category_choice.setCurrentText('Windows Uygulamaları')
    assert window._expert_profile_context() == ('', 'github', '')
    assert not window._expert_source_pending
    assert len(imports) == 1

    window.expert_source_repository.setText('owner/direct')
    window._accept_expert_repository()
    assert imports[-1] == ('', 'github', 'owner/direct')


def test_update_action_fits_sidebar_when_visible(window):
    from PySide6.QtWidgets import QApplication

    window.resize(1280, 800)
    window.show()
    window.sidebar_update_action.show()
    QApplication.processEvents()
    card = window.sidebar_update_frame
    assert card.isVisible()
    assert window.sidebar_brand_name.width() >= window.sidebar_brand_name.fontMetrics().horizontalAdvance('PackPilot')
    assert card.contentsRect().contains(window.sidebar_update_action.geometry())


def test_local_metadata_refresh_reports_when_facts_are_unchanged(window, tmp_path, monkeypatch):
    from project_registry import load, save_project

    panel = window.recovery_panel
    panel.registry = tmp_path / 'isolated-projects.json'
    save_project(panel.registry, {'id': 'local-fixture', 'name': 'Fixture', 'kind': 'windows',
                                  'source_type': 'local', 'source_path': str(tmp_path),
                                  'source_facts': {'technology': 'Python'}})
    project = load(panel.registry)[0]
    monkeypatch.setattr(panel, 'selected', lambda: project)
    requests = []
    monkeypatch.setattr(panel, '_fetch_source_facts', requests.append)
    panel.refresh_selected_source()
    assert requests == [project]
    identity = (project['id'], project['repository'])
    assert panel._source_refresh_status[identity][0]
    panel._source_facts_ready(*identity, project['source_facts'], '')
    assert panel._source_refresh_status[identity] == (False, 'Kaynak bilgileri zaten güncel.')


def test_old_settings_and_key_locations_are_retained():
    import main
    assert main.CONFIG_PATH.name == 'settings.json'
    assert main.SIGNING_SETTINGS.name == '.paketleme-merkezi-signing.json'

def test_self_packaging_preserves_both_source_choices(window, monkeypatch, tmp_path, qtbot):
    """Source-switching remains available; no unverified auto build is authorized."""
    import main
    from shutil import copy2
    from packpilot_package import SOURCE_BUILD_FILES

    window._set_usage_mode('automatic', persist=False)
    window.app_choice.setCurrentText('PackPilot')
    window._set_source_mode('github')
    assert window.source_mode == 'github'
    assert window.automatic_github_source_button.isEnabled()
    # A catalog selection is not a verified source. The primary action must
    # stay disabled when its context lacks a usable repository/source.
    if not window._expert_profile_context()[2]:
        assert not window.automatic_action_cards['Yeni sürüm hazırla'].isEnabled()

    window._set_source_mode('computer')
    window._set_local_self_version(main.ROOT)
    assert window.version.text() == (main.ROOT / 'metadata' / 'VERSION.txt').read_text(encoding='utf-8').strip()
    source = tmp_path / 'local-packpilot'
    source.mkdir()
    for name in SOURCE_BUILD_FILES | {'metadata/VERSION.txt', 'metadata/PACKAGE_INFO.json', 'packpilot-package.json', 'main.py'}:
        target = source / name
        target.parent.mkdir(parents=True, exist_ok=True)
        copy2(main.ROOT / name, target)
    assert window._accept_automatic_local_source(str(source))
    assert window.source_mode == 'computer'
    assert window._expert_profile_context()[2] == str(source)
    # Source selection only schedules read-only inspection. It cannot launch
    # build/sign/publish by itself, and must preserve the selected local input.
    commands = []
    monkeypatch.setattr(window, '_launch', lambda command, *args, **kwargs: commands.append(command))
    qtbot.wait(100)
    assert not commands
    assert window._expert_profile_context()[2] == str(source)
    assert window.automatic_local_source_button.isChecked()


def test_self_local_source_exposes_review_and_draft_actions(window, monkeypatch, tmp_path):
    """PR preview uses the release route; it never uploads without approval."""
    window.app_choice.setCurrentText('PackPilot')
    window._set_source_mode('computer')
    window._local_source_folders['packpilot'] = str(tmp_path)
    window._local_source_entries['packpilot'] = str(tmp_path / 'main.py')
    window._navigation_activate_route('publish-source')
    window.release_center_panel.source_folder.setText(str(tmp_path))
    # The Publishing Center owns its own registered-app selector. Use that
    # actual visible selector (by stable registry ID), not a stale global
    # combo populated for whichever category was previously active.
    panel = window.release_center_panel
    panel._sync_source_application_selector()
    index = panel.source_app_choice.findData('packpilot')
    assert index > 0, 'PackPilot is missing from the registered Publishing Center app list'
    panel.source_app_choice.setCurrentIndex(index)
    assert window.selected_application_id() == 'packpilot'
    window._set_source_mode('computer')
    # Changing the app/source may invalidate a previous local folder text.
    panel.source_folder.setText(str(tmp_path))
    window.show()
    from PySide6.QtWidgets import QApplication
    QApplication.instance().processEvents()
    assert not window.local_pr_review_button.isVisible()
    assert not window.local_pr_upload_button.isVisible()

    # The page delegates to the dedicated preview gate. Avoid asserting that
    # it bypasses that gate to call the generic job launcher directly.
    requests = []
    monkeypatch.setattr(window, '_local_to_github_pr',
                        lambda upload=False, **kw: requests.append((upload, kw)))
    assert window.thread is None, 'An unrelated active operation blocks PR preview'
    assert window._require_application(), 'Selected source app is not registered'
    assert window.release_center_panel.source_folder.text().strip() == str(tmp_path)
    window.release_center_panel._source_action(False)
    assert requests == [(False, {'source': str(tmp_path), 'source_mode': 'folder',
                                'sync': window.release_center_panel.source_upload_method.currentData() == 'sync'})]


def test_type_column_matches_category_icons_after_theme_and_source_refresh(window, tmp_path):
    from PySide6.QtCore import Qt
    from PySide6.QtWidgets import QLabel
    from visual_identity import icon

    from project_registry import save_project
    panel = window.recovery_panel
    panel.registry = tmp_path / 'kind-icon-projects.json'
    save_project(panel.registry, {'id': 'packpilot', 'name': 'PackPilot',
                                  'repository': 'owner/packpilot', 'kind': 'windows'})
    save_project(panel.registry, {'id': 'fixture-extension', 'name': 'Extension',
                                  'repository': 'owner/extension', 'kind': 'extension'})
    panel.refresh()
    expected = {
        'packpilot': ('windows', 'windows-logo', 'Windows uygulaması'),
        'fixture-extension': ('extension', 'extension-puzzle', 'Tarayıcı eklentisi'),
    }

    for dark, color in ((True, '#cbd5e1'), (False, '#334155'), (True, '#cbd5e1')):
        window.theme.setCurrentIndex(0 if dark else 1)
        for project_id, (category, mark, caption) in expected.items():
            item = panel.projects.item(panel._displayed_project_ids.index(project_id))
            row = panel.projects.itemWidget(item)
            label = row.findChild(QLabel, 'registeredApplicationKind')
            expected_image = icon(mark, color).pixmap(17, 17).toImage()
            assert not label.text()
            assert label.pixmap().toImage() == expected_image
            assert label.pixmap().toImage() == panel.project_category_buttons[category].icon().pixmap(17, 17).toImage()
            assert label.alignment() == Qt.AlignCenter
            assert label.toolTip() == label.accessibleName() == caption
            assert caption in item.toolTip()
            project = next(p for p in panel.items if p['id'] == project_id)
            panel.update_registered_source_display(project_id, {**project, 'source_facts': {'version': '9.8.7'}})
            assert not label.text()
            assert label.pixmap().toImage() == expected_image
            assert caption in item.toolTip()
            assert row.findChild(QLabel, 'registeredApplicationVersion').text() == '9.8.7'
