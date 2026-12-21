"""Regression: restore 8-card test home, keep registered buttons responsive."""
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
read = lambda name: (ROOT / name).read_text(encoding='utf8')


def test_global_standardizer_excludes_responsive_registered_controls():
    panel = read('src/ui/recovery_panel.py')
    buttons = read('src/ui/action_layout.py')
    for name in ('registeredClearSelectionButton', 'registeredProjectActionButton', 'registeredApplicationFilter'):
        assert name in buttons
        assert name in panel
    assert panel.count("setProperty('skipButtonStandardization', True)") >= 3
    assert "self.clear_project_selection_button.setFixedSize(34, 34)" in panel


def test_compact_actions_use_available_width_and_only_wrap_when_needed():
    code = read('src/ui/recovery_panel.py')
    assert 'horizontal_card, columns = card_layout_for_width(width)' in code
    assert 'self.project_actions_container.setMaximumWidth(16777215)' in code
    from registered_card_breakpoints import card_layout_for_width
    assert card_layout_for_width(950) == (True, 2)
    assert card_layout_for_width(600) == (False, 2)
    assert 'QHBoxLayout.TopToBottom' in code
    assert 'self.clear_project_selection_button.clicked.connect(self.clear_project_selection)' in code


def test_test_center_home_is_equal_card_chooser():
    source = read('src/ui/test_center_workspace.py')
    assert 'def open_test_center_overview(host):\n    """Show the approved eight equal Test Merkezi cards' in source
    assert '_open_legacy_test_area_chooser(host)' in source
    assert 'ExpertChooserCard(' in source
    assert 'expert_card_columns(' in source
    assert "grid.setColumnStretch(col, 1 if col < columns else 0)" in source
    assert 'if route == \'tests-home\':' in source
    main = read('main.py')
    assert "reflow_test_center_cards(self)" in main
