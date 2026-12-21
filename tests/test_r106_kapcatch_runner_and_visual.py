"""Regression: Kapcatch recipe env forwarding and compact status paint contract."""
from pathlib import Path
from types import SimpleNamespace
import subprocess

import generic_exe
import profile_test_cli


def test_planned_recipe_uses_exactly_one_isolated_env(tmp_path, monkeypatch):
    observed = []
    def execute(_app, _source, _version, **kwargs):
        kwargs['runner'](['python', '-m', 'pytest'], cwd=str(tmp_path), check=False,
                         capture_output=True, text=True, encoding='utf-8',
                         errors='replace', env={'TEST_ONLY': 'yes'})
        return {'mode': 'pytest', 'command_count': 1}
    def owned(command, **kwargs):
        observed.append(kwargs)
        return subprocess.CompletedProcess(command, 0, '', '')
    monkeypatch.setattr(profile_test_cli, 'execute', execute)
    monkeypatch.setattr('process_tree.run_owned_command_streaming', owned)
    monkeypatch.setattr('process_tree.run_owned_command', owned)
    assert generic_exe.planned_project_checks(tmp_path, {
        'PILOTAGE_CONTROL_FILE': 'parent', 'PILOTAGE_CONTROL_TOKEN': 'secret',
        'PYTHONUTF8': '1'}) is True
    assert len(observed) == 1
    assert observed[0]['env']['TEST_ONLY'] == 'yes'
    assert observed[0]['env']['PYTHONUTF8'] == '1'
    assert 'PILOTAGE_CONTROL_FILE' not in observed[0]['env']
    assert 'PILOTAGE_CONTROL_TOKEN' not in observed[0]['env']


def test_managed_recipe_uses_exactly_one_isolated_env(tmp_path, monkeypatch):
    import test_recipes
    observed = []
    def execute(_app, _source, _version, **kwargs):
        kwargs['runner'](['python', '-m', 'pytest'], cwd=str(tmp_path), check=False,
                         env={'TEST_ONLY': 'yes'})
        return {'mode': 'pytest', 'command_count': 1, 'fingerprints': {}}
    def owned(command, **kwargs):
        observed.append(kwargs)
        return subprocess.CompletedProcess(command, 0, '', '')
    monkeypatch.setattr(test_recipes, 'describe', lambda *a: {'commands': [['python']], 'fingerprints': {}})
    monkeypatch.setattr(profile_test_cli, 'execute', execute)
    monkeypatch.setattr('process_tree.run_owned_command_streaming', owned)
    monkeypatch.setattr('process_tree.run_owned_command', owned)
    args = SimpleNamespace()
    generic_exe._managed_prebuild_tests(args, tmp_path, {'PILOTAGE_CONTROL_TOKEN': 'secret'}, {})
    assert len(observed) == 1
    assert observed[0]['env']['TEST_ONLY'] == 'yes'
    assert 'PILOTAGE_CONTROL_TOKEN' not in observed[0]['env']
    assert args.project_test_plan[0]['command_count'] == 1


def test_crisp_stage_check_and_footer_hover_contract():
    root = Path(__file__).resolve().parents[1]
    stage = (root / 'src/ui/stage_status_label.py').read_text(encoding='utf-8')
    theme = (root / 'src/ui/theme_stylesheet.py').read_text(encoding='utf-8')
    assert 'check = QPainterPath()' in stage
    assert 'painter.drawPath(check)' in stage
    assert 'glyph_pen.setCapStyle(Qt.RoundCap)' in stage
    assert 'title_font.setPixelSize(13)' in stage
    assert 'QRectF(icon_x - 8, center_y - 8, 16, 16)' in stage
    assert 'QPushButton#sidebarUpdateButton:hover:enabled {{ background: {hover}; border-color: {accent}; }}' in theme
    assert 'QPushButton#sidebarUpdateButton:pressed:enabled {{ background: {button_press}; }}' in theme
