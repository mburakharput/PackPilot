from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_rows_have_subtle_alternating_background_and_clear_selection():
    source = (ROOT / "src/ui/recovery_panel.py").read_text(encoding="utf-8")
    qss = (ROOT / "src/ui/theme_stylesheet.py").read_text(encoding="utf-8")
    assert "row.setProperty('alternate', bool(alternate))" in source
    assert 'QWidget#registeredApplicationRow[alternate="true"]' in qss
    assert 'QWidget#registeredApplicationRow[selected="true"]' in qss
    assert 'background: {bg};' in qss


def test_name_cell_has_no_dark_patch_and_single_icon_kept():
    source = (ROOT / "src/ui/recovery_panel.py").read_text(encoding="utf-8")
    qss = (ROOT / "src/ui/theme_stylesheet.py").read_text(encoding="utf-8")
    assert "app_cell.setObjectName('registeredApplicationNameCell')" in source
    assert 'QWidget#registeredApplicationRow QWidget#registeredApplicationNameCell' in qss
    assert 'background: transparent;' in qss
    assert "app_icon.setPixmap(icon.pixmap(19, 19))" in source
