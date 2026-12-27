"""Presentation-only contract for the approved compact Expert/Release sketch."""
from tests.helpers.paths import contract_anchor
from ui_contract_sources import read_release_sources
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def test_all_seven_expert_stage_captions_preserve_routes():
    source = (ROOT / 'src/ui/expert_stage_layout.py').read_text(encoding='utf-8')
    assert "compact_names = ('Kaynak', 'Proje', 'Paket ayarı', 'Test', 'Derleme'," in source
    assert "'Paketleme', 'İmza', 'Yayın')" in source
    assert "caption.setObjectName('expertStageProgressCaption')" in source
    assert "host._navigation_activate_route(r)" in source
    assert 'value.setFixedSize(520, 44)' in source
    assert 'caption.setFixedWidth(240)' in source


def test_release_chooser_and_hubs_share_visual_headings():
    source = read_release_sources(contract_anchor(__file__))
    for title in ('Yayın işlemini seçin', 'Yayınlar ve taslaklar', 'Uygulama ve depo yönetimi'):
        assert title in source
    # Verify each approved hub heading has its own styled, wrapping subtitle.
    # Other Release Center sections also legitimately use this shared style.
    import re
    for heading in ('Yayın işlemini seçin', 'Yayınlar ve taslaklar', 'Uygulama ve depo yönetimi'):
        pattern = (
            rf"heading = QLabel\('{re.escape(heading)}'\)"
            r"\s+heading\.setObjectName\('releaseChooserHeading'\)"
            r"\s+\w+\.addWidget\(heading\)"
            r"\s+subtitle = QLabel\([^\n]+\)"
            r"\s+subtitle\.setObjectName\('releaseChooserSubtitle'\)"
            r"\s+subtitle\.setWordWrap\(True\)"
        )
        assert re.search(pattern, source), f'Başlık/açıklama eşleşmesi eksik: {heading}'
    assert 'self._open_release_task(target)' in source
    assert 'self._normalize_release_forms()' in source


def test_dark_and_light_styles_use_theme_tokens():
    source = (ROOT / 'src/ui/theme_stylesheet.py').read_text(encoding='utf-8')
    for selector in ('expertStageProgressCaption', 'releaseChooserHeading', 'releaseChooserSubtitle'):
        assert selector in source
    assert 'color: {foreground}' in source
    assert 'color: {muted}' in source
