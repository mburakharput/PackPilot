from pathlib import Path
SOURCE = (Path(__file__).resolve().parents[1] / "main.py").read_text(encoding="utf-8")

def test_source_actions_no_disclosure():
    assert "if stage_index == 1 and len(controls) == 2:" in SOURCE
    assert "if stage_index != 1 or len(controls) != 2:" in SOURCE
    assert "self._responsive_grids.append((source_actions_grid, list(controls)))" in SOURCE

def test_source_buttons_keep_actions():
    assert "self.sync_button.clicked.connect(self._sync)" in SOURCE
    assert "self.go.clicked.connect(self._start)" in SOURCE
