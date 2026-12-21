"""Signing button priority and compact folder helper, checked without Qt runtime."""
from ui_contract_sources import WINDOW_MIXINS
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
STAGE = (ROOT / 'src/ui/expert_stage_layout.py').read_text(encoding='utf-8')
MAIN = "\n".join(
    (ROOT / filename).read_text(encoding="utf-8-sig")
    for filename in ('main.py', *WINDOW_MIXINS, 'src/publishing/release_workflow_actions.py', 'src/ui/source_tool_controls.py')
)


def test_primary_sign_is_managed_operation_and_key_management_secondary():
    assert "5: ('sign',)" in STAGE
    assert "buttons[0].setText('Son derlemeyi imzala')" in STAGE
    assert "QPushButton('Önceki derlemeyi seç')" in STAGE
    assert "QPushButton('Dış paketi imzala')" in STAGE
    assert "buttons.insert(0, host.sign_register_button)" not in STAGE
    assert "section['advanced'].addWidget(host.sign_register_button)" in STAGE
    assert "('İmza anahtarı yönetimi', ('sign_register_button'," in STAGE
    assert "self.sign_register_button = register" in MAIN
    assert "button.clicked.connect(lambda checked=False, key=action: self.recovery_panel.run(key))" in MAIN


def test_signing_explains_blocking_conditions_and_keeps_evidence_gate():
    assert "button.setEnabled(signing_available)" in STAGE
    assert "signing_note.setText('İmza anahtarı kayıtlı değil." in STAGE
    assert "signing_note.setText('Önceki derlemeyi seç veya Dış paketi imzala" in STAGE
    assert "'İmzalama için kaynak, test ve derleme kanıtları gerekli'" in MAIN
    assert "def _sign_managed_candidate(self):" in MAIN


def test_folder_browse_is_compact_and_fits_reference_form_width():
    assert "folder.setFixedSize(424, 44)" in STAGE
    assert "output_widget.setFixedSize(520, 44)" in STAGE
    assert "browse.setFixedSize(88, 44)" in STAGE
    assert "browse.clicked.connect(" in STAGE
    assert "prepare.clicked.connect(host._start_expert_stage_package)" in STAGE
