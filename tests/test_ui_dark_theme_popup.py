from pathlib import Path

SRC = (Path(__file__).resolve().parents[1] / 'main.py').read_text(encoding='utf-8')

def test_popup_has_explicit_styled_list_view():
    assert 'QListView(combo)' in SRC
    assert 'self.install_choice.setView(QListView(self.install_choice))' in SRC
    assert 'QListView::item:selected' in SRC

def test_generic_descendant_rule_does_not_erase_buttons():
    assert 'QFrame#workSurface QWidget' not in SRC
    assert 'QFrame#sidebar QWidget' not in SRC
    assert 'QPushButton, QToolButton {{ background: {surface}' in SRC
    assert 'QPushButton#workflowModeButton:checked:enabled {{ background: {accent}' in SRC
