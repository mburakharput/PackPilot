"""Check accessible primary/secondary stage grouping without Qt runtime."""
import ast
from pathlib import Path

SOURCE = (Path(__file__).resolve().parents[1] / 'main.py').read_text(encoding='utf-8')
TREE = ast.parse(SOURCE)


def _source(method):
    return ast.unparse(next(node for node in ast.walk(TREE)
                            if isinstance(node, ast.FunctionDef) and node.name == method))


def test_primary_action_is_distinct_and_kept_visible():
    source = _source('_add_stage')
    assert 'primary = controls[0]' in source
    assert "primary.setObjectName('actionButton')" in source
    assert 'content.addWidget(primary)' in source
    assert 'ÖNERİLEN İŞLEM' in source


def test_secondary_actions_remain_connected_and_responsive():
    source = _source('_add_stage')
    assert 'secondary_controls = list(controls[1:])' in source
    assert 'grid.addWidget(button, index // 2, index % 2)' in source
    assert 'self._responsive_grids.append((grid, secondary_controls))' in source
    assert "button.setObjectName('secondaryButton')" in source


def test_stage_search_still_filters_every_action():
    source = _source('_add_stage')
    assert "'actions': tuple(controls)" in source
    assert 'self._refresh_stage_tool_group(stage)' in source
    assert 'content.addWidget(search)' in source
