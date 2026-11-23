from ui_contract_sources import read_ui_contract
from pathlib import Path

SOURCE = read_ui_contract(Path(__file__).resolve().parents[1])


def test_package_checkbox_has_explicit_checked_and_unchecked_states():
    assert "self.package.setObjectName('packageOption')" in SOURCE
    assert "QCheckBox::indicator {{ width: 18px;" in SOURCE
    assert "QCheckBox::indicator:checked" in SOURCE
    assert "QCheckBox::indicator:unchecked:hover" in SOURCE
    assert "image: url(\"{check_icon}\")" in SOURCE
    assert (Path(__file__).resolve().parents[1] / "assets" / "checkbox_checked.png").is_file()
    assert 'QCheckBox {{ background: transparent;' in SOURCE


def test_install_path_hint_only_for_windows_apps():
    assert "self.install_path_hint.setVisible(" in SOURCE
    assert "self.registered_projects.get(APPLICATIONS[name], {}).get('kind') == 'windows'" in SOURCE


def test_disabled_option_remains_readable():
    assert 'QCheckBox:disabled {{ color: {muted}; }}' in SOURCE
