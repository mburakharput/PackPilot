"""Source contracts: branded identifiers and compact version badges."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def code(name):
    return (ROOT / name).read_text(encoding='utf-8')


def test_category_filters_have_recognizable_platform_markers():
    panel = code('src/ui/recovery_panel.py')
    assert "'windows': 'windows-logo'" in panel
    assert "'extension': 'extension-puzzle'" in panel
    assert "kind_mark = 'extension-puzzle' if project.get('kind') == 'extension' else 'windows-logo'" in panel
    shapes = code('src/ui/visual_identity.py')
    assert "'windows-logo':" in shapes
    assert "'extension-puzzle':" in shapes
    assert "'fingerprint':" in shapes


def test_selected_card_shows_true_github_and_fingerprint_marks():
    panel = code('src/ui/recovery_panel.py')
    assert "self.selected_project_technology = fact_row('fingerprint')" in panel
    assert "self.selected_project_repository = fact_row('github')" in panel
    identity = code('src/ui/visual_identity.py')
    assert "if name == 'github':" in identity
    assert "github-light.png" in identity and "github-dark.png" in identity
    assert (ROOT / 'assets/github-light.png').is_file()
    assert (ROOT / 'assets/github-dark.png').is_file()


def test_version_badge_is_small_green_and_refreshed():
    panel = code('src/ui/recovery_panel.py')
    style = code('src/ui/theme_stylesheet.py')
    assert "version_label.setProperty('hasVersion', bool(version))" in panel
    assert "version_label.setProperty('hasVersion', bool(new_version))" in panel
    assert "version_label.setSizePolicy(QSizePolicy.Fixed, QSizePolicy.Fixed)" in panel
    assert "version_layout.addWidget(version_label, 0, Qt.AlignLeft | Qt.AlignVCenter)" in panel
    assert 'QLabel#registeredApplicationVersion[hasVersion="true"]' in style
    # r282: outline-first emerald badge, rather than the old solid green fill.
    assert 'background-color: rgba(42, 170, 111, 0.10)' in style
    assert 'border: 1px solid #3bb987' in style
    assert 'border-radius: 11px' in style
