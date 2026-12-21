import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_version_suggestion_cli_runs_from_other_cwd_without_pythonpath(tmp_path):
    env = {k: v for k, v in os.environ.items() if k != 'PYTHONPATH'}
    result = subprocess.run([sys.executable, str(ROOT / 'src/publishing/version_suggestion_cli.py'), 'x', 'bogus'],
                            cwd=tmp_path, env=env, capture_output=True, text=True, timeout=30)
    assert result.returncode == 2
    assert 'ModuleNotFoundError' not in result.stderr


def test_gui_version_suggestion_no_longer_uses_inline_python():
    text = (ROOT / 'main.py').read_text('utf-8')
    assert 'version_suggestion_cli.py' in text
    assert 'from version_suggestion import suggest' not in text


def test_pyinstaller_recipe_freezes_json5_and_tomlkit():
    text = (ROOT / 'packpilot_core/adapters/python_builder.py').read_text('utf-8')
    assert "for module in ('json5', 'tomlkit')" in text
    assert "'--collect-submodules', module" in text
    reqs = (ROOT / 'requirements.txt').read_text('utf-8')
    assert 'json5>=0.9.25,<1' in reqs and 'tomlkit>=0.12,<1' in reqs


def test_frozen_smoke_probes_json5_and_tomlkit():
    text = (ROOT / 'main.py').read_text('utf-8')
    assert 'import json5' in text and 'import tomlkit' in text
