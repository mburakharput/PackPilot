"""Generic safe -r requirements include support, with fail-closed validation."""
from pathlib import Path
import pytest
from project_test_environment import declared_requirements


def test_recursive_local_requirements_included_and_fingerprinted(tmp_path):
    (tmp_path / 'requirements.txt').write_text('PySide6>=6.7,<7\n')
    (tmp_path / 'requirements-build.txt').write_text('-r requirements.txt\nPyInstaller>=6,<7\n')
    (tmp_path / 'requirements-test.txt').write_text('-r requirements-build.txt\npytest>=8,<10\n')
    packages, inputs = declared_requirements(tmp_path)
    assert packages == ['PySide6>=6.7,<7', 'PyInstaller>=6,<7', 'pytest>=8,<10']
    assert set(inputs) == {'requirements.txt', 'requirements-build.txt', 'requirements-test.txt'}


def test_include_changes_input_fingerprint(tmp_path):
    (tmp_path / 'requirements-test.txt').write_text('-r requirements-build.txt\n')
    child = tmp_path / 'requirements-build.txt'
    child.write_text('pytest==8.0.0\n')
    _, before = declared_requirements(tmp_path)
    child.write_text('pytest==9.0.0\n')
    _, after = declared_requirements(tmp_path)
    assert before['requirements-build.txt'] != after['requirements-build.txt']


@pytest.mark.parametrize('bad', [
    '-r ../outside.txt', '-r /tmp/evil.txt', '-r C:\\evil.txt',
    '--requirement requirements-build.txt', '-c constraints.txt',
    '--index-url https://example.com', '-e .',
    '-r https://example.com/p.txt', '-r a/../../bad.txt',
])
def test_unsafe_directive_rejected(tmp_path, bad):
    (tmp_path / 'requirements-test.txt').write_text(bad + '\n')
    with pytest.raises(ValueError, match='güvenli olmayan|güvenli değil'):
        declared_requirements(tmp_path)


def test_include_cycle_rejected(tmp_path):
    (tmp_path / 'requirements-test.txt').write_text('-r requirements-build.txt\n')
    (tmp_path / 'requirements-build.txt').write_text('-r requirements-test.txt\n')
    with pytest.raises(ValueError, match='döngü'):
        declared_requirements(tmp_path)


def test_missing_include_rejected(tmp_path):
    (tmp_path / 'requirements-test.txt').write_text('-r missing.txt\n')
    with pytest.raises(ValueError, match='güvenli değil'):
        declared_requirements(tmp_path)


def test_symlink_include_rejected(tmp_path):
    other = tmp_path / 'outside.txt'
    other.write_text('pytest==9.0.0\n')
    link = tmp_path / 'alias.txt'
    try:
        link.symlink_to(other)
    except OSError:
        pytest.skip('symlink unavailable')
    (tmp_path / 'requirements-test.txt').write_text('-r alias.txt\n')
    with pytest.raises(ValueError, match='güvenli değil'):
        declared_requirements(tmp_path)
