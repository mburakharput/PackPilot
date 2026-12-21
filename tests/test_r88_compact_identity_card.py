"""Regression: identity card remains compact while rich metadata stays accessible."""
from pathlib import Path
from rich_project_identity import compact_technical_summary, technical_summary, identity_card_facts, identity_card_source_summary

ROOT = Path(__file__).resolve().parents[1]


def test_only_complementary_fields_occupy_right_column():
    profile = dict(name='RunDows', version='0.9.32', technology='Python',
                   publisher='mburakharput', app_id='tr.rundows', icon='app.ico')
    compact = compact_technical_summary(profile, application='RunDows', repository='mburakharput/RunDows')
    assert compact.splitlines() == ['Güncelleme ID: tr.rundows', 'Kaynak deposu: mburakharput/RunDows']
    assert 'Yayıncı:' not in compact
    assert 'Teknoloji:' not in compact
    assert 'Sürüm:' not in compact
    assert len(technical_summary(profile).splitlines()) == 7


def test_compact_identity_retains_full_profile_as_tooltip():
    source = (ROOT / 'src/ui/expert_stage_layout.py').read_text(encoding='utf-8')
    assert 'technical.setMaximumWidth(320)' in source
    assert 'metadata.setText(identity_card_facts(' in source
    assert 'metadata.setToolTip(technical_summary(' in source
    assert 'identity_card_source_summary(source, context[1], category)' in source


def test_new_reference_card_shows_primary_facts_on_right_and_source_left():
    profile = dict(version='1.0.3', technology='Next.js + Electron',
                   update_id='tr.ogretmenasistani.desktop', publisher='mburakharput')
    lines = identity_card_facts(profile).splitlines()
    assert lines == ['Sürüm: 1.0.3', 'Teknoloji: Next.js + Electron',
                     'Güncelleme ID: tr.ogretmenasistani.desktop']
    summary = identity_card_source_summary('https://github.com/mbh/Ogretmen-Asistani',
                                           'github', 'Windows Uygulamaları')
    assert summary == 'Kaynak: mbh/Ogretmen-Asistani  |  Tür: GitHub  |  Katalog: Windows Uygulamaları'
    assert 'Yayıncı:' not in '\n'.join(lines)
    assert 'Kaynak deposu' in technical_summary(profile, repository='mbh/Ogretmen-Asistani')

def test_unverified_release_hint_is_explicitly_labeled():
    assert identity_card_facts({'_release_version': 'v1.2.5.5'}).splitlines()[0] == 'Sürüm: v1.2.5.5 (son GitHub yayını)'
