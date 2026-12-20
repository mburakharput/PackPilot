"""Keep build/test tools separate without disabling production security checks."""
from pathlib import Path

from local_source_prepare import _file_manifest

ROOT = Path(__file__).resolve().parents[1]


def test_runtime_requirements_exclude_test_and_build_frameworks():
    runtime = (ROOT / 'requirements.txt').read_text(encoding='utf-8').lower()
    build = (ROOT / 'requirements-build.txt').read_text(encoding='utf-8').lower()
    test = (ROOT / 'requirements-test.txt').read_text(encoding='utf-8').lower()
    assert 'pytest' not in runtime and 'pyinstaller' not in runtime
    assert 'pefile' in runtime  # Used for runtime PE / metadata validation.
    assert '-r requirements.txt' in build and 'pyinstaller' in build
    assert '-r requirements-build.txt' in test
    assert 'pytest' in test and 'pytest-qt' in test


def test_generated_test_reports_are_not_packaging_source(tmp_path):
    (tmp_path / 'main.py').write_text('print(1)', encoding='utf-8')
    (tmp_path / 'pytest-r88.log').write_text('temporary', encoding='utf-8')
    (tmp_path / 'pytest-r88.xml').write_text('<testsuite/>', encoding='utf-8')
    (tmp_path / '.validation').mkdir()
    (tmp_path / '.validation' / 'tests.xml').write_text('temporary', encoding='utf-8')
    (tmp_path / '.venv').mkdir()
    (tmp_path / '.venv' / 'pytest.py').write_text('temporary', encoding='utf-8')
    files, _ = _file_manifest(tmp_path)
    assert set(files) == {'main.py'}


def test_self_build_excludes_pytest_but_not_runtime_pe_validation():
    source = (ROOT / 'packpilot_core/adapters/python_builder.py').read_text(encoding='utf-8')
    assert "if is_pilotage:" in source
    assert "('--exclude-module', module)" not in source  # constructed as separate args
    assert "command += ['--exclude-module', module]" in source
    assert "('pytest', '_pytest', 'pytestqt')" in source
