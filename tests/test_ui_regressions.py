"""Prevent Windows page geometry, control reparenting and encoding regressions."""
from pathlib import Path

SOURCE = Path(__file__).resolve().parents[1].joinpath('main.py').read_text(encoding='utf-8')


def test_each_page_owns_scroll_area():
    stage = Path(__file__).resolve().parents[1].joinpath('expert_stage_layout.py').read_text(encoding='utf-8')
    assert 'host.stage_stack.addWidget(page)' in stage
    assert 'page._scroll = scroll' in stage
    assert 'scroll.setWidget(panel)' in stage
    assert 'self.stage_scroll.setWidget(self.stage_stack)' not in SOURCE

def test_signing_actions_have_single_parent_layout():
    for expression in ('signing_row.addWidget(register', 'signing_row.addWidget(generate',
                       'signing_row.addWidget(self.sign_button'):
        assert expression not in SOURCE
    assert '[register, generate, self.sign_button,' in SOURCE

def test_windows_python_output_is_utf8():
    assert "child_env['PYTHONIOENCODING'] = 'utf-8'" in SOURCE
    assert "child_env['PYTHONUTF8'] = '1'" in SOURCE
    assert "encoding='utf-8', errors='replace'" in SOURCE

def test_sidebar_labels_short_and_full_titles_preserved():
    stage = Path(__file__).resolve().parents[1].joinpath('expert_stage_layout.py').read_text(encoding='utf-8')
    assert "'expert-package', 'Paketleme Merkezi'" in stage
    assert 'self.current_stage_title.setText(self.stage_titles[index])' in SOURCE
