"""Registered source information stays shared without becoming release evidence."""
from registered_project_sync import project_source, source_facts, project_display


def test_custom_github_repository_is_authoritative():
    project = {'id': 'gh-owner-demo', 'name': 'Demo', 'repository': 'owner/demo',
               'source_type': 'github', 'kind': 'windows', 'enabled': True}
    assert project_source(project) == ('github', 'owner/demo')


def test_local_registered_source_is_authoritative():
    project = {'repository': '/tmp/example', 'source_path': '/tmp/example',
               'source_type': 'local', 'enabled': True}
    assert project_source(project) == ('computer', '/tmp/example')


def test_disabled_and_unknown_projects_have_no_source():
    assert project_source({'source_type': 'github', 'repository': 'owner/repo', 'enabled': False}) == ('', '')
    assert project_source({'source_type': 'remote', 'repository': 'owner/repo'}) == ('', '')


def test_source_facts_are_display_only_and_bounded():
    captured = source_facts({'name': 'Native App', 'technology': 'Electron',
                             'version': '1.5.0', 'release_approved': True,
                             'publisher': 'Owner', 'entry': 'main.js'}, 'A' * 40)
    assert captured == {'name': 'Native App', 'technology': 'Electron',
                        'version': '1.5.0', 'publisher': 'Owner',
                        'entry': 'main.js', 'commit_sha': 'a' * 40}
    assert not source_facts({'name': 'x' * 501})


def test_display_keeps_registered_name_and_verified_evidence_separate():
    project = {'id': 'gh-owner-demo', 'name': 'My registered name',
               'repository': 'owner/demo', 'kind': 'windows',
               'source_facts': {'name': 'Original Name', 'technology': 'Python',
                                'version': '0.8.1', 'publisher': 'Example'}}
    display = project_display(project)
    assert display['name'] == 'My registered name'
    assert display['technology'] == 'Python'
    assert display['source_version'] == '0.8.1'
    assert 'release_verified' not in display


def test_main_and_expert_use_same_registry_source():
    from pathlib import Path
    root = Path(__file__).resolve().parents[1]
    expert = (root / 'src/packaging/expert_profile_actions.py').read_text(encoding='utf-8')
    main = (root / 'main.py').read_text(encoding='utf-8')
    assert 'project_source(registered)' in expert
    assert 'self.registered_projects[p[\'id\']] = p' in main
    assert 'self._sync_registered_project_facts(context, detected, icon_path)' in expert
    assert 'def _sync_registered_project_facts(self, context, detected, icon_bytes=None):' in expert


def test_release_selector_shows_saved_custom_source_without_authorizing_publication():
    from registered_project_sync import registered_repository
    meta = {'gh-owner-demo': {'source_type': 'github', 'repository': 'owner/demo'}}
    assert registered_repository('gh-owner-demo', meta, {}) == 'owner/demo'
    assert registered_repository('built-in', meta, {'built-in': 'known/source'}) == 'known/source'
    assert registered_repository('missing', meta, {}) == ''
