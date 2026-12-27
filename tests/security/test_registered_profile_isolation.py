"""Saved application metadata must not inherit a namesake legacy packaging profile."""
import pytest
import common_build_adapter
from project_registry import save_project


@pytest.mark.parametrize('legacy_id', ['rundows', 'ogretmen-asistani', 'izrota'])
def test_registered_legacy_slug_has_technology_profile_not_hardcoded(tmp_path, monkeypatch, legacy_id):
    registry = tmp_path / 'projects.json'
    save_project(registry, {
        'id': legacy_id, 'name': 'My renamed project',
        'kind': 'windows', 'repository': 'owner/my-project',
    })
    (tmp_path / 'main.spec').write_text('# test', encoding='utf-8')
    (tmp_path / 'pyproject.toml').write_text('[project]\nname="demo"\n', encoding='utf-8')
    from project_registry import load as original_load
    monkeypatch.setattr('project_registry.load', lambda _: original_load(registry))
    # The obsolete legacy profile import no longer exists. Verify behavior, not a removed symbol.
    result = common_build_adapter.inspect(tmp_path, legacy_id)
    assert result['kind'] == 'windows'
    assert result['profile']['label'] == 'My renamed project'
    assert result['profile']['known_profile'] is False
    assert result['profile']['build_route_authorized'] is False
    assert result['profile']['release_enabled'] is False
    assert result['build_enabled'] is False
    assert result['generic_candidate_available'] is True


def test_registered_extension_kind_is_not_legacy_slug_kind(tmp_path, monkeypatch):
    registry = tmp_path / 'projects.json'
    save_project(registry, {'id': 'rundows', 'name': 'Extension',
                            'kind': 'extension', 'repository': 'owner/extension'})
    (tmp_path / 'manifest.json').write_text('{"manifest_version":3,"name":"Demo","version":"1.0.0"}', encoding='utf-8')
    from project_registry import load as original_load
    monkeypatch.setattr('project_registry.load', lambda _: original_load(registry))
    result = common_build_adapter.inspect(tmp_path, 'rundows')
    assert result['kind'] == 'extension'
    assert not result['build_enabled']
