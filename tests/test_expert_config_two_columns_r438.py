"""Config form uses paired 44px editors; additional identity stays collapsible."""
from pathlib import Path
import ast

SRC = (Path(__file__).resolve().parents[1] / 'src/ui/main_page_builders.py').read_text('utf-8')

def test_two_column_labels_above_editors():
    assert 'profile_form = QGridLayout(profile_card)' in SRC
    assert 'profile_form.setColumnStretch(0, 1)' in SRC
    assert 'profile_form.setColumnStretch(1, 1)' in SRC
    assert 'form.addWidget(field_group, position // 2, position % 2)' in SRC
    assert 'group_layout.addWidget(caption)' in SRC
    assert 'group_layout.addWidget(field)' in SRC
    assert 'field.setFixedHeight(44)' in SRC
    assert 'field.setFixedSize(520, 44)' not in SRC

def test_details_stay_above_actions_and_reuse_editors():
    assert 'advanced_profile_form = QGridLayout(advanced_profile_card)' in SRC
    assert 'profile_form.addWidget(extra_toggle_cell, 2, 1)' in SRC
    assert "config_section['field_layout'].addWidget(extra_details)" in SRC
    assert 'extra_toggle.toggled.connect(toggle_extra)' in SRC
    assert 'extra_toggle.setFixedHeight(44)' in SRC
    assert "extra_toggle_cell_layout.addWidget(QLabel('Diğer bilgiler'))" in SRC
    assert "config_section['field_layout'].addLayout(extra_toggle_row)" not in SRC
    assert "self.expert_profile_inputs[key] = field" in SRC
    assert 'extra_details.setVisible(False)' in SRC

def test_parse():
    ast.parse(SRC)
