"""Static guards for the user-approved first-stage layout; Qt acceptance is separate."""
from ui_contract_sources import read_ui_contract

from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
STAGE = (ROOT / 'src/ui/expert_stage_layout.py').read_text(encoding='utf-8')
MAIN = read_ui_contract(Path(__file__).resolve().parents[1])
ACTION = (ROOT / 'src/ui/action_layout.py').read_text(encoding='utf-8')


def test_progress_dots_use_numbers_not_icons_and_stage_heading_has_icon():
    assert "dot.setIcon(QIcon())" in STAGE
    assert "dot.setText(str(position))" in STAGE
    assert "stage_icon.setObjectName('expertStageHeadingIcon')" in STAGE
    assert "dot.setFixedSize(42, 42)" in STAGE


def test_status_has_title_and_smaller_detail():
    assert "source_title.setObjectName('expertSourceStatusTitle')" in STAGE
    assert "status.setObjectName('expertSourceStatusDetail'" in STAGE
    assert "QLabel#expertSourceStatusDetail {{ font-size: 11px" in MAIN


def test_source_buttons_share_height_and_unselected_is_neutral():
    assert 'self.expert_app_selection.setFixedHeight(44)' in MAIN
    assert 'self.expert_source_repository.setFixedHeight(44)' in MAIN
    assert 'self.expert_github_source_button.setFixedSize((source_mode_width - 8) // 2, 44)' in MAIN
    assert 'self.expert_local_source_button.setFixedSize((source_mode_width - 8) // 2, 44)' in MAIN
    assert 'QPushButton#workflowModeButton:!checked' in MAIN


def test_advanced_button_inline_and_four_collapsed_groups():
    assert "toggle.setObjectName('expertSourceAdvancedInline')" in STAGE
    assert "action_row.addWidget(toggle)" in STAGE
    assert "body.hide()" in STAGE
    for group in ('GitHub bağlantısı ve kaynak ayrıntıları', 'Kaynak alma ve doğrulama araçları',
                  'Değişiklik inceleme ve Pull Request', 'Bakım ve geçici dosyalar'):
        assert group in STAGE
    assert "'expertSourceAdvancedInline', 'expertSourceToolDisclosure'" in ACTION


def test_preserves_existing_source_handlers():
    assert "host.go.setText('Kaynağı kontrol et')" in STAGE
    assert "source_tools.addWidget(host.sync_button)" in STAGE
    assert "host.expert_action_pages['expert-source']" in STAGE
    assert "self.expert_source_path.sourceDropped.connect(self._accept_expert_local_source)" in MAIN
