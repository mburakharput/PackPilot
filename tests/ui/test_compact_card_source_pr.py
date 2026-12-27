"""r279: the compact 2x2 card and test-independent secure source PR."""
from tests.helpers.paths import contract_anchor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]

def read(name):
    return (ROOT / name).read_text(encoding='utf-8')

def test_card_is_two_by_two_in_horizontal_and_stacked_modes():
    from registered_card_breakpoints import card_layout_for_width
    assert card_layout_for_width(1450) == (True, 2)
    assert card_layout_for_width(950) == (True, 2)
    assert card_layout_for_width(750) == (False, 2)
    assert card_layout_for_width(440) == (False, 2)
    assert card_layout_for_width(400) == (False, 1)
    panel = read('src/ui/recovery_panel.py')
    assert 'project_actions.addWidget(cell, index // 2, index % 2)' in panel
    assert 'button.setFixedHeight(38)' not in panel or 'edit_button.setFixedHeight(38)' in panel
    for text in ('edit_button', 'self.repository_button', 'refresh_button', 'self.remove_project_button'):
        assert text + '.setFixedHeight(38)' in panel
    assert 'selected_layout.addWidget(self.clear_project_selection_button, 0, Qt.AlignTop | Qt.AlignRight)' in panel
    assert 'self.clear_project_selection_button.clicked.connect(self.clear_project_selection)' in panel
    assert "self.selected_project_title.setToolTip(project['display_name'])" in panel

def test_source_pr_is_independent_but_security_and_final_gates_remain():
    from ui_contract_sources import read_release_sources
    page = read_release_sources(contract_anchor(__file__))
    from ui_contract_sources import read_window_sources
    main = read_window_sources(contract_anchor(__file__))
    pr = read('src/github/local_github_pr.py')
    assert "self.host._local_to_github_pr(upload, source=source" in page
    assert 'Test Merkezi sonucu bu gönderimde doğrulanmaz' in page
    assert 'Test Merkezi sonucu bu gönderimde doğrulanmadı' in main
    assert "'--require-private'" in main
    assert "'--expected-preview'" in main
    assert "'--expected-repository'" in main
    # The source inventory is frozen into an immutable snapshot before safety
    # checks; assert the actual root-bound call used for preview and upload.
    assert pr.count('check_upload_safety(snapshot_files, root=snapshot)') >= 3
    assert 'verify_private_source_repository' in pr
    assert 'def require_windows_test' in read('src/release/common_release_final.py')
    assert 'def review(' in read('src/runner/windows_install_test_gate.py')
