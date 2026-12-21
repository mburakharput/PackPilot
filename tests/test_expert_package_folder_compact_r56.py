"""Ensure the package folder helper is not stretched by the form layout."""
from pathlib import Path
STAGE = (Path(__file__).resolve().parents[1] / "src/ui/expert_stage_layout.py").read_text(encoding="utf-8")

def test_folder_helper_is_short_and_not_stretched():
    assert "browse = QPushButton('Seç…')" in STAGE
    assert "browse.setAccessibleName('Klasör seç')" in STAGE
    assert "browse.setFixedSize(88, 44)" in STAGE
    assert "browse.setSizePolicy(QSizePolicy.Fixed, QSizePolicy.Fixed)" in STAGE
    assert "output_widget.setFixedSize(520, 44)" in STAGE
    assert "output_row.addStretch(1)" not in STAGE
    assert "folder.setFixedSize(424, 44)" in STAGE
