"""r361: automatic/expert catalog discovery without a blocking Qt worker."""
from tests.helpers.paths import contract_anchor
from ui_contract_sources import read_window_sources
import ast
from pathlib import Path

from catalog_refresh_policy import changed_project_ids, should_apply_discovery
from github_application_registry import sync_discovered
from project_registry import load, registry_path, save_project

ROOT = Path(__file__).resolve().parents[2]


def test_discovery_failure_or_shutdown_preserves_existing_projects():
    assert should_apply_discovery(error='')
    assert not should_apply_discovery(error='network failure')
    assert not should_apply_discovery(shutting_down=True)
    assert not should_apply_discovery(error='timeout', shutting_down=True)
    assert not changed_project_ids(['one', 'two'], ['two', 'one'])
    assert changed_project_ids(['one'], ['one', 'two'])


def test_private_owned_projects_autoregister_without_losing_explicit_public(tmp_path):
    path = registry_path(tmp_path, installed=False)
    path.parent.mkdir(parents=True)
    save_project(path, {'id':'manual-public', 'name':'Public Application', 'repository':'sample/PublicApp',
                        'source_type':'github','kind':'windows', 'enabled':True, 'added_manually':True})
    discovery = [{'repository':'sample/Kapcatch','name':'Kapcatch','private':True,'owned':True},
                 {'repository':'sample/PublicApp','name':'PublicApp','private':False,'owned':True},
                 {'repository':'other/Shared','name':'Shared','private':True,'owned':False}]
    added = sync_discovered(path, discovery)
    assert len(added) == 1 and added[0]['repository'] == 'sample/Kapcatch'
    registered = load(path)
    assert {p['repository'] for p in registered} == {'sample/Kapcatch','sample/PublicApp'}
    assert sync_discovered(path, discovery) == []
    assert len(load(path)) == 2


def test_discovery_does_not_schedule_qthread_or_scan_in_gui_constructor():
    source = read_window_sources(contract_anchor(__file__))
    tree = ast.parse(source)
    window = next(n for n in tree.body if isinstance(n, ast.ClassDef) and n.name == 'JournalProgressMixin')
    start = next(n for n in window.body if isinstance(n, ast.FunctionDef) and n.name == '_start_catalog_discovery')
    finish = next(n for n in window.body if isinstance(n, ast.FunctionDef) and n.name == '_catalog_discovery_finished')
    assert 'daemon=True' in ast.get_source_segment(source, start)
    assert 'QThread' not in ast.get_source_segment(source, start)
    assert 'sync_discovered' in ast.get_source_segment(source, finish)
    assert 'self.recovery_panel._sync_host_projects()' in ast.get_source_segment(source, finish)
    assert 'self._inspection_shutting_down.is_set()' in ast.get_source_segment(source, finish)
    assert 'QTimer.singleShot(0, self, self._start_catalog_discovery)' in source


def test_shared_selectors_use_one_canonical_qt_model():
    source = (ROOT / 'src/ui/main_page_builders.py').read_text('utf-8')
    assert 'self.automatic_app_selection.setModel(self.app_choice.model())' in source
    assert 'self.expert_app_selection.setModel(self.app_choice.model())' in source
