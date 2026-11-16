"""Non-Qt contracts for source submission stepper and single-arrow back buttons."""
import ast
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def source(name):
    return (ROOT / name).read_text(encoding='utf-8')


def test_release_back_button_has_one_icon_and_no_embedded_arrow():
    code = source('release_center_panel.py')
    assert "back = QPushButton('Üst menüye dön')" in code
    assert "back.setIcon(navigation_icon('back'," in code
    assert "QPushButton('← Üst menüye dön')" not in code
    assert 'self._return_to_parent(page)' in code
    ast.parse(code)


def test_projects_back_button_has_one_icon_and_preserves_route():
    code = source('recovery_panel.py')
    assert "QPushButton('Uygulama ve depo yönetimine dön')" in code
    assert "self.projects_back_button.setIcon(navigation_icon('back'," in code
    assert "QPushButton('← Uygulama ve depo yönetimine dön')" not in code
    assert 'self.projects_back_button.clicked.connect(self._return_to_release_management)' in code
    ast.parse(code)


def test_source_submission_has_four_numbered_indicators():
    code = source('release_center_panel.py')
    method = code.split('    def _make_source_tab(self):', 1)[1].split('    def _set_source_active_step(', 1)[0]
    assert "enumerate(('Kaynak seç', 'Hedefi doğrula'," in method
    assert "'Değişiklikleri incele', 'Taslak PR'), 1)" in method
    assert "dot.setObjectName('releaseArtifactStepDot')" in method
    assert "dot.setFixedSize(32, 32)" in method
    assert "line.setObjectName('releaseArtifactStepConnector')" in method
    assert 'self.source_flow_dots.append(dot)' in method
    assert 'self._set_source_active_step(2)' in code
    assert 'self._set_source_active_step(4 if upload else 3)' in code
    assert 'self.host._local_to_github_pr(upload, source=source,' in code
    ast.parse(code)
