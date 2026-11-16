from pathlib import Path

SOURCE = (Path(__file__).resolve().parents[1] / 'main.py').read_text(encoding='utf-8')
STAGES = (Path(__file__).resolve().parents[1] / 'expert_stage_layout.py').read_text(encoding='utf-8')


def test_each_stage_receives_a_guidance_hint():
    assert 'host.stage_hints.append(hint)' in STAGES
    assert 'self.current_stage_hint.setText(self.stage_hints[index])' in SOURCE


def test_initial_guidance_is_visible_without_navigation():
    assert 'self.current_stage_hint.setText(self.stage_hints[0])' in SOURCE


def test_release_and_signing_guidance_are_safe():
    assert 'Mevcut anahtarı koruyun' in STAGES
    assert 'son yayın ayrı açık onay ister' in STAGES
