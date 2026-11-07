from pathlib import Path


def test_qshortcut_imported_from_qtgui_not_qtwidgets():
    source = (Path(__file__).resolve().parents[1] / "main.py").read_text(encoding="utf-8")
    gui_line = next(line for line in source.splitlines() if line.startswith("from PySide6.QtGui import"))
    assert "QShortcut" in gui_line
    widget_import = source.split("from PySide6.QtWidgets import (", 1)[1].split(")", 1)[0]
    assert "QShortcut" not in widget_import
