"""The approved expert source layout must preserve authority and presentation boundaries."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
STAGES = (ROOT / 'src/ui/expert_stage_layout.py').read_text(encoding='utf-8')
STAGES += (ROOT / 'packpilot_core/ui/stage_chrome.py').read_text(encoding='utf-8')
STYLES = (ROOT / 'src/ui/theme_stylesheet.py').read_text(encoding='utf-8')
IDENTITY = (ROOT / 'src/packaging/rich_project_identity.py').read_text(encoding='utf-8')


def test_consistent_dropdown_chevron_for_application_picker():
    assert 'QComboBox#expertSourceApplicationChoice::down-arrow' in STYLES
    assert 'width: 13px; height: 9px;' in STYLES
    assert 'width: 21px; height: 15px' not in STYLES


def test_all_seven_advanced_disclosures_are_single_column():
    assert 'single_column=True' in STAGES
    assert "def disclosure_title(title, expanded=False):" in STAGES
    assert "button.setText(disclosure_title(heading, checked))" in STAGES


def test_progress_connectors_and_evidence_colors():
    assert 'expertStageProgressConnector' in STAGES
    assert 'completedStageDot' in STAGES
    assert 'completedStageDot="true"' in STYLES
    assert 'Merely visiting a page is not proof' in STAGES


def test_source_next_requires_selected_valid_context():
    assert 'stage_evidence = expert_evidence(host)' in STAGES
    assert "stage_evidence.get(section['route'], False)" in STAGES
    assert 'and host.thread is None' in STAGES
    assert 'next_button.setEnabled(ready)' in STAGES


def test_compact_source_card_has_real_metadata_not_hardcoded_project():
    assert 'expertSourceReadyBadge' in STAGES
    assert 'expertSourceTechnicalMetadata' in STAGES
    assert "discovered.get('technology')" in STAGES
    # Stage renders the shared source-derived identity rather than reading
    # update_id directly. Guard the actual data path and fallback behavior.
    assert 'visible_profile = dict(source_discovered)' in STAGES
    assert 'metadata.setText(identity_card_facts(' in STAGES
    assert "profile.get('update_id') or profile.get('app_id')" in IDENTITY
    from rich_project_identity import identity_card_facts
    assert 'Güncelleme ID: tr.example.primary' in identity_card_facts({
        'update_id': 'tr.example.primary', 'app_id': 'tr.example.fallback'})
    assert 'Güncelleme ID: tr.example.fallback' in identity_card_facts({
        'app_id': 'tr.example.fallback'})
    assert 'Güncelleme ID: Henüz belirlenmedi' in identity_card_facts({})
    assert 'Öğretmen Asistanı' not in STAGES
