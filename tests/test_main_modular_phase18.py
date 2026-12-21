"""Guards for precheck, profile and embedded tool extraction."""
import ast
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
GROUPS = {
    'src/ui/precheck_panel_actions.py': ('PrecheckPanelActionsMixin', {'_install_precheck_panel', '_set_precheck', '_refresh_prechecks'}),
    'src/packaging/expert_profile_actions.py': ('ExpertProfileActionsMixin', {'_expert_profile_context', '_on_profile_inspected', '_refresh_expert_profile'}),
    'src/ui/integrated_tool_pages.py': ('IntegratedToolPagesMixin', {'_install_integrated_tool_pages'}),
}

def test_extracted_methods_have_unique_owners():
    main = ast.parse((ROOT / 'main.py').read_text(encoding='utf-8'))
    window = next(c for c in main.body if isinstance(c, ast.ClassDef) and c.name == 'MainWindow')
    owned = {m.name for m in window.body if isinstance(m, ast.FunctionDef)}
    bases = {base.id for base in window.bases if isinstance(base, ast.Name)}
    for filename, (mixin, expected) in GROUPS.items():
        tree = ast.parse((ROOT / filename).read_text(encoding='utf-8'))
        klass = next(c for c in tree.body if isinstance(c, ast.ClassDef) and c.name == mixin)
        methods = {m.name for m in klass.body if isinstance(m, ast.FunctionDef)}
        assert expected <= methods
        assert expected.isdisjoint(owned)
        assert mixin in bases
        assert not any(n.module == 'main' for n in tree.body if isinstance(n, ast.ImportFrom))

def test_stale_result_and_source_version_guards_remain():
    profile = (ROOT / 'src/packaging/expert_profile_actions.py').read_text(encoding='utf-8')
    assert 'request_id != self._profile_inspection_id' in profile
    assert 'context != self._expert_profile_context()' in profile
    assert 'self._expert_source_detected_profile = dict(detected)' in profile
    assert 'start_source_inspection(' in profile

def test_embedded_pages_keep_selection_and_approval_callbacks():
    pages = (ROOT / 'src/ui/integrated_tool_pages.py').read_text(encoding='utf-8')
    assert 'tool.release_requested.connect(self._resume_release_from_windows_test)' in pages
    assert 'self._queue_dialog.embedded_release_callback = self._open_release_status_page' in pages
    assert 'tool.independent_profile_changed.connect(self._save_independent_test_profile)' in pages

def test_precheck_does_not_start_packaging_and_retains_refresh():
    precheck = (ROOT / 'src/ui/precheck_panel_actions.py').read_text(encoding='utf-8')
    assert 'refresh.clicked.connect(lambda: self._refresh_prechecks(force=True))' in precheck
    assert 'self._set_precheck(' in precheck
    assert 'self._launch(' not in precheck
