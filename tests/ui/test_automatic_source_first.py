"""Automatic Mode's source-first UX and shared source inspection contracts."""
from tests.helpers.paths import contract_anchor
from ui_contract_sources import read_window_sources
from pathlib import Path
import ast

ROOT = Path(__file__).resolve().parents[2]
SOURCE = read_window_sources(contract_anchor(__file__))
TREE = ast.parse(SOURCE)


def test_prepare_publish_retries_selected_local_source_with_visible_version():
    from unittest.mock import Mock
    from release_workflow_actions import ReleaseWorkflowActionsMixin
    context = ('mediasist', 'computer', 'MediAsist.zip')
    host = Mock(thread=None, _expert_profile_key=context, _expert_source_error=False,
                _expert_source_pending=False)
    host._expert_profile_context.return_value = context
    host._automatic_stages = dict(context=context, phase='source', release=True, version='')
    host.automatic_version_input.text.return_value = '2026.10.29.1'
    ReleaseWorkflowActionsMixin._automatic_prepare_publish(host)
    assert host._automatic_stages['version'] == '2026.10.29.1'
    host._automatic_source_ready.assert_called_once_with(context)
    host._start_automatic_stages.assert_not_called()


def method_body(name):
    locations = [('packpilot_core/ui/automatic_mode_mixin.py', 'AutomaticModeMixin'),
                 ('packpilot_core/ui/expert_source_mixin.py', 'ExpertSourceMixin'),
                 ('main.py', 'MainWindow'), ('src/ui/main_page_builders.py', 'MainPageBuildersMixin'),
                 ('src/packaging/generic_package_page.py', 'GenericPackagePageMixin'),
                 ('src/runner/worker_event_handlers.py', 'WorkerEventHandlersMixin'),
                 ('src/packaging/expert_profile_actions.py', 'ExpertProfileActionsMixin'),
                 ('src/release/release_workflow_actions.py', 'ReleaseWorkflowActionsMixin')]
    for filename, owner in locations:
        source = (ROOT / filename).read_text(encoding='utf-8')
        tree = ast.parse(source)
        cls = next(n for n in tree.body if isinstance(n, ast.ClassDef) and n.name == owner)
        method = next((n for n in cls.body if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)) and n.name == name), None)
        if method is not None:
            return ast.get_source_segment(source, method)
    raise AssertionError(f'Method not found: {name}')


def test_source_precedes_catalog_and_catalog_only_shows_for_github():
    build = method_body('_build_automatic_home')
    assert build.index("QLabel('Kaynak seçimi')") < build.index("QLabel('Kategori')")
    assert 'github_details_layout.addLayout(automatic_selection)' in build
    assert 'github_details_layout.addWidget(automatic_identity_card)' in build
    assert 'layout.addWidget(self.automatic_github_details)' in build
    refresh = method_body('_refresh_automatic_home')
    assert 'self.automatic_github_details.setVisible(not local)' in refresh
    assert 'self.automatic_local_profile_card.setVisible(local_ready)' in refresh
    assert 'self.automatic_local_picker.setVisible(local)' in refresh


def test_local_source_uses_same_async_expert_profile_with_safe_display():
    build = method_body('_build_automatic_home')
    assert 'self.automatic_local_profile_values' in build
    for field in ('name', 'technology', 'version', 'publisher', 'entry',
                  'recipe', 'test_recipe', 'app_id', 'url', 'icon'):
        assert "('" + field + "'," in build
    assert 'Qt.PlainText' in build
    assert 'Qt.TextSelectableByMouse' in build
    assert 'self.automatic_source_path.sourcePickerRequested.connect(self._choose_unified_local_source)' in build
    refresh = method_body('_refresh_automatic_local_profile')
    assert 'self._expert_profile_context()' in refresh
    assert '_expert_profile_pending' not in refresh  # actual worker flag below
    assert '_expert_source_pending' in refresh
    assert "'_expert_profile_key'" in refresh
    assert "'_expert_source_detected_profile'" in refresh
    assert 'def inspect_profile(' not in refresh  # no synchronous file-system scan on GUI thread
    callback = method_body('_on_profile_inspected')
    assert 'self._refresh_automatic_home()' in callback


def test_manual_target_version_is_not_replaced_by_source_version_hint():
    hint = method_body('_request_local_version_hint')
    assert 'self.version.clear()' not in hint
    selected = method_body('_accept_automatic_local_source')
    assert 'target_version = self.version.text().strip()' in selected
    assert 'self.version.setText(target_version)' in selected
    generic = method_body('_open_generic_package')
    assert "if key == 'version' and automatic and self.version.text().strip():" in generic
    assert 'if automatic and source.text().strip():' in generic
    assert 'self._start_generic_package(' in generic


def test_uncatalogued_local_build_does_not_pretend_to_publish():
    refresh = method_body('_refresh_automatic_home')
    assert "release_card.setProperty('cardTitle', 'Paketi hazırla')" in refresh
    assert 'GitHub taslağı için uygulama/depo eşleşmesi gerekir' in refresh
    prepare = method_body('_automatic_prepare_publish')
    assert 'self._start_automatic_stages(release=True)' in prepare
    finished = method_body('_finished')
    assert "automatic['release'] and result == 0 and self_archive and verified_format == 'setup'" in finished
    assert "self._publish_release_job()" not in prepare
