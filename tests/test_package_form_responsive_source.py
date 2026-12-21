"""Static guardrails for environments without desktop Qt packages."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_form_not_artificially_capped_on_wide_windows():
    source = (ROOT / 'src/ui/package_form_layout.py').read_text(encoding='utf-8')
    assert 'panel.setMaximumWidth(1120)' not in source
    assert 'info.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Preferred)' in source
    assert 'info.setWordWrap(True)' in source


def test_icon_uses_high_resolution_path_for_both_files_and_zip():
    source = (ROOT / 'src/ui/package_form_layout.py').read_text(encoding='utf-8')
    assert 'best_ico_png(image_bytes, 96)' in source
    assert 'decode_icon_bytes(resolved.read_bytes(), resolved.suffix.lower())' in source
    assert 'decode_icon_bytes(image_bytes, member.suffix.lower())' in source


def test_technology_help_does_not_repeat_itself():
    from package_form_display import technology_description
    explanation = technology_description('Next.js + Electron')
    assert explanation.count('Next.js') == 1
    assert explanation.count('Electron') == 1
