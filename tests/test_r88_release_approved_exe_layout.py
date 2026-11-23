"""Read-only UI contract of the approved Release Center / EXE publishing layout."""
import ast
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = (ROOT / 'release_center_panel.py').read_text('utf-8')


def method(name):
    cls = next(n for n in ast.parse(SRC).body if isinstance(n, ast.ClassDef) and n.name == 'ReleaseCenterPanel')
    fun = next(n for n in cls.body if isinstance(n, ast.FunctionDef) and n.name == name)
    return ast.get_source_segment(SRC, fun)


def test_publishing_home_category_and_application_share_canonical_catalog():
    home = method('_make_home_tab')
    assert "self.home_category = QComboBox(panel)" in home
    assert "self.home_category.currentIndexChanged.connect(self._home_category_changed)" in home
    assert "self.home_application.currentIndexChanged.connect(self._home_application_changed)" in home
    assert "self.host.category_choice.currentIndexChanged.connect(self._sync_home_application)" in home
    selector = method('_sync_home_application')
    assert "profiles = dict(getattr(self.host, 'project_meta', {}))" in selector
    assert "if (meta.get('kind') == 'extension') != is_extension:" in selector
    assert "combo.addItem(app_icon, name, identity)" in selector
    assert "self.host.category_choice.setCurrentIndex(canonical_index)" in method('_home_category_changed')


def test_approved_exe_screen_preserves_existing_handlers_and_safety_gates():
    code = method('_make_new_tab')
    steps = next(node.value for node in ast.parse(SRC).body if isinstance(node, ast.Assign)
                 and any(isinstance(target, ast.Name) and target.id == 'PACKAGE_RELEASE_STEPS'
                         for target in node.targets))
    assert len(ast.literal_eval(steps)) == 8
    assert 'enumerate(PACKAGE_RELEASE_STEPS, 1)' in code
    for name in ('artifact_path', 'inspection', 'review_artifact_button',
                 'verify_artifact_button', 'artifact_step_label'):
        assert f'self.{name} =' in code
    for handler in ('_choose_artifact', '_inspect_artifact', '_verify_artifact_evidence'):
        assert f'connect(self.{handler})' in code
    assert 'self.verify_artifact_button.setEnabled(False)' in code
    assert 'self.existing_release_button' not in code
    assert "actions.addWidget(button, 0, column)" in code
    assert 'layout.addWidget(self.artifact_step_label)' in code


def test_compact_layout_and_light_dark_styles():
    assert 'def _reflow_home_selection(self):' in SRC
    assert 'def _reflow_artifact_actions(self):' in SRC
    assert 'columns = 1 if self.width() < 665 else 2' in SRC
    assert 'self._set_artifact_active_step(3)' in SRC
    css = (ROOT / 'theme_stylesheet.py').read_text('utf-8')
    for key in ('releaseArtifactStepsPanel', 'releaseArtifactStepDot',
                'releaseArtifactInspectionCard', 'releaseArtifactPrimaryButton',
                'releaseArtifactNotice'):
        assert key in css
    assert 'background: {surface}' in css
    assert 'color: {foreground}' in css
