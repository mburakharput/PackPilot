from ui_contract_sources import WINDOW_MIXINS
from pathlib import Path

SOURCE = "\n".join(
    (Path(__file__).resolve().parents[1] / filename).read_text(encoding="utf-8-sig")
    for filename in ('main.py', *WINDOW_MIXINS, 'src/ui/main_page_builders.py', 'src/ui/main_window_chrome.py')
)


def test_category_and_app_share_one_compact_row():
    assert 'top = QHBoxLayout()' in SOURCE
    assert 'expert_source_layout.addWidget(self.category_choice, 1, 1)' in SOURCE
    assert 'expert_source_layout.addWidget(app_choice_frame, 2, 1)' in SOURCE
    assert 'top.addWidget(self.theme,' not in SOURCE


def test_appearance_toggle_is_next_to_settings():
    assert 'heading_row.addWidget(self.settings_button)' in SOURCE
    assert 'heading_row.addWidget(self.theme_toggle)' in SOURCE
    assert "self.theme_toggle.clicked.connect(self._toggle_theme)" in SOURCE
    assert "self.theme.setCurrentIndex(1 - self.theme.currentIndex())" in SOURCE
    assert 'self.theme_toggle.setToolTip' in SOURCE


def test_long_application_names_do_not_control_minimum_window_width():
    assert 'QComboBox.AdjustToMinimumContentsLengthWithIcon' in SOURCE
    assert 'combo.setMinimumWidth(0)' in SOURCE
    assert 'combo.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)' in SOURCE
