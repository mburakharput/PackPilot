"""r88: GUI tests must never change checked-in source evidence."""
from pathlib import Path
import hashlib
import pytest

from generic_job_evidence import recheck_inputs
from local_source_prepare import _file_manifest


@pytest.mark.parametrize("name", [
    "ui/test_gui_acceptance.py", "ui/test_ready_release_ui.py",
    "ui/test_local_draft_sources.py",
])
def test_gui_render_tests_write_only_to_temp_area(name):
    source = (Path(__file__).resolve().parents[1] / name).read_text(encoding="utf-8")
    assert "target = tmp_path / f'gui-" in source
    assert "Path(__file__).resolve().parents[2] / 'docs' / f'gui-" not in source


def test_screenshot_regeneration_outside_source_does_not_change_manifest(tmp_path):
    source = tmp_path / "project"
    source.mkdir()
    screenshot = source / "gui-1.3.19-1280.png"
    screenshot.write_bytes(b"historical screenshot")
    before, _ = _file_manifest(source)
    (tmp_path / "test-output.png").write_bytes(b"new test image")
    recheck_inputs({"source": source, "files": before, "technology": "node"})


def test_actual_screenshot_mutation_still_rejected(tmp_path):
    source = tmp_path / "project"
    (source / "docs").mkdir(parents=True)
    screenshot = source / "docs" / "gui-1.3.19-1280.png"
    screenshot.write_bytes(b"original")
    before, _ = _file_manifest(source)
    screenshot.write_bytes(b"modified")
    with pytest.raises(ValueError, match="gui-1.3.19-1280.png"):
        recheck_inputs({"source": source, "files": before, "technology": "node"})


def test_unexpected_screenshot_inside_source_still_rejected(tmp_path):
    source = tmp_path / "project"
    source.mkdir()
    before, _ = _file_manifest(source)
    (source / "new-output.png").write_bytes(b"unexpected")
    with pytest.raises(ValueError, match="beklenmeyen girdi"):
        recheck_inputs({"source": source, "files": before, "technology": "node"})
