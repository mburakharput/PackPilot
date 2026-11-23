"""The real Windows generic job supplies a process runner; collection must still happen."""
import json
from profile_test_cli import execute
from shared_test_execution import run_project_test


def _project(root):
    (root / 'tests').mkdir()
    (root / 'requirements.txt').write_text('PySide6==6.12.0\n', encoding='utf-8')
    (root / 'tests' / '_cases.py').write_text('VALUE=7\n', encoding='utf-8')
    (root / 'tests' / 'test_a.py').write_text(
        'from _cases import VALUE\ndef test_a(): assert VALUE == 7\n', encoding='utf-8')
    (root / 'tests' / 'test_helper_only.py').write_text('from _cases import VALUE\n', encoding='utf-8')
    (root / 'tests' / 'test_b.py').write_text('def test_b(): assert True\n', encoding='utf-8')


def _managed_runner(command, **options):
    # Matches the live runner from generic_exe.planned_project_checks.
    return run_project_test(command, source=options['cwd'], child_env=options['env'],
                            on_line=options.get('on_line'))


def test_real_managed_runner_discovers_and_filters_helpers(tmp_path):
    _project(tmp_path)
    output = []
    result = execute('generic-project', tmp_path, '', source_analysis=False,
                     runner=_managed_runner, windows=False, emit=output.append)
    assert result['command_count'] == 2
    assert result['declared_file_count'] == 3
    assert result['collected_test_count'] == 2
    assert any(line.startswith('TEST_COLLECTION_COVERAGE=') for line in output)
    assert sum(' PASSED' in line for line in output) == 2
    assert not any('Aktif test dosyası: tests/test_helper_only.py' in line for line in output)
    coverage = next(json.loads(line.partition('=')[2]) for line in output
                    if line.startswith('TEST_COLLECTION_COVERAGE='))
    assert coverage['non_test_files'] == 1


def test_managed_runner_stops_on_failed_real_test(tmp_path):
    import pytest
    _project(tmp_path)
    (tmp_path / 'tests' / 'test_a.py').write_text('def test_a(): assert False\n', encoding='utf-8')
    output = []
    with pytest.raises(RuntimeError, match='Test komutu 1 başarısız'):
        execute('generic-project', tmp_path, '', source_analysis=False,
                runner=_managed_runner, windows=False, emit=output.append)
    assert any('TEST_COLLECTION_COVERAGE=' in line for line in output)
    assert not any('Aktif test dosyası: tests/test_b.py' in line for line in output)


def test_managed_runner_blocks_collection_import_failure(tmp_path):
    import pytest
    _project(tmp_path)
    (tmp_path / 'tests' / 'test_a.py').write_text('import nonexistent_r422_module\n', encoding='utf-8')
    output = []
    with pytest.raises(RuntimeError, match='keşfi başarısız'):
        execute('generic-project', tmp_path, '', source_analysis=False,
                runner=_managed_runner, windows=False, emit=output.append)
    assert not any('Aktif test dosyası:' in line for line in output)
