"""r52 source-level checks; live Windows Qt interaction still requires smoke tests."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
STAGE = (ROOT / 'src/ui/expert_stage_layout.py').read_text(encoding='utf-8')
MAIN = "\n".join(
    (ROOT / filename).read_text(encoding="utf-8-sig")
    for filename in ('main.py', 'src/ui/expert_stage_controls.py', 'src/ui/source_tool_controls.py')
)


def test_advanced_grouping_runs_after_precheck_installation():
    assert MAIN.index('self._install_precheck_panel()') < MAIN.index('organize_advanced_tools(self)')
    assert "def organize_advanced_tools(host):" in STAGE
    assert "if route not in ADVANCED_TOOL_GROUPS:" in STAGE
    assert "'expert-source'" not in STAGE.split('ADVANCED_TOOL_GROUPS =', 1)[1].split('def organize_advanced_tools', 1)[0]


def test_categories_are_stage_specific():
    for heading in ('Windows testleri ve sonuçlar', 'Derleme yöntemi',
                    'Paket ve kanıt inceleme', 'İmza anahtarı yönetimi',
                    'GitHub taslağı ve doğrulama', 'Nihai yayın · ayrı açık onay'):
        assert heading in STAGE
    assert "'finalPublicationApproval'" in STAGE
    assert "final_layout.addWidget(final)" in STAGE


def test_old_handlers_and_security_prompts_are_not_replaced():
    assert 'button.setParent(body)' in STAGE
    assert 'host._responsive_grids.append((grid, matched))' in STAGE
    assert 'self.release_publish_button.clicked.connect(self._publish_release_job)' in MAIN
    assert 'prepare.clicked.connect(host._start_expert_stage_package)' in STAGE
    assert 'self.sign_register_button = register' in MAIN
    assert 'self.generate_key_button = generate' in MAIN


def test_disclosures_initially_closed_and_no_automatic_actions():
    assert 'content.hide()' in STAGE
    assert 'trigger.toggled.connect(' in STAGE
    section = STAGE.split('def organize_advanced_tools(host):', 1)[1]
    assert '.click()' not in section
    assert 'setChecked(True)' not in section
