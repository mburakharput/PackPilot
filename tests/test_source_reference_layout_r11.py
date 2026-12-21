"""Source-only, non-Qt contract tests for the agreed first-stage layout."""
from ui_contract_sources import read_ui_contract

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
LAYOUT = (ROOT / 'src/ui/expert_stage_layout.py').read_text(encoding='utf-8')
MAIN = read_ui_contract(Path(__file__).resolve().parents[1])
BUTTONS = (ROOT / 'src/ui/action_layout.py').read_text(encoding='utf-8')


def test_progress_and_chooser_are_not_resized_as_action_buttons():
    for name in ('expertStageProgressDot', 'expertStageCard', 'expertAdvancedToggle',
                 'workflowModeButton', 'journalRevealButton'):
        assert name in BUTTONS.split('excluded =', 1)[1].split('for button in', 1)[0]
    assert 'dot.setFixedSize(42, 42)' in LAYOUT
    assert 'dot.setSizePolicy(QSizePolicy.Fixed, QSizePolicy.Fixed)' in LAYOUT


def test_source_owns_just_three_input_rows_and_one_primary_action():
    for label in ('Katalog kaydı (isteğe bağlı)', 'Kaynak türü', 'Kaynak alanı'):
        assert f"QLabel('{label}')" in MAIN
    assert 'expert_source_layout = QGridLayout(expert_source)' in MAIN
    assert "buttons = [host.go]" in LAYOUT
    assert "host.go.setText('Kaynağı kontrol et')" in LAYOUT
    assert 'source_tools.addWidget(host.sync_button)' in LAYOUT
    assert 'source_layout.takeAt(0)' in LAYOUT


def test_source_has_separate_status_and_closed_advanced_tools():
    assert "content.addWidget(status_heading)" in LAYOUT
    assert "areas_heading = QLabel('BU AŞAMANIN ALANLARI')" in LAYOUT
    assert "if route == 'expert-source':" in LAYOUT
    assert "advanced_widget.hide()" in LAYOUT
    assert "toggle.setSizePolicy(QSizePolicy.Fixed, QSizePolicy.Fixed)" in LAYOUT
    assert "app_choice.setVisible(group != 'manual')" not in MAIN  # grouped source selector rule
    assert "self.category_choice.setVisible(group == 'manual' and route == 'expert-source' and self.source_mode == 'github')" in MAIN


def test_source_uses_same_real_engine_and_keeps_logs():
    assert 'self.go.clicked.connect(self._check_expert_source)' in MAIN
    assert 'self.expert_source_path.sourceDropped.connect(' in MAIN
    assert 'self.expert_source_repository.setReadOnly(True)' not in MAIN
    assert 'self.expert_source_repository.editingFinished.connect(self._accept_expert_repository)' in MAIN
    assert 'journal.setVisible(opened)' in MAIN  # r40 global journal visibility contract
    assert "self.journal_reveal = QPushButton('Günlüğü göster')" in MAIN
