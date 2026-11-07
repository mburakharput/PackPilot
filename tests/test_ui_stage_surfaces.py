from pathlib import Path


def test_stage_headings_do_not_inherit_dark_background_stripes():
    source = (Path(__file__).resolve().parents[1] / "main.py").read_text(encoding="utf-8")
    assert "QLabel {{ background: transparent; border: none; }}" in source
    assert "QCheckBox {{ background: transparent; border: none;" in source
    assert "self.current_stage_title.setObjectName('pageTitle')" in source
    assert "self.current_stage_hint.setObjectName('subtitle')" in source


def test_installation_explanations_have_separate_readable_styles():
    source = (Path(__file__).resolve().parents[1] / "main.py").read_text(encoding="utf-8")
    assert "self.install_path_hint.setObjectName('installPathHint')" in source
    assert "self.capability.setObjectName('buildCapabilityHint')" in source
    assert "QLabel#installPathHint" in source
    assert "QLabel#buildCapabilityHint" in source
