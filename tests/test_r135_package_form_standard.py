"""Package customization editor controls follow Expert form size and wrap contracts."""
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
CODE=(ROOT/'src/ui/package_customization_panel.py').read_text(encoding='utf8')

def test_inputs_share_expert_height_and_max_width():
    assert 'from editor_form_standard import EDITOR_HEIGHT, EXPERT_ROW_SPACING, normalize_editor_form' in CODE
    assert 'field.setMaximumWidth(520)' in CODE
    assert 'field.setFixedHeight(EDITOR_HEIGHT)' in CODE
    assert 'control.setMaximumWidth(520)' in CODE
    assert 'control.setFixedHeight(EDITOR_HEIGHT)' in CODE

def test_form_wraps_responsively_and_keeps_row_rhythm():
    assert 'form.setRowWrapPolicy(QFormLayout.WrapLongRows)' in CODE
    assert 'form.setVerticalSpacing(EXPERT_ROW_SPACING)' in CODE
    assert 'normalize_editor_form(form, expert=True)' in CODE

def test_file_browse_buttons_match_helper_standard():
    assert 'browse.setFixedSize(144, EDITOR_HEIGHT)' in CODE
    assert 'icon_browse.setFixedSize(144, EDITOR_HEIGHT)' in CODE

def test_target_version_still_begins_blank_for_new_source():
    assert "if key == 'version':" in CODE
    assert 'version.clear()' in CODE
