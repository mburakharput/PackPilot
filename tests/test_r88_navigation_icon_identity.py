"""Stable, readable navigation marks for the approved r88 sidebar."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_expert_uses_wrench_and_release_uses_outgoing_package():
    source = (ROOT / 'src/ui/navigation_icons.py').read_text(encoding='utf-8')
    assert "'manual': '<path d=\"M14 3a7 7 0 0 0-8 9" in source
    assert "'release-center': '<path d=\"m3 10 8 4 8-4" in source
    assert "#E6AD36' if selected" in source
    assert "button.setIcon(icon)" in source
    assert "action.setIcon(icon)" in source


def test_no_security_or_route_changes():
    from navigation_structure import NAVIGATION_GROUPS
    assert [key for key, _, _ in NAVIGATION_GROUPS] == [
        'home', 'automatic', 'manual', 'test-center', 'release-center', 'history', 'settings'
    ]


def test_test_center_is_independent_but_not_publish_permission():
    from navigation_structure import group_for
    assert group_for('tests-source') == 'test-center'
    assert group_for('publish-home') == 'release-center'
