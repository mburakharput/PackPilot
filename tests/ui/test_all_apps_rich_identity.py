"""Rich Expert Mode source identity must be consistent for every registered app."""
from pathlib import Path
from rich_project_identity import normalize_preview, readable_repository_name, technical_summary


def test_known_app_slug_display_is_human_readable_and_native_name_survives(monkeypatch):
    # A canonical name comes from the registered application, not an empty global catalog.
    monkeypatch.setattr('rich_project_identity.registered_name',
                        lambda app: 'Öğretmen Asistanı' if app == 'ogretmen-asistani' else '')
    p = normalize_preview({'name': 'Ogretmen-Asistani', 'version': '1.0.3',
                           'technology': 'Next.js + Electron', 'app_id': 'tr.app'},
                          'ogretmen-asistani', 'github', 'mburakharput/Ogretmen-Asistani')
    assert p['name'] == 'Öğretmen Asistanı'
    assert p['_native_name'] == 'Ogretmen-Asistani'
    assert p['version'] == '1.0.3'
    assert p['app_id'] == 'tr.app'


def test_manifest_product_name_not_overwritten():
    p = normalize_preview({'name':'Studio Pro'}, 'video-rip-studio', 'github',
                          'mburakharput/Video-Rip-Studio')
    assert p['name'] == 'Studio Pro'
    ext = normalize_preview({'name': 'e-Okul+'}, '', 'local',
                            'C:/Users/MBH/Desktop/e-okul-plus-3.1.2.zip')
    assert ext['name'] == 'e-Okul+'
    assert readable_repository_name('e-Okul+') == 'e-Okul+'


def test_unknown_metadata_has_explicit_not_detected_fields():
    text = technical_summary({'name': 'RunDows'}, application='RunDows',
                             repository='mburakharput/RunDows')
    for label in ('Uygulama:', 'Sürüm:', 'Teknoloji:', 'Yayıncı:',
                  'Güncelleme ID:', 'Simge:', 'Kaynak deposu:'):
        assert label in text
    assert 'Henüz belirlenmedi' in text
    assert 'mburakharput/RunDows' in text


def test_unknown_repository_name_readable_without_changing_address():
    assert readable_repository_name('owner/My-Really_Cool-App') == 'My Really Cool App'


def test_existing_expert_inspection_keeps_user_edits_and_native_name():
    main = "\n".join(
        (Path(__file__).resolve().parents[2] / filename).read_text(encoding="utf-8-sig")
        for filename in ('main.py', 'src/packaging/expert_profile_actions.py')
    )
    from expert_profile_state import inspected_profile
    facts, values = inspected_profile({'name':'Demo'},
                                      ('demo','computer','/src'),
                                      {'name':'User Name'}, {})
    assert facts['name'] == 'Demo'
    assert values['name'] == 'User Name'
    assert "self._expert_native_name = detected.get('_native_name', '')" in main


def test_shared_card_uses_rich_technical_fields_on_all_stages():
    source = (Path(__file__).resolve().parents[2] / 'src/ui/expert_stage_layout.py').read_text('utf-8')
    assert "for section in host._expert_stage_sections.values():" in source
    assert 'technical_summary(' in source
    assert "repository = source if context[1] == 'github' else ''" in source
