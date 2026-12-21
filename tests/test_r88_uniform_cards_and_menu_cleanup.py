"""Visual uniformity contracts; no publishing/security behavior changed."""
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]

def read(name): return (ROOT / name).read_text(encoding='utf-8')

def test_uniform_cards():
    source=read('src/ui/expert_chooser_card.py')
    assert 'self.setFixedHeight(80)' in source
    assert 'self.mark = ExpertStageMark(route, 36, dark=dark)' in source
    assert 'featured = False' in source

def test_release_grid_without_featured_first():
    source=read('src/ui/release_center_panel.py')
    assert 'featured=False' in source
    assert 'for index, card in enumerate(self.home_buttons):' in source
    assert 'for index, card in enumerate(cards):' in source
    assert "header.setObjectName('releaseTaskCompactHeader')" in source

def test_header_has_one_settings_entry():
    source=read('src/ui/main_navigation_workspace.py') + read('src/ui/main_window_chrome.py')
    assert "self.section_settings_button.hide()" in source
    assert "self.section_settings_button.hide()" in read("src/packaging/navigation_controller.py")
    assert "self.settings_button.clicked.connect(self._open_settings)" in source

def test_queue_columns_readable():
    source=read('src/ui/operation_queue_dialog.py')
    assert 'self.table.horizontalHeader().setStretchLastSection(True)' in source
    assert 'self.table.setMinimumHeight(160)' in source
    assert "button.setObjectName('queueResponsiveAction')" in source


def test_history_embedded_has_no_duplicate_navigation():
    source = read('src/ui/operation_queue_dialog.py')
    main = read('src/ui/integrated_tool_pages.py')
    assert 'def use_embedded_navigation(self):' in source
    assert 'self.history_button.hide()' in source
    assert 'self.release_status_button.hide()' in source
    assert 'tool.use_embedded_navigation()' in main
