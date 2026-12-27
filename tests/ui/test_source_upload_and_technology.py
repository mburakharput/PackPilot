"""r218: safe source syncing and correct technology versus build-tool identity."""
from tests.helpers.paths import contract_anchor
from ui_contract_sources import read_release_sources
from pathlib import Path
import pytest

import expert_project_profile as expert
import github_repository_preview as remote
import expert_recipe_preview as recipes
import github_source_sync as sync
from local_github_pr import _reject_linked_path


def test_github_powershell_recipe_does_not_replace_electron_technology(monkeypatch):
    def preview(_source):
        return {'name': 'Demo', 'technology': 'Next.js + Electron',
                'recipe': 'installer/build.ps1',
                '_discovered_build_plan': 'PackPilot Setup · installer/build.ps1'}
    monkeypatch.setattr(remote, 'preview_repository', preview)
    data = expert.inspect_profile('owner/demo', mode='github')
    assert data['technology'] == 'Next.js + Electron'
    assert data['_discovered_build_plan'].startswith('PackPilot Setup')
    assert data['recipe'] == 'installer/build.ps1'


def test_local_powershell_recipe_does_not_replace_electron_technology(tmp_path, monkeypatch):
    import package_form_metadata as metadata
    monkeypatch.setattr(metadata, 'preview_fields', lambda _: {
        'name': 'Demo', 'technology': 'Next.js + Electron',
        'engine': 'Next.js + Electron', 'version': '1.0.0'})
    monkeypatch.setattr(recipes, 'preview', lambda _: {
        'build': 'PackPilot Setup · installer/build.ps1', 'tests': ''})
    result = expert.inspect_profile(str(tmp_path))
    assert result['technology'] == 'Next.js + Electron'
    assert result['_discovered_build_plan'].startswith('PackPilot Setup')
    assert result['recipe'] == 'installer/build.ps1'


def test_sync_protected_existing_files_are_retained_even_if_source_has_different_content(tmp_path):
    src, repo = tmp_path / 'src', tmp_path / 'repo'
    (src / '.github' / 'workflows').mkdir(parents=True)
    (repo / '.github' / 'workflows').mkdir(parents=True)
    (src / '.gitignore').write_text('old ignore')
    (repo / '.gitignore').write_text('new ignore')
    (src / '.github/workflows/ci.yml').write_text('replacement')
    (repo / '.github/workflows/ci.yml').write_text('original')
    (src / 'main.py').write_text('new')
    (repo / 'stale.py').write_text('old')
    plan = sync.plan(src, repo, ['.gitignore', '.github/workflows/ci.yml', 'stale.py'],
                     reject_link=_reject_linked_path)
    assert plan == {'added': ['main.py'], 'modified': [], 'deleted': ['stale.py'],
                    'protected': ['.github/workflows/ci.yml', '.gitignore']}
    assert (repo / 'stale.py').exists(), 'Preview cannot remove remote files'


def test_source_upload_ui_has_single_picker_and_drop(tmp_path):
    code = read_release_sources(contract_anchor(__file__))
    assert 'self.source_folder = AutomaticSourceDropField()' in code
    assert 'sourceDropped.connect(self._accept_source_upload_path)' in code
    assert 'sourcePickerRequested.connect(self._choose_source_upload_path)' in code
    assert "self.source_folder_choose_button = QPushButton('Dosya seç…')" in code
    assert 'QFileDialog.DontUseNativeDialog' in code
    assert "folder_button = QPushButton('Bu klasörü seç')" in code
    assert "source_mode='folder' if folder else 'zip-files'" in code


def test_sync_allows_tracked_file_to_folder_change_only_when_old_file_will_be_deleted(tmp_path):
    src, repo = tmp_path/'src', tmp_path/'repo'
    (src/'engine').mkdir(parents=True)
    (src/'engine'/'main.py').write_text('new')
    repo.mkdir()
    (repo/'engine').write_text('old tracked file')
    plan = sync.plan(src, repo, ['engine'], reject_link=_reject_linked_path)
    assert plan['added'] == ['engine/main.py']
    assert plan['deleted'] == ['engine']


def test_sync_allows_folder_to_file_only_if_all_children_tracked_and_deletable(tmp_path):
    src, repo = tmp_path/'src', tmp_path/'repo'
    src.mkdir()
    (src/'engine').write_text('new file')
    (repo/'engine').mkdir(parents=True)
    (repo/'engine'/'old.py').write_text('tracked')
    plan = sync.plan(src, repo, ['engine/old.py'], reject_link=_reject_linked_path)
    assert plan['added'] == ['engine']
    assert plan['deleted'] == ['engine/old.py']
    (repo/'engine'/'untracked.log').write_text('local')
    with pytest.raises(ValueError, match='çakışması'):
        sync.plan(src, repo, ['engine/old.py'], reject_link=_reject_linked_path)
