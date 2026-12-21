"""Optional source-derived project identity must be under Version, not Advanced."""
from pathlib import Path
import ast

MAIN = "\n".join(
    (Path(__file__).resolve().parents[1] / filename).read_text(encoding="utf-8-sig")
    for filename in ('main.py', 'src/ui/main_page_builders.py')
)

def test_extra_fields_reuse_bound_inputs_and_are_collapsible():
    assert "('version', 'Kaynak sürümü'), ('publisher', 'Yayıncı')" in MAIN
    assert "('icon', 'Uygulama simgesi'), ('app_id', 'Uygulama kimliği')" in MAIN
    assert "('url', 'Proje adresi')" in MAIN
    assert "extra_toggle = QPushButton('Ek Bilgiler  ▾')" in MAIN
    assert "extra_toggle.setCheckable(True)" in MAIN
    assert "extra_toggle.setFixedHeight(44)" in MAIN
    assert "extra_details.setVisible(False)" in MAIN
    assert "extra_toggle.toggled.connect(toggle_extra)" in MAIN
    assert "extra_details_row.addWidget(advanced_profile_card, 1)" in MAIN

def test_extra_fields_appear_below_original_main_form_not_under_advanced():
    start = MAIN.index("config_section['field_layout'].addWidget(profile_card)")
    toggle = MAIN.index("profile_form.addWidget(extra_toggle_cell, 2, 1)", start)
    details = MAIN.index("config_section['field_layout'].addWidget(extra_details)", toggle)
    advanced = MAIN.index("config_section['advanced'].insertWidget(0, profile_note)", details)
    assert start < toggle < details < advanced
    assert "config_section['advanced'].insertWidget(0, advanced_profile_card)" not in MAIN

def test_syntax():
    ast.parse(MAIN)
