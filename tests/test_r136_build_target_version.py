"""Build page must not display the source version as the intended release."""
from pathlib import Path
from expert_build_summary import build_context

ROOT = Path(__file__).resolve().parents[1]
STAGES = (ROOT / 'src/ui/expert_stage_layout.py').read_text(encoding='utf-8')
MAIN = (ROOT / 'main.py').read_text(encoding='utf-8')

def test_build_summary_keeps_source_and_user_target_separate():
    view = build_context({'version':'0.4.0-rc1'}, source_version='0.4.0-rc1', target_version='1.0.0')
    assert view['Kaynak sürümü'] == '0.4.0-rc1'
    assert view['Hedef paket sürümü'] == '1.0.0'

def test_unverified_target_is_not_inferred_from_old_source_or_profile():
    view = build_context({'version':'0.4.0-rc1'}, source_version='0.4.0-rc1', target_version='')
    assert view['Hedef paket sürümü'] == 'Hedef sürüm doğrulanmadı'

def test_expert_page_uses_exact_verified_package_options_and_context():
    assert 'verified[0] == context and package_values == verified[1]' in STAGES
    assert "'expert-build': ('Kaynak sürümü', 'Hedef paket sürümü'" in STAGES
    assert 'source_version=source_version, target_version=target_version' in STAGES

def test_build_command_still_uses_explicit_package_target():
    actions = (ROOT / 'src/ui/main_workflow_actions.py').read_text(encoding='utf-8')
    assert "version = field(target_version)" in actions
    assert "target_version = str(package_values.get('version') or '').strip()" in actions
