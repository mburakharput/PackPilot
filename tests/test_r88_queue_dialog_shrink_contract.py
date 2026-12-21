"""The history queue must be shrinkable before its responsive grid can reflow."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_queue_dialog_does_not_clamp_to_three_column_layout_minimum():
    code = (ROOT / 'src/ui/operation_queue_dialog.py').read_text(encoding='utf-8')
    assert 'QLayout.SizeConstraint.SetNoConstraint' in code
    assert 'self.setMinimumSize(0, 0)' in code
    assert 'self.table.setMinimumWidth(0)' in code
    assert 'columns = 3 if self.width() >= 930 else 2 if self.width() >= 650 else 1' in code
