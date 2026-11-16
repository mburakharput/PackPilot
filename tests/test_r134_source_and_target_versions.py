"""Keep source version separate from an explicitly entered package target."""
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
MAIN=(ROOT/'main.py').read_text(encoding='utf8')
PACKAGE=(ROOT/'package_customization_panel.py').read_text(encoding='utf8')

def test_project_version_is_readonly_and_declared():
    assert "('version', 'Kaynak sürümü')" in MAIN
    assert "field.setReadOnly(key in ('technology', 'version'))" in MAIN
    assert "values['version'] = detected.get('version', '')" in MAIN
    assert "for identity_key in ('name', 'publisher')" in MAIN

def test_new_source_target_is_blank_not_rehydrated():
    assert "fresh_source = getattr(host, '_package_target_form_context', None) != context" in PACKAGE
    assert "elif fresh_source:\n            version.clear()" in PACKAGE
    assert "if key == 'version':" in PACKAGE
    assert "default=default or host.version.text()" not in PACKAGE

def test_build_uses_only_explicit_verified_target():
    assert "target_version = str(package_values.get('version') or '').strip()" in MAIN
    assert "version = field(target_version)" in MAIN
    assert "version = field(values['version'])" not in MAIN
    assert "verified[1] == package_values" in MAIN
    assert "host.expert_profile_inputs['version'].setText(values['version'])" not in PACKAGE
