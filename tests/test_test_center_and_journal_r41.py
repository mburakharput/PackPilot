"""r41 source-level contracts. Windows Qt geometry is verified separately."""
from ui_contract_sources import read_ui_contract

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
STAGES = (ROOT / "src/ui/expert_stage_layout.py").read_text(encoding="utf-8")
MAIN = read_ui_contract(Path(__file__).resolve().parents[1])
CATALOG = (ROOT / "src/packaging/expert_action_catalog.py").read_text(encoding="utf-8")

def test_test_center_matches_approved_compact_structure():
    assert "'expert-test': ('Test yöntemi', 'Test kapsamı', 'Test sonucu', 'Kanıt')" in STAGES
    assert 'value.setFixedSize(520, 44)' in STAGES
    assert 'context_form.setVerticalSpacing(12)' in STAGES
    assert 'toggle.setFixedSize(320, 44)' in STAGES
    assert 'button.setFixedSize(320, 44)' in STAGES

def test_real_managed_tests_are_primary_and_windows_evidence_is_advanced():
    assert "2: ('test',)," in STAGES
    assert "buttons[0].setText('Testleri çalıştır')" in STAGES
    assert "('Yerel Testleri Çalıştır', 'test')" in CATALOG
    assert "('Windows Test Merkezi', ('callback', 'windows-test-center'))" in CATALOG
    assert "self.recovery_panel.run(key)" in MAIN

def test_no_unearned_test_evidence():
    assert "TestState.MISSING: 'Henüz çalıştırılmadı'" in STAGES
    assert "else 'Test çıktısı ve çıkış kodu henüz yok'" in STAGES
    assert "if field == 'Test yöntemi':" in STAGES

def test_journal_controls_have_same_height():
    for name in ('journal_reveal', 'log_toggle', 'log_copy', 'log_clear', 'log_filter'):
        assert 'self.' + name + '.setFixedHeight(36)' in MAIN
    assert 'QPushButton#journalRevealButton' in MAIN
    assert "self.journal_reveal.setText('Günlüğü gizle' if opened else 'Günlüğü göster')" in MAIN
    assert "self._journal_open = self.config.get('journal_start_visible') is True" in MAIN
