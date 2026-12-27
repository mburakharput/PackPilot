"""Keep source version separate from an explicitly entered package target."""
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2]
MAIN=(ROOT/'main.py').read_text(encoding='utf8')
BUILD=(ROOT/'src/ui/main_workflow_actions.py').read_text(encoding='utf8')
PAGE=(ROOT/'src/ui/main_page_builders.py').read_text(encoding='utf8')
PACKAGE=(ROOT/'src/ui/package_customization_panel.py').read_text(encoding='utf8')

def test_project_version_is_readonly_and_declared():
    assert "('version', 'Kaynak sürümü')" in PAGE
    assert "field.setReadOnly(key in ('technology', 'version'))" in PAGE
    from expert_profile_state import inspected_profile
    detected, values = inspected_profile({'name':'Source','version':'0.2.0'},
                                         ('app','computer','/src'),
                                         {'version':'0.3.0'},
                                         {'name':'Saved','version':'0.4.0'})
    assert values['version'] == detected['version'] == '0.2.0'
    assert values['name'] == 'Saved'

def test_new_source_target_prefills_from_source_and_stays_editable():
    assert "fresh_source = getattr(host, '_package_target_form_context', None) != context" in PACKAGE
    assert "elif fresh_source:\n            version.setText(source_version)" in PACKAGE
    assert "if key == 'version':" in PACKAGE
    assert "default=default or host.version.text()" not in PACKAGE

def test_build_uses_only_explicit_verified_target():
    assert "target_version = str(package_values.get('version') or '').strip()" in BUILD
    assert "version = field(target_version)" in BUILD
    assert "version = field(values['version'])" not in BUILD
    assert "verified[1] == package_values" in BUILD
    assert "host.expert_profile_inputs['version'].setText(values['version'])" not in PACKAGE
