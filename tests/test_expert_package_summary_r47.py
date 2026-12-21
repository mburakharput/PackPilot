"""r47 packaging preview contracts: the packaging engine is still authoritative."""
from pathlib import Path
from expert_package_summary import package_context

ROOT = Path(__file__).resolve().parents[1]
STAGE = (ROOT / 'src/ui/expert_stage_layout.py').read_text(encoding='utf-8')


def test_package_preview_follows_detected_source_without_fake_evidence():
    preview = package_context({'name': 'Öğretmen Asistanı', 'version': '1.0.3',
                               'technology': 'Electron'}, package_format='setup')
    assert preview['Uygulama'] == 'Öğretmen Asistanı'
    assert preview['Paket sürümü'] == '1.0.3'
    assert preview['Teknoloji'] == 'Electron'
    assert 'Setup.exe' in preview['Çıktı biçimi']
    assert 'henüz doğrulanmadı' in preview['Paket kanıtı']


def test_unknown_and_untrusted_package_format_do_not_claim_success():
    preview = package_context({}, application='Test', package_format='bad-format')
    assert preview['Paket sürümü'] == 'Sürüm belirlenmedi'
    assert preview['Teknoloji'] == 'Kaynakta algılanmadı'
    assert 'Otomatik seçim' in preview['Çıktı biçimi']


def test_stage_keeps_existing_packaging_form_and_safe_selector():
    assert "'expert-package': ('Paket sürümü', 'Teknoloji', 'Paket kanıtı')" in STAGE
    assert 'package_format.currentIndexChanged.connect' in STAGE
    assert 'prepare.clicked.connect(host._start_expert_stage_package)' in STAGE
    assert 'package_format.currentIndexChanged.connect(lambda _index: refresh_context(host))' in STAGE
    assert "context_form_widget.setObjectName('expertStageContextForm')" in STAGE
    assert 'value.setFixedSize(520, 44)' in STAGE
