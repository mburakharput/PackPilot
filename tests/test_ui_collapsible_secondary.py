"""Protect compact action groups without requiring a Windows Qt display."""
from pathlib import Path

SOURCE = (Path(__file__).resolve().parents[1] / 'main.py').read_text(encoding='utf-8')


def test_secondary_actions_are_collapsible_for_long_stages():
    assert "secondary_toggle.setCheckable(True)" in SOURCE
    assert "secondary_toggle.setChecked(len(controls) < 6)" in SOURCE
    assert "secondary_panel.setVisible(secondary_toggle.isChecked())" in SOURCE


def test_search_expands_hidden_secondary_results():
    assert "search.textChanged.connect(lambda query, toggle=secondary_toggle:" in SOURCE
    assert "toggle.setChecked(True) if query.strip() and toggle.isVisible() else None" in SOURCE
    assert "self._refresh_stage_tool_group(stage)" in SOURCE


def test_collapse_does_not_rewire_or_remove_actions():
    assert "secondary_layout.addLayout(grid)" in SOURCE
    assert "grid.addWidget(button, index // 2, index % 2)" in SOURCE
    assert "pane.setVisible(checked)" in SOURCE
