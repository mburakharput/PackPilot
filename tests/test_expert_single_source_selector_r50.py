"""r50: source selects the application; later stages inherit its identity."""
from ui_contract_sources import WINDOW_MIXINS
from pathlib import Path
import ast

ROOT = Path(__file__).resolve().parents[1]
STAGE = (ROOT / 'src/ui/expert_stage_layout.py').read_text(encoding='utf-8')
MAIN = "\n".join(
    (ROOT / filename).read_text(encoding="utf-8-sig")
    for filename in ('main.py', *WINDOW_MIXINS, 'src/ui/main_page_builders.py')
)

def test_only_source_stage_has_application_combo():
    ast.parse(STAGE)
    assert 'self.expert_app_selection = QComboBox()' in MAIN
    assert "self.expert_app_selection.setObjectName('expertSourceApplicationChoice')" in MAIN
    assert "'expert-source': 1" in MAIN
    assert 'QComboBox()' not in STAGE.split('def create_stage(', 1)[1].split('def finish_stages(', 1)[0]

def test_downstream_stages_do_not_duplicate_application_row():
    for route in ('expert-test', 'expert-build', 'expert-package', 'expert-sign', 'expert-release'):
        key = f"'{route}': ("
        row = STAGE.split('context_labels = {', 1)[1].split('}[route]', 1)[0]
        assert key in row
        assert "'Uygulama'," not in row.split(key, 1)[1].split('\n', 1)[0]
    assert "'expert-config':" not in row  # Configuration owns its own editable form.

def test_unselected_source_is_not_duplicated_as_select_control():
    assert "app = host.app_choice.currentText() if host.selected_application_id() else ''" in STAGE
    assert "else 'Kaynak seçilmedi'" in STAGE
    assert 'Kaynak Yönetimi aşamasında kaynak seçin.' in STAGE

def test_navigation_and_primary_handlers_untouched():
    for token in ('host._navigation_activate_route(r)', "3: ('build',)", "4: ('import-package',)", "5: ('sign',)"):
        assert token in STAGE
