"""Real form must replace, not duplicate, the compact summary in expert mode."""
from pathlib import Path
import ast

ROOT=Path(__file__).resolve().parents[1]
LAYOUT=(ROOT/'src/ui/expert_stage_layout.py').read_text(encoding='utf-8')
MAIN=(ROOT/'src/ui/main_page_builders.py').read_text(encoding='utf-8')


def test_all_stages_use_fixed_size_progress_and_footer():
    assert "dot.setFixedSize(42, 42)" in LAYOUT
    assert "progress_divider.setObjectName('expertSourceProgressDivider')" in LAYOUT
    assert "button.setFixedSize(192, 44)" in LAYOUT
    assert "toggle.setFixedSize(320, 44)" in LAYOUT


def test_config_has_single_real_editable_form_not_duplicate_context():
    assert "if route not in ('expert-source', 'expert-config', 'expert-customize'):" in LAYOUT
    assert "config_section['field_layout'].addWidget(profile_card)" in MAIN
    assert "config_details.insertWidget(0, profile_card)" not in MAIN
    assert "form.addWidget(field_group, position // 2, position % 2)" in MAIN
    assert "advanced_profile_form = QGridLayout(advanced_profile_card)" in MAIN
    assert "extra_details_row.addWidget(advanced_profile_card, 1)" in MAIN
    assert "config_section['field_layout'].addWidget(extra_details)" in MAIN
    assert "config_section['advanced'].insertWidget(0, advanced_profile_card)" not in MAIN
    assert "field.setFixedHeight(44)" in MAIN
    assert "group_layout.addWidget(caption)" in MAIN
    for key in ('name', 'technology', 'entry', 'recipe', 'version', 'publisher', 'icon', 'app_id', 'url'):
        assert "('"+key+"', " in MAIN
    assert "field.textEdited.connect(lambda value, name=key: self._edit_expert_profile(name, value))" in MAIN
    assert "field.setReadOnly(key in ('technology', 'version'))" in MAIN


def test_legacy_details_present_only_under_advanced_in_other_stages():
    assert "if stage_index in (0, 1):" in LAYOUT
    assert "section['advanced'].insertWidget(0, old_details)" in LAYOUT
    assert "config_section['advanced'].insertWidget(0, config_section['details_widget'])" in MAIN
    assert "content.addWidget(details_widget)" in LAYOUT
    assert "advanced_widget.hide()" in LAYOUT


def test_syntax():
    ast.parse(LAYOUT)
    ast.parse(MAIN)
