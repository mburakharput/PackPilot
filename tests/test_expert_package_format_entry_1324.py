"""The expert packaging stage reuses the existing inspected packaging form."""
from pathlib import Path
import ast

ROOT = Path(__file__).resolve().parents[1]
STAGES = (ROOT / 'src/ui/expert_stage_layout.py').read_text(encoding='utf-8')
MAIN = "\n".join(
    (ROOT / filename).read_text(encoding="utf-8-sig")
    for filename in ('main.py', 'src/packaging/generic_package_page.py', 'src/ui/main_workflow_actions.py',
                     'packpilot_core/ui/expert_source_mixin.py')
)


def test_stage_five_uses_existing_package_backend_without_legacy_form():
    tree = ast.parse(MAIN)
    method = next(node for node in ast.walk(tree) if isinstance(node, ast.FunctionDef)
                  and node.name == '_start_expert_stage_package')
    code = ast.unparse(method)
    assert 'self._start_generic_package(' in code
    assert '_open_generic_package(' not in code
    assert '_launch(' not in code
    assert 'QMessageBox.question(' in code
    assert 'QMessageBox.No' in code


def test_output_modes_live_in_stage_five_without_legacy_form_navigation():
    assert "package_format.setObjectName('expertPackageOutputFormat')" in STAGES
    for value in ('auto', 'setup', 'portable'):
        assert f"'{value}')" in STAGES
    assert 'package_format.currentIndexChanged.connect(lambda _index: refresh_context(host))' in STAGES
    assert 'prepare.clicked.connect(host._start_expert_stage_package)' in STAGES
    assert 'Paketleme bilgilerini aç' not in STAGES
    assert 'host._open_expert_package_format' not in STAGES
    # Automatic Mode may still use its separate managed form.
    assert "package_format.setObjectName('packageOutputFormat')" in MAIN


def test_source_detection_and_backend_security_remain_attached():
    for expected in ('preview_project_type', 'discover_candidates', 'preview_fields',
                     'inspect_preparation', 'packaging_contract',
                     "'--package-format', effective_format"):
        assert expected in MAIN
    assert 'self._launch(command,' in MAIN


def test_single_source_selector_accepts_file_folder_and_archives():
    assert "pick.setObjectName('packageSourcePick')" in MAIN
    assert "pick.setMenu(pick_menu)" in MAIN
    assert 'QFileDialog.getOpenFileName(' in MAIN
    assert 'QFileDialog.getExistingDirectory(' in MAIN
    assert '*.zip *.rar *.7z' in MAIN
    assert 'source.setAcceptDrops(True)' in MAIN
