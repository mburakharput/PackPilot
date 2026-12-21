"""Regression: global button presenter must not resize compact helpers."""
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]


def test_global_standardizer_excludes_compact_helpers():
    source = (ROOT / 'src/ui/action_layout.py').read_text(encoding='utf-8')
    for name in ('expertPackageChooseOutputFolder', 'dashboardHeaderRefresh', 'dashboardHeaderSettings'):
        assert repr(name) in source
    assert "if button.objectName() in excluded or button.property('skipButtonStandardization'):" in source


def test_header_controls_have_unique_identity_and_fixed_size():
    main = "\n".join(
        (ROOT / filename).read_text(encoding="utf-8-sig")
        for filename in ('main.py', 'src/ui/main_navigation_workspace.py')
    )
    identity = (ROOT / 'src/ui/visual_identity.py').read_text(encoding='utf-8')
    for name in ('dashboardHeaderRefresh', 'dashboardHeaderSettings'):
        assert f"setObjectName('{name}')" in main
        assert name in identity
    assert 'self.section_refresh_button.setFixedSize(44, 44)' in main
    assert 'self.section_settings_button.setFixedSize(44, 44)' in main


def test_package_folder_row_exactly_fits_form_field():
    source = (ROOT / 'src/ui/expert_stage_layout.py').read_text(encoding='utf-8')
    for statement in ('folder.setFixedSize(424, 44)', 'browse.setFixedSize(88, 44)',
                      'output_row.setSpacing(8)', 'output_widget.setFixedSize(520, 44)'):
        assert statement in source
