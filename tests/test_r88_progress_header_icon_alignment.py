"""Keep progress edge alignment and matching section/sidebar icons."""
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
def source(name):
    return (ROOT / name).read_text(encoding="utf-8")
def test_progress_first_dot_does_not_have_inward_stretch():
    s = source("src/ui/expert_stage_layout.py")
    assert 'dots.addWidget(step, 0)' in s
    assert 'step_layout.addWidget(dot, 0, Qt.AlignHCenter)' in s
    assert 'dots.addWidget(line_slot, 1)' in s
def test_section_header_displays_matching_primary_menu_icon():
    main = source("src/ui/main_navigation_workspace.py")
    nav = source("src/packaging/navigation_controller.py")
    assert "self.section_heading_icon = QLabel()" in main
    assert "header_row.addWidget(self.section_heading_icon, 0, Qt.AlignVCenter)" in main
    assert "navigation_icon(group, dark=dark, selected=True)" in nav
    assert "self.section_heading_icon.setPixmap" in nav
def test_original_navigation_icons_and_routes_preserved():
    s = source("src/ui/navigation_icons.py")
    assert "'manual':" in s and "'release-center':" in s
    assert "'#E6AD36' if selected" in s
