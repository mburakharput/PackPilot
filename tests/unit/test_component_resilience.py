"""r236 selected-component UI safety and optional archive icon handling."""
from pathlib import Path
from zipfile import ZipFile
import pytest

from source_components import reconcile_component_choice


def test_reconcile_deduplicates_valid_paths_and_discards_stale_selection():
    paths, selected = reconcile_component_choice(
        ['apps/api', 'apps/api', '../escape', 'apps/ui', '/bad'], 'apps/api')
    assert paths == ['apps/api', 'apps/ui']
    assert selected == 'apps/api'
    assert reconcile_component_choice(['apps/ui'], 'apps/api') == (['apps/ui'], None)
    assert reconcile_component_choice(['apps/ui'], None) == (['apps/ui'], None)


def test_reconcile_malformed_data_does_not_create_components():
    assert reconcile_component_choice('apps/ui', 'apps/ui') == ([], None)
    assert reconcile_component_choice([None, 44, '', 'apps/../bad'], None) == ([], None)


def test_missing_optional_archive_icon_does_not_break_identity(tmp_path, monkeypatch):
    import source_intelligence
    from expert_project_profile import inspect_profile
    from source_intelligence import inspect_zip_component_identity as original

    path = tmp_path / 'demo.zip'
    with ZipFile(path, 'w') as archive:
        archive.writestr('apps/ui/package.json', '{"name":"UI Product","version":"2.1"}')
        archive.writestr('apps/api/package.json', '{"name":"API Product"}')

    def snapshot(source, component):
        result = original(source, component)
        result['icon_candidate'] = 'apps/ui/icon.png'
        return result

    monkeypatch.setattr(source_intelligence, 'inspect_zip_component_identity', snapshot)
    profile = inspect_profile(path, component='apps/ui', include_icon=True)
    assert profile['name'] == 'UI Product'
    assert profile['version'] == '2.1'
    assert profile['icon'] == ''
    assert '_icon_bytes' not in profile
    assert 'simgesi' in profile['_recipe_warning']


def test_duplicate_archive_member_is_rejected_before_any_optional_icon_read(tmp_path):
    from expert_project_profile import inspect_profile
    path = tmp_path / 'duplicates.zip'
    with ZipFile(path, 'w') as archive:
        archive.writestr('apps/ui/package.json', '{"name":"UI"}')
        archive.writestr('apps/api/package.json', '{"name":"API"}')
        archive.writestr('apps/ui/icon.png', b'a')
        with pytest.warns(UserWarning, match=r"Duplicate name: 'apps/ui/icon\.png'"):
            archive.writestr('apps/ui/icon.png', b'b')
    with pytest.raises(ValueError, match='aynı dosya yolu'):
        inspect_profile(path, component='apps/ui', include_icon=True)
