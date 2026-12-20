from package_customization_rules import DEFAULTS, merged_preferences, validate_settings
from navigation_structure import NAVIGATION_GROUPS
import ast
from pathlib import Path


def test_new_stage_follows_project_configuration_without_changing_existing_handlers():
    tree = ast.parse((Path(__file__).resolve().parents[1] / 'packpilot_core/ui/stage_chrome.py').read_text(encoding='utf-8'))
    literal = next(node.value for node in tree.body if isinstance(node, ast.Assign) and any(isinstance(t, ast.Name) and t.id=='STAGES' for t in node.targets))
    stages = ast.literal_eval(literal)
    routes = [route for _, route, _, _ in stages]
    assert routes[:4] == ['expert-source', 'expert-config', 'expert-customize', 'expert-test']
    assert {stage[0] for stage in stages} == set(range(8))
    visible = dict((name, subs) for name, _, subs in NAVIGATION_GROUPS)['manual']
    assert [route for route, _ in visible] == routes


def test_profile_three_level_precedence_and_no_mutation():
    global_p = {'desktop_shortcut': 'no'}
    app_p = {'desktop_shortcut': 'yes', 'installation':'appdata'}
    run_p = {'desktop_shortcut':'recipe'}
    result=merged_preferences(global_p, app_p, run_p)
    assert result['desktop_shortcut'] == 'recipe'
    assert result['installation'] == 'appdata'
    assert global_p == {'desktop_shortcut': 'no'}
    assert app_p['desktop_shortcut']=='yes'


def test_customization_without_adapter_fails_closed():
    assert not validate_settings(DEFAULTS)
    assert validate_settings({'desktop_shortcut':'no'})
    assert validate_settings({'setup_name':'My-App-3.6.exe'})
    assert validate_settings({'installation':'appdata'})
    assert validate_settings('malformed')
