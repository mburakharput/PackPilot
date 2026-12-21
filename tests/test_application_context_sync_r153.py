"""Guard application-specific repository routing and display-only cached source facts."""
from pathlib import Path

from registered_project_sync import cached_profile_on_inspection_error


ROOT = Path(__file__).resolve().parents[1]


def test_source_cache_is_display_only_and_never_supplies_verified_commit():
    project = {
        'id': 'gh-example', 'source_type': 'github', 'repository': 'owner/example',
        'source_facts': {'technology': 'Python', 'version': '1.2.3',
                         'commit_sha': 'a' * 40, 'publisher': 'Demo'},
    }
    initial = {'_inspection_error': 'GitHub erişimi başarısız', '_commit': ''}
    detected, used = cached_profile_on_inspection_error(
        project, 'github', 'owner/example', initial,
        ('technology', 'version', 'publisher'))
    assert used is True
    assert detected['technology'] == 'Python'
    assert detected['version'] == '1.2.3'
    assert detected['_inspection_error'] == initial['_inspection_error']
    assert detected['_commit'] == ''
    assert 'commit_sha' not in detected


def test_cache_never_crosses_application_source_or_mode():
    project = {
        'id': 'gh-example', 'source_type': 'github', 'repository': 'owner/one',
        'source_facts': {'technology': 'Python'},
    }
    incoming = {'_inspection_error': 'not available'}
    for mode, source in [('github', 'owner/two'), ('computer', 'owner/one')]:
        detected, used = cached_profile_on_inspection_error(
            project, mode, source, incoming, ('technology',))
        assert not used
        assert detected == incoming


def test_successful_inspection_does_not_use_old_cache():
    project = {
        'id': 'gh-example', 'source_type': 'github', 'repository': 'owner/one',
        'source_facts': {'technology': 'Old technology'},
    }
    detected, used = cached_profile_on_inspection_error(
        project, 'github', 'owner/one', {'technology': 'New technology'},
        ('technology',))
    assert not used
    assert detected['technology'] == 'New technology'


def test_selected_repository_action_does_not_route_to_general_task():
    source = (ROOT / 'src/ui/recovery_panel.py').read_text(encoding='utf-8')
    route = source.split('def open_repository_settings(self):', 1)[1].split(
        'def _sync_host_projects', 1)[0]
    assert 'self.selected()' in route
    assert 'save_project(self.registry' in route
    assert route.index("selected.get('source_type') == 'local'") < route.index('panel._open_release_task(2)')


def test_application_controls_use_short_refresh_label_and_two_column_grid():
    source = (ROOT / 'src/ui/recovery_panel.py').read_text(encoding='utf-8')
    assert "QPushButton('Kaynak bilgisini yenile')" in source
    assert "QPushButton('Kaynak bilgisi ve simgeyi yenile')" not in source
    assert 'card_layout_for_width(width)' in source
    from registered_card_breakpoints import card_layout_for_width
    assert card_layout_for_width(1000) == (True, 2)
    assert card_layout_for_width(600) == (False, 2)
    assert card_layout_for_width(350) == (False, 1)


def test_expert_inspection_remains_fail_closed_after_cache():
    source = (ROOT / 'src/packaging/expert_profile_actions.py').read_text(encoding='utf-8')
    assert 'cached_profile_on_inspection_error' in source
    assert 'self._expert_source_error = bool(inspection_error)' in source
    assert 'if inspection_error:' in source
    assert 'fresh_inspection_verified(' in source
    from source_inspection_gate import fresh_inspection_verified
    assert not fresh_inspection_verified(error='GitHub erişimi başarısız', component_required=False, source_mode='github', commit='')
    assert not fresh_inspection_verified(error='', component_required=True, source_mode='github', commit='a' * 40)
    assert not fresh_inspection_verified(error='', component_required=False, source_mode='github', commit='')
    assert fresh_inspection_verified(error='', component_required=False, source_mode='github', commit='a' * 40)
    assert 'self._expert_source_commit = detected.get' in source
