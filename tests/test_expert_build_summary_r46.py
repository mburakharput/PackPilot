"""Non-GUI contracts for the build-stage preview."""
from pathlib import Path
from expert_build_summary import build_context


def test_hints_are_displayed_without_executing_or_verifying_them():
    result = build_context({'name': 'Öğretmen Asistanı', 'version': '1.0.3',
                            'technology': 'Electron', 'entry': 'main.js',
                            'recipe': 'npm run dist'}, application='other')
    assert result['Uygulama'] == 'Öğretmen Asistanı'
    assert result['Giriş dosyası'] == 'main.js'
    assert result['Derleme tarifi'] == 'Özel tarif · npm run dist'
    assert 'kanıtı' in result['Derleme durumu']


def test_unknown_fields_remain_unknown():
    result = build_context({}, application='Example', version='2.0')
    assert result['Uygulama'] == 'Example'
    assert result['Proje sürümü'] == '2.0'
    assert result['Giriş dosyası'] == 'Kaynakta algılanmadı'
    assert result['Derleme tarifi'] == 'Kaynak incelendiğinde belirlenir'


def test_ui_keeps_existing_build_handler_and_navigation():
    content = (Path(__file__).resolve().parents[1] / 'src/ui/expert_stage_layout.py').read_text(encoding='utf-8')
    assert "3: ('build',)" in content
    assert "'expert-build': ('Kaynak sürümü', 'Hedef paket sürümü', 'Teknoloji', 'Giriş dosyası', 'Derleme tarifi', 'Derleme durumu')" in content
    assert 'host._navigation_activate_route(r)' in content
