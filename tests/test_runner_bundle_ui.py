from pathlib import Path


def test_runner_bundle_ui_is_read_only():
    code = (Path(__file__).resolve().parents[1] / "main.py").read_text(encoding="utf-8")
    method = code.split("    def _runner_bundle_verify(self):", 1)[1].split("    def _workflow_preflight", 1)[0]
    assert "QFileDialog.getOpenFileName" in method
    assert "QInputDialog.getText" in method
    assert "runner_bundle.py" in method
    assert "--sha256" in method
    assert "config.cmd" not in method
    assert "gh workflow run" not in method


def test_runner_bundle_button_tracks_busy_state():
    code = (Path(__file__).resolve().parents[1] / "main.py").read_text(encoding="utf-8")
    worker = (Path(__file__).resolve().parents[1] / "src/runner/worker_operation_start.py").read_text(encoding="utf-8")
    assert "'runner_bundle_button'" in code
    assert "self._set_operation_controls(False)" in worker
    assert "self._set_operation_controls(True)" in code
