"""R43: selectors live in Automatic Mode and Expert Source, not Home."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MAIN = "\n".join(
    (ROOT / filename).read_text(encoding="utf-8-sig")
    for filename in ('main.py', 'src/ui/main_page_builders.py', 'src/ui/main_window_chrome.py')
)
PAGES = (ROOT / 'src/ui/main_page_builders.py').read_text(encoding='utf-8')


def test_automatic_mode_has_category_and_application_selectors():
    automatic = PAGES.split('    def _build_automatic_home(self):', 1)[1].split('    def ', 1)[0]
    assert "self.automatic_category_choice = QComboBox()" in automatic
    assert "self.automatic_app_selection = QComboBox()" in automatic
    assert "self.automatic_app_selection.setModel(self.app_choice.model())" in automatic
    assert 'self.automatic_category_choice.currentIndexChanged.connect(self.category_choice.setCurrentIndex)' in automatic
    assert 'self.automatic_app_selection.currentIndexChanged.connect(self.app_choice.setCurrentIndex)' in automatic


def test_expert_source_retains_category_and_app_and_home_hides_global_selectors():
    assert "else 'Windows Uygulamaları')" in MAIN
    assert "self.config.get('default_start_category') == 'extensions'" in MAIN
    assert "self.category_choice.setObjectName('expertSourceCategoryChoice')" in PAGES
    assert "self.expert_app_selection.setModel(self.app_choice.model())" in PAGES
    nav = (ROOT / 'src/packaging/navigation_controller.py').read_text(encoding='utf-8').split('    def _mark_primary_navigation(self, key, *, route=None):', 1)[1].split('    def ', 1)[0]
    assert 'control.hide()' in nav
    assert "group == 'manual' and route == 'expert-source'" in nav
