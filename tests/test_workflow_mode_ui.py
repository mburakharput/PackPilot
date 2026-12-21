from pathlib import Path


def test_workflow_mode_switch_is_embedded_near_sidebar():
    source = "\n".join((Path(__file__).resolve().parents[1] / name).read_text(encoding="utf-8")
                       for name in ("main.py", "src/ui/main_navigation_workspace.py"))
    assert "self.mode_switch = QFrame()" in source
    assert "sidebar_header_layout.addWidget(self.mode_switch)" in source
    assert "self._set_execution_mode('local')" in source
    assert "self._set_execution_mode('actions')" in source


def test_actions_mode_hides_local_stage_and_local_mode_hides_runner_stage():
    source = "\n".join((Path(__file__).resolve().parents[1] / name).read_text(encoding="utf-8")
                       for name in ("main.py", "src/ui/main_navigation_workspace.py"))
    assert "def _workflow_stage_labels" in source
    labels = (Path(__file__).resolve().parents[1] / "src/publishing/workflow_label_rules.py").read_text(encoding="utf-8")
    assert "'GitHub Actions / Runner'" in labels
    assert "'Yerel EXE / Setup derleme ve test'" in labels
    assert "button.setVisible(False)" in source
