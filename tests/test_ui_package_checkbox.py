from pathlib import Path

SOURCE = (Path(__file__).resolve().parents[1] / 'main.py').read_text(encoding='utf-8')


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
    assert "APPLICATIONS[name] in ('rundows', 'paranoya')" in SOURCE


def test_disabled_option_remains_readable():
    assert 'QCheckBox:disabled {{ color: {muted}; }}' in SOURCE
