"""Source tree housekeeping contracts, independent from Qt."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

def test_only_one_launcher_defines_python_entrypoint():
    canonical = (ROOT / 'PackPilot.bat').read_text(encoding='utf-8')
    alias = (ROOT / 'Baslat.bat').read_text(encoding='utf-8')
    assert 'py -3 main.py' in canonical
    assert 'call "%~dp0PackPilot.bat" %*' in alias
    assert 'py -3 main.py' not in alias

def test_test_outputs_are_ignored_by_git():
    lines = set((ROOT / '.gitignore').read_text(encoding='utf-8').splitlines())
    assert 'test-sonuclari/' in lines
    assert '*.stderr.log' in lines
    assert 'regresyon-*.xml' in lines

def test_source_packaging_keeps_required_entrypoints():
    text = (ROOT / 'src/packaging/packpilot_package.py').read_text(encoding='utf-8')
    assert "'PackPilot.bat'" in text
    assert "'build-windows.ps1'" in text
