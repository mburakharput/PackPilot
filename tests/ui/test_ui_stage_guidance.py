from tests.helpers.paths import contract_anchor
from ui_contract_sources import read_window_sources
from pathlib import Path

SOURCE = read_window_sources(contract_anchor(__file__))
STAGES = (Path(__file__).resolve().parents[2] / 'src/ui/expert_stage_layout.py').read_text(encoding='utf-8')
STAGES += (Path(__file__).resolve().parents[2] / 'packpilot_core/ui/stage_chrome.py').read_text(encoding='utf8')


def test_each_stage_receives_a_guidance_hint():
    assert 'host.stage_hints.append(hint)' in STAGES
    assert 'self.current_stage_hint.setText(self.stage_hints[index])' in SOURCE


def test_initial_guidance_is_visible_without_navigation():
    assert 'self.current_stage_hint.setText(self.stage_hints[0])' in SOURCE


def test_release_and_signing_guidance_are_safe():
    assert 'Mevcut anahtarı koruyun' in STAGES
    assert 'son yayın ayrı açık onay ister' in STAGES
