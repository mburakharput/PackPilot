"""Guidance belongs to the stage surface, not a separate workflow engine."""
from pathlib import Path
import ast

ROOT = Path(__file__).resolve().parents[1]
CODE = (ROOT / 'src/ui/expert_stage_layout.py').read_text(encoding='utf-8')
CODE += '\n' + (ROOT / 'packpilot_core/ui/stage_chrome.py').read_text(encoding='utf-8')
TREE = ast.parse(CODE)


def test_all_eight_stages_have_distinct_guidance():
    assignment = next(n for n in TREE.body if isinstance(n, ast.Assign)
                      and any(isinstance(t, ast.Name) and t.id == 'STAGE_GUIDANCE'
                              for t in n.targets))
    guidance = ast.literal_eval(assignment.value)
    from navigation_structure import NAVIGATION_GROUPS
    stages = next(routes for group, _, routes in NAVIGATION_GROUPS if group == 'manual')
    assert len(stages) == 8
    assert set(guidance) == {route for route, _ in stages}
    assert len(set(guide[0] for guide in guidance.values())) == len(stages)
    assert all(len(guide) == 4 and all(guide) for guide in guidance.values())


def test_stage_instructions_are_placed_before_actions_and_shared_by_all():
    create = next(n for n in TREE.body if isinstance(n, ast.FunctionDef) and n.name == 'create_stage')
    body = ast.unparse(create)
    assert "areas_heading = QLabel('BU AŞAMANIN ALANLARI')" in body
    assert body.index("QLabel('KAYNAK KİMLİĞİ VE DURUM')") < body.index("QLabel('BU AŞAMANIN ALANLARI')") < body.index("QLabel('TEMEL İŞLEM')")
    assert "guidance=guidance" in body


def test_no_duplicate_source_selector_in_packaging_guidance():
    assert "'expert-package': (" in CODE
    section = CODE.split('STAGE_GUIDANCE =', 1)[1].split("'expert-package': (",1)[1].split("'expert-sign': (",1)[0]
    assert 'SHA-256 özetini, mimarisini ve makbuzlarını inceleyin' in section
    assert 'Kaynak seç' not in section


def test_signing_and_publishing_require_evidence_and_separate_approval():
    assert 'Yalnız doğrulanmış paketi imzalayın' in CODE
    assert 'ayrı açık nihai onayla' in CODE
    assert 'host.release_publish_button' in CODE
