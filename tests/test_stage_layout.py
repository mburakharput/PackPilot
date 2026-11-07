"""UI stage grouping regression checks without requiring a graphical display."""
from pathlib import Path
import ast

SOURCE = Path(__file__).resolve().parents[1].joinpath('main.py').read_text(encoding='utf-8')
TREE = ast.parse(SOURCE)


def test_stage_sections_are_ordered_and_complete():
    assert SOURCE.count('self._add_stage(self.sidebar_layout,') == 7
    for name in ('Hazırlık ve gerekli araçlar', 'Kaynak kodu ve sürüm kontrolü',
                 'GitHub Runner kurulumu', 'Derleme ve test paketleme',
                 'Artifact ve test kanıtlarını doğrulama',
                 'İmza anahtarları ve güvenli imzalama', 'Yayın öncesi son kontrol'):
        assert name in SOURCE


def test_stage_panels_expand_and_collapse_without_cutting_buttons():
    method = next(n for n in ast.walk(TREE)
                  if isinstance(n, ast.FunctionDef) and n.name == '_add_stage')
    code = ast.unparse(method)
    assert 'setCheckable(True)' in code
    assert 'self.stage_stack.addWidget(stage_scroll)' in code
    assert 'stage_scroll.setWidget(panel)' in code
    assert 'self._select_stage(i)' in code
    assert 'self.stage_stack.setCurrentIndex(index)' in SOURCE
    assert 'index // 2, index % 2' in code


def test_source_and_packaging_options_live_under_stages():
    assert 'extra=source_form' in SOURCE
    assert 'extra=build_form' in SOURCE
    assert 'extra=signing_row' in SOURCE
    assert 'tools_layout.addLayout(setup_row)' in SOURCE
    assert 'QToolBox' not in SOURCE
