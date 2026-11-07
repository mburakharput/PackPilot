from pathlib import Path
SOURCE = (Path(__file__).resolve().parents[1] / 'main.py').read_text(encoding='utf-8')

def test_precheck_uses_four_visual_cards():
    assert "checks = (" in SOURCE
    assert "card = QFrame()" in SOURCE
    assert "card.setObjectName('precheckCard')" in SOURCE
    assert "self.precheck_badges[key] = badge" in SOURCE
    assert "self.precheck_labels[key] = detail" in SOURCE

def test_no_automatic_success_for_unverified_items():
    assert "'Kontrol gerekli'" in SOURCE
    assert "Hazır: " in SOURCE
    assert "Anahtar kayıtlı; içeriği henüz doğrulanmadı." in SOURCE

def test_compact_actions_and_variable_descriptions():
    assert "actions.addStretch(1)" in SOURCE
    assert "refresh.setMaximumWidth(190)" in SOURCE
    assert "settings.setMaximumWidth(220)" in SOURCE
    assert "detail.setWordWrap(True)" in SOURCE
