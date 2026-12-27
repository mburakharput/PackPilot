from expert_project_profile import context_key, inspect_profile, merge_edits


def test_context_is_isolated_by_app_mode_and_source():
    a = context_key('app-a', 'computer', '/tmp/a')
    assert a != context_key('app-b', 'computer', '/tmp/a')
    assert a != context_key('app-a', 'github', '/tmp/a')
    assert a != context_key('app-a', 'computer', '/tmp/b')


def test_missing_source_never_invents_metadata():
    assert not any(inspect_profile('').values())


def test_user_corrections_are_kept_without_changing_technology():
    original = {'technology': 'Python', 'version': '1.2.0', 'publisher': 'Builder'}
    result = merge_edits(original, {'version': '1.3.0', 'publisher': 'Owner',
                                    'technology': 'Unverified override'})
    assert result['technology'] == 'Python'
    assert result['version'] == '1.3.0'
    assert result['publisher'] == 'Owner'


def test_reads_project_version_and_publisher_without_running_code(tmp_path):
    (tmp_path / 'pilotage-package.json').write_text(
        '{"display_name":"Demo","owner":"Example","version":"2.1.0"}', encoding='utf-8')
    (tmp_path / 'main.py').write_text('raise RuntimeError("must not execute")', encoding='utf-8')
    data = inspect_profile(str(tmp_path))
    assert data['name'] == 'Demo'
    assert data['publisher'] == 'Example'
