from pathlib import Path


def test_windows_workflow_has_separate_local_and_actions_modes():
    source = (Path(__file__).resolve().parents[1] / "main.py").read_text(encoding="utf-8")
    assert "self.execution_mode = 'local'" in source
    assert "Yerel dosyadan derle" in source
    assert "GitHub Actions" in source
    assert "GitHub Actions akışı seçildi" in source
    assert "Yerel iş akışı seçildi" in source


def test_release_explains_explicit_approval_and_independent_evidence():
    source = (Path(__file__).resolve().parents[1] / "main.py").read_text(encoding="utf-8")
    assert "Son yayın ayrıca açık onay ve bağımsız Windows test kanıtı gerektirir." in source
