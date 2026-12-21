"""Regression: target version must expand like adjacent identity fields."""
from pathlib import Path

PANEL = (Path(__file__).resolve().parents[1] / 'src/ui/package_customization_panel.py').read_text(encoding='utf-8')


def test_target_version_field_uses_same_editor_constraints_as_identity_rows():
    assert "version=text_row(identity,'Hedef sürüm'" in PANEL
    assert "name=text_row(identity,'Görünen uygulama adı'" in PANEL
    assert "publisher=text_row(identity,'Yayıncı'" in PANEL
    assert "field.setMaximumWidth(520)" in PANEL
    assert "field.setFixedHeight(EDITOR_HEIGHT)" in PANEL


def test_warning_indicator_does_not_leave_a_flex_spacer_after_version_input():
    code = PANEL.split('def text_row(', 1)[1].split('def tab(', 1)[0]
    assert 'row.addWidget(field, 1)' in code
    assert 'row.addWidget(indicator, 0)' in code
    assert 'row.addStretch()' not in code
    assert 'version_warning.hide()' in PANEL
    assert 'version_warning.setVisible(locked)' in PANEL
