"""Approved simple Stage 1 accordion, with existing operations preserved."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SOURCE = (ROOT / 'src/ui/expert_stage_layout.py').read_text(encoding='utf-8')
STYLE = (ROOT / 'src/ui/theme_stylesheet.py').read_text(encoding='utf-8')


def test_four_simple_rows_have_short_help_and_start_collapsed():
    for text in ('Depo eşleştirme, sürüm ve kaynak kimliği',
                 'Kaynak alma, iş klasörü ve doğrulama',
                 'Değişiklik karşılaştırma ve PR hazırlığı',
                 'İş klasörleri ve güvenli bakım işlemleri'):
        assert text in SOURCE
    assert 'body.hide()' in SOURCE
    assert "description.setObjectName('expertSourceToolDescription')" in SOURCE
    assert "disclosure.setAccessibleName(title)" in SOURCE
    assert 'description.setVisible(single_column and available >= 900)' in SOURCE

def test_all_stages_stack_group_headers_and_maintain_existing_handlers():
    assert "single_column=True" in SOURCE
    assert "source_tools.addWidget(host.sync_button)" in SOURCE
    assert "transfer(item, source_tools)" in SOURCE
    assert "transfer(item, maintenance)" in SOURCE
    assert "disclosure.toggled.connect" in SOURCE

def test_style_uses_theme_colors_for_simple_rows():
    assert 'QWidget#expertSourceToolHeader' in STYLE
    assert 'QLabel#expertSourceToolDescription' in STYLE
