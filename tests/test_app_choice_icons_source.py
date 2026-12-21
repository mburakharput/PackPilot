from pathlib import Path


def test_app_choice_and_project_list_attach_icons():
    main = (Path(__file__).resolve().parents[1] / 'main.py').read_text(encoding='utf-8')
    recovery = (Path(__file__).resolve().parents[1] / 'src/ui/recovery_panel.py').read_text(encoding='utf-8')
    assert 'self.app_choice.setIconSize(QSize(18, 18))' in main
    assert 'self.app_choice.addItem(icon, project_name)' in main
    assert 'self._project_row(p, icon)' in recovery
    assert 'QListWidgetItem(icon,' not in recovery
    assert 'github_logo' in recovery
