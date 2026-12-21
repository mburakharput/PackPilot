from pathlib import Path


def test_release_center_repository_listing_is_async():
    from ui_contract_sources import read_release_center_contract
    source = read_release_center_contract(Path(__file__).resolve().parents[1])
    assert 'class RepositoryListWorker(QThread)' in source
    assert 'available_repositories()' in source
    assert 'worker.start()' in source
    assert 'worker.completed.connect(self._repositories_loaded)' in source


def test_repository_mapping_uses_searchable_choices_and_preserves_saved_values():
    from ui_contract_sources import read_release_center_contract
    source = read_release_center_contract(Path(__file__).resolve().parents[1])
    assert 'self.default_repo = QComboBox()' in source
    assert 'self.mapping_repo = QComboBox()' in source
    assert 'setEditable(True)' in source
    assert 'combo.setEditText(previous)' in source
    assert 'not r.get(\'private\')' in source
    assert 'self.default_repo.currentText().strip()' in source
    assert 'self.mapping_repo.currentText().strip()' in source


def test_existing_projects_repository_selection_remains_connected():
    source = (Path(__file__).resolve().parents[1] / 'src/ui/recovery_panel.py').read_text(encoding='utf-8')
    assert "('GitHub hesabımdan', self.add_from_github)" in source
    assert "chooser.setSelectionMode(QAbstractItemView.ExtendedSelection)" in source


def test_login_refreshes_discovery_and_repository_choices_show_icons(monkeypatch):
    """Real combo values, icons, public-only mapping and retained selections."""
    import os
    os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
    from types import SimpleNamespace
    from PySide6.QtWidgets import QApplication, QComboBox, QLabel, QLineEdit, QPushButton
    from PySide6.QtGui import QIcon, QPixmap
    from release_center_panel import ReleaseCenterPanel
    import app_badges

    app = QApplication.instance() or QApplication([])
    monkeypatch.setattr(app_badges, 'make_app_icon', lambda *a, **k: QIcon(QPixmap(1, 1)))
    source = QComboBox()
    default = QComboBox()
    mapping = QComboBox()
    for combo in (default, mapping):
        combo.setEditable(True)
        combo.setEditText('owner/saved')
    panel = SimpleNamespace(
        _available_repositories=[], source_repo=source, default_repo=default,
        mapping_repo=mapping, repository_status=QLabel(),
        register_source_button=QPushButton(), package_registered_button=QPushButton(),
        source_identity=QLineEdit(), _confirmed_preview=object(),
        _sync_home_application=lambda: None)
    repositories = [
        {'name': 'Public', 'repository': 'owner/public', 'private': False},
        {'name': 'Private', 'repository': 'owner/private', 'private': True},
    ]
    ReleaseCenterPanel._repositories_loaded(panel, repositories, None)
    assert source.count() == 3
    assert source.itemData(1) == 'owner/public'
    assert source.itemData(2) == 'owner/private'
    assert not source.itemIcon(1).isNull()
    assert 'Herkese açık' in source.itemText(1)
    assert 'Özel' in source.itemText(2)
    for combo in (default, mapping):
        assert combo.currentText() == 'owner/saved'
        assert combo.findData('owner/public') >= 0
        assert combo.findData('owner/private') < 0
    assert '1 herkese açık' in panel.repository_status.text()
    from ui_contract_sources import read_ui_contract
    main = read_ui_contract(Path(__file__).resolve().parents[1])
    assert '_refresh_github_repositories(after_login=True)' in main
