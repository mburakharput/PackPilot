"""Behavioral checks for profile state extracted from MainWindow.

Qt is intentionally not imported here: the read-only source version and
package target separation must be valid before widget creation.
"""
from pathlib import Path
from expert_profile_state import inspected_profile, pending_profile


def test_pending_edits_never_rehydrate_stale_release_version():
    result = pending_profile({'name': 'User name', 'version': '9.9.9', 'publisher': 'Owner'})
    assert result['name'] == 'User name'
    assert result['publisher'] == 'Owner'
    assert result['version'] == ''


def test_source_version_wins_over_saved_target_and_user_edit():
    detected, values = inspected_profile(
        {'name':'Actual Source', 'version':'1.2.0', 'technology':'Python'},
        ('app','computer','/tmp/src'), {'version':'2.0.0'},
        {'name':'Saved Package', 'publisher':'Author', 'version':'3.0.0'})
    assert detected['version'] == values['version'] == '1.2.0'
    assert 'version' not in {'name': values['name'], 'publisher': values['publisher']}
    assert values['name'] == 'Saved Package'
    assert values['publisher'] == 'Author'


def test_explicit_name_and_publisher_edits_override_saved_identity():
    facts, values = inspected_profile(
        {'name':'Original Name','publisher':'Source Owner','technology':'Python'},
        ('app','github','owner/repo'),
        {'name':'Selected Name','publisher':'Chosen Owner','technology':'Fake'},
        {'name':'Stored Name','publisher':'Stored Owner'})
    assert facts['name'] == 'Original Name'
    assert values['name'] == 'Selected Name'
    assert values['publisher'] == 'Chosen Owner'
    assert values['technology'] == 'Python'


def test_rehydration_requires_string_and_nonempty():
    _, values = inspected_profile(
        {'name':'Source Name', 'publisher':'Source Publisher'},
        ('app','computer','/src'), {}, {'name':'  ', 'publisher': 55})
    assert values['name'] == 'Source Name'
    assert values['publisher'] == 'Source Publisher'


def test_missing_version_is_not_invented():
    detected, values = inspected_profile(
        {'name':'Unversioned'}, ('app','computer','/src'),
        {'version':'9.9.9'}, {'version':'8.8.8'})
    assert detected.get('version', '') == ''
    assert values['version'] == ''


def test_context_source_is_used_for_normalized_identity():
    detected, values = inspected_profile(
        {'name':'Test-App'}, ('test-app','github','owner/Test-App'), {}, {})
    assert detected['name']
    assert values['name'] == detected['name']


def test_main_uses_extracted_pure_functions_with_stale_result_gate():
    main = (Path(__file__).resolve().parents[1] / 'src/packaging/expert_profile_actions.py').read_text(encoding='utf8')
    callback = main.split('def _on_profile_inspected(',1)[1].split('def _refresh_expert_profile(',1)[0]
    assert 'request_id != self._profile_inspection_id' in callback
    assert 'context != self._expert_profile_context()' in callback
    assert 'detected, values = inspected_profile(' in callback
    assert 'self._expert_source_detected_profile = dict(detected)' in callback
    assert 'current = pending_profile(' in main
