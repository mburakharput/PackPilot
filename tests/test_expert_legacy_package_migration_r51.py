"""r51: Legacy information form is retired in Expert Mode only.

These source-contract tests do not replace a live PySide6 smoke test.
"""
from ui_contract_sources import WINDOW_MIXINS
import ast
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
STAGES = (ROOT / 'src/ui/expert_stage_layout.py').read_text(encoding='utf-8')
MAIN = "\n".join(
    (ROOT / filename).read_text(encoding="utf-8-sig")
    for filename in ('main.py', *WINDOW_MIXINS, 'src/ui/main_workflow_actions.py')
)


def _method(name):
    tree = ast.parse(MAIN)
    return ast.unparse(next(node for node in ast.walk(tree)
                            if isinstance(node, ast.FunctionDef) and node.name == name))


def test_old_button_removed_and_source_not_duplicated():
    assert 'Paketleme bilgilerini aç' not in STAGES
    assert '_open_expert_package_format' not in STAGES + MAIN
    assert "buttons = [prepare]" in STAGES
    assert 'prepare.clicked.connect(host._start_expert_stage_package)' in STAGES
    assert 'self._expert_profile_context()' in _method('_start_expert_stage_package')
    assert 'self.expert_profile_inputs.items()' in _method('_start_expert_stage_package')


def test_project_configuration_and_build_preferences_own_old_fields():
    for code in ("host.expert_package_license = license_input",
                 "host.expert_build_windowed = windowed",
                 "host.expert_build_tools = tools"):
        assert code in STAGES
    assert "sections[0]['advanced'].addLayout(license_form)" in STAGES
    assert "sections[3]['advanced'].addWidget(windowed)" in STAGES
    assert "sections[3]['advanced'].addWidget(tools)" in STAGES


def test_output_fields_and_explicit_review_are_in_package_stage():
    for code in ("host.expert_package_output_folder = folder",
                 "section['package_format_choice'] = package_format",
                 "folder.setProperty('automaticOutputFolder', str(target))",
                 "buttons = [review, open_folder_btn, go_sign_btn]",
                 "section['field_layout'].addWidget(settings)"):
        assert code in STAGES
    launch = _method('_start_expert_stage_package')
    assert "QMessageBox.question(" in launch
    assert "QMessageBox.No" in launch
    assert "self._start_generic_package(" in launch
    assert launch.index('QMessageBox.question(') < launch.index('self._start_generic_package(')
    assert 'Kaynak testleri önceki Test Merkezi kanıtından doğrulanır' in MAIN


def test_automatic_mode_and_backend_security_not_removed():
    assert 'self._start_automatic_stages(release=False)' in _method('_automatic_build')
    automatic = _method('_automatic_source_ready')
    assert 'self.package_customization_prepare_automatic(version, target)' in automatic
    assert "self._run_expert_action('test')" in automatic
    assert 'self._start_expert_stage_package(automatic=True)' in _method('_continue_automatic_build')
    backend = _method('_start_generic_package')
    for contract in ('discover_candidates', 'packaging_contract', 'repository(',
                     'package_name(', 'self._launch(', '--authorized', '--package-format'):
        assert contract in backend
