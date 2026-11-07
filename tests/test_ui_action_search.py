"""Long stage tools must be searchable without changing any operation wiring."""
from pathlib import Path
import ast

SOURCE = (Path(__file__).resolve().parents[1] / 'main.py').read_text(encoding='utf-8')


def test_main_py_still_parses():
    ast.parse(SOURCE)


def test_long_stage_has_search_with_clear_button():
    assert "if len(controls) >= 6:" in SOURCE
    assert "search.setClearButtonEnabled(True)" in SOURCE
    assert "search.textChanged.connect" in SOURCE
    assert "stageActionSearch" in SOURCE


def test_search_does_not_remove_buttons_or_change_callbacks():
    assert "button.setVisible(matches)" in SOURCE
    assert "def _filter_stage_actions(query, actions, count_label):" in SOURCE
    assert "button.clicked.disconnect" not in SOURCE
    assert "button.deleteLater()" not in SOURCE


def test_search_counts_visible_actions():
    assert "visible += bool(matches)" in SOURCE
    assert "işlem gösteriliyor" in SOURCE
