"""r421: pytest collection, not filenames, defines isolated execution scope."""
import json
import pytest
from pathlib import Path
from profile_test_cli import execute


def project(root):
    (root / 'tests').mkdir()
    (root / 'requirements.txt').write_text('PySide6==6.12.0\n', encoding='utf-8')
    (root / 'tests' / '_cases.py').write_text('VALUE = 7\n', encoding='utf-8')
    (root / 'tests' / 'test_a.py').write_text(
        'from _cases import VALUE\ndef test_a(): assert VALUE == 7\n', encoding='utf-8')
    (root / 'tests' / 'test_b.py').write_text('def test_b(): assert True\n', encoding='utf-8')
    (root / 'tests' / 'test_helper_only.py').write_text(
        'from _cases import VALUE\nassert VALUE == 7\n', encoding='utf-8')


def test_zero_collected_file_is_excluded_not_marked_passed(tmp_path):
    project(tmp_path)
    events = []
    result = execute('generic-project', tmp_path, '', source_analysis=False,
                     emit=events.append, windows=False)
    assert result['command_count'] == 2
    assert result['declared_file_count'] == 3
    assert any('Yardımcı/test içermeyen dosyalar' in line for line in events)
    assert not any('Aktif test dosyası: tests/test_helper_only.py' in line for line in events)
    assert any('Aktif test dosyası: tests/test_a.py' in line for line in events)
    assert any('Aktif test dosyası: tests/test_b.py' in line for line in events)
    coverage = [json.loads(line.split('=', 1)[1]) for line in events
                if line.startswith('TEST_COLLECTION_COVERAGE=')][0]
    assert coverage['items'] == 2 and coverage['test_files'] == 2


def test_collection_error_blocks_all_test_commands(tmp_path):
    project(tmp_path)
    (tmp_path / 'tests' / 'test_b.py').write_text('import absent_dependency_xyz\n', encoding='utf-8')
    events = []
    with pytest.raises(RuntimeError, match='keşfi başarısız'):
        execute('generic-project', tmp_path, '', source_analysis=False,
                emit=events.append, windows=False)
    assert not any('Aktif test dosyası:' in line for line in events)


def test_no_collected_tests_cannot_pass(tmp_path):
    project(tmp_path)
    for name in ('test_a.py', 'test_b.py'):
        (tmp_path / 'tests' / name).write_text('VALUE = 1\n', encoding='utf-8')
    with pytest.raises(RuntimeError, match='keşfi başarısız'):
        execute('generic-project', tmp_path, '', source_analysis=False,
                emit=lambda line: None, windows=False)


@pytest.fixture(autouse=True)
def installed_collection_interpreter(monkeypatch):
    # These fixtures exercise real pytest process isolation, not pip installation.
    # Use the current test interpreter for the generated dependency-free cases.
    import sys
    import project_test_environment
    monkeypatch.setattr(project_test_environment, 'prepare', lambda *a, **k: sys.executable)
