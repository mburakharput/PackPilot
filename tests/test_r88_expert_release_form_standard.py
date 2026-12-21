"""Regression contract for the shared Expert/Release form geometry."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def source(name):
    return (ROOT / name).read_text(encoding='utf-8')


def test_shared_editor_form_preserves_approved_stage_dimensions():
    shared = source('src/ui/editor_form_standard.py')
    expert = source('src/ui/expert_stage_layout.py')
    assert 'EDITOR_HEIGHT = 44' in shared
    assert 'EXPERT_ROW_SPACING = 12' in shared
    assert 'setFixedSize(520, 44)' in expert
    assert 'setFixedWidth(240)' in expert
    assert 'normalize_editor_form(context_form, expert=True)' in expert
    assert 'normalize_editor_form(settings_form, expert=True)' in expert
    assert 'normalize_editor_form(license_form, expert=True)' in expert


def test_release_subpages_share_sizing_without_changing_publish_authority():
    release = source('src/ui/release_center_panel.py')
    assert 'RELEASE_ROW_SPACING = 8' in source('src/ui/editor_form_standard.py')
    assert 'self._normalize_release_forms()' in release
    assert 'for form in self.findChildren(QFormLayout):' in release
    assert 'normalize_editor_form(form)' in release
    assert "'publish': self.host._publish_release_job" in release


def test_word_wrapped_help_and_existing_fixed_dimensions_are_preserved():
    shared = source('src/ui/editor_form_standard.py')
    assert 'label.setWordWrap(True)' in shared
    assert 'widget.setMinimumHeight(EDITOR_HEIGHT)' in shared
    assert 'widget.setFixedHeight(EDITOR_HEIGHT)' not in shared
    assert 'widget.setMaximumWidth(' not in shared
