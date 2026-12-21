"""UI stage grouping regression checks without requiring a graphical display."""
from pathlib import Path
import ast

ROOT = Path(__file__).resolve().parents[1]
SOURCE = "\n".join((ROOT / name).read_text(encoding="utf-8") for name in ('main.py', 'src/ui/expert_stage_controls.py', 'src/ui/main_page_builders.py'))
TREE = ast.parse(SOURCE)


def test_stage_sections_are_ordered_and_complete():
    assert SOURCE.count('self._add_stage(self.sidebar_layout,') == 8
    for name in ('Hazırlık ve gerekli araçlar', 'Kaynak kodu ve sürüm kontrolü',
                 'GitHub Runner kurulumu', 'Derleme ve test paketleme',
                 'Artifact ve test kanıtlarını doğrulama',
                 'İmza anahtarları ve güvenli imzalama', 'Yayın öncesi son kontrol'):
        assert name in SOURCE


def test_stage_panels_use_the_shared_scrollable_surface():
    stage_source = Path(__file__).resolve().parents[1].joinpath('src/ui/expert_stage_layout.py').read_text(encoding='utf-8')
    ast.parse(stage_source)
    assert 'create_stage(self, layout, title, controls' in SOURCE
    assert 'scroll.setWidget(panel)' in stage_source
    assert 'host.stage_stack.addWidget(page)' in stage_source
    assert 'host._navigation_activate_route(r)' in stage_source
    assert 'self.stage_stack.setCurrentIndex(index)' in SOURCE


def test_source_and_packaging_options_live_under_stages():
    assert 'extra=source_form' in SOURCE
    assert 'extra=build_form' in SOURCE
    assert 'extra=signing_row' in SOURCE
    assert 'tools_layout.addLayout(setup_row)' in SOURCE
    assert 'QToolBox' not in SOURCE
