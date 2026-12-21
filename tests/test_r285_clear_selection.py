"""The selected-card dismiss button must stay a large-enough ×, never a package."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

def test_dismiss_button_has_no_auto_icon_and_has_adequate_size():
    panel = (ROOT / 'src/ui/recovery_panel.py').read_text('utf-8')
    assert 'from PySide6.QtGui import QIcon' in panel
    assert "self.clear_project_selection_button.setFixedSize(34, 34)" in panel
    assert "self.clear_project_selection_button.setIcon(QIcon())" in panel
    assert "self.clear_project_selection_button.setIconSize(QSize(0, 0))" in panel
    assert "self.clear_project_selection_button.clicked.connect(self.clear_project_selection)" in panel

def test_theme_refresh_keeps_only_the_cross():
    code = (ROOT / 'src/ui/visual_identity.py').read_text('utf-8')
    assert "if button.objectName() == 'registeredClearSelectionButton':" in code
    assert "button.setText('×')" in code
    assert "button.setIcon(QIcon())" in code
    assert "button.setIconSize(QSize(0, 0))" in code
    assert code.index("if button.objectName() == 'registeredClearSelectionButton':") < code.index("if button.objectName() == 'registeredApplicationFilter':")

def test_compact_pill_style_is_centered():
    style = (ROOT / 'src/ui/theme_stylesheet.py').read_text('utf-8')
    assert 'QPushButton#registeredClearSelectionButton' in style
    assert 'border-radius: 9px' in style
    assert 'text-align: center' in style
