"""Canonical profile only: no shadow GitHub resolver or icon selector."""
import github_repository_preview as github
from source_profile_pipeline import resolve_card_profile


def test_legacy_identity_and_icon_resolvers_removed():
    for name in ('_identity_from_files', '_component_icon_path',
                 '_component_icon_candidate', '_author', '_string'):
        assert not hasattr(github, name), name
    assert callable(resolve_card_profile)


def test_no_source_specific_profile_selection():
    paths = {'package.json'}
    read = lambda name: {'name': 'shared-app', 'version': '3.2.1'}
    assert resolve_card_profile(paths, read)['version'] == '3.2.1'
