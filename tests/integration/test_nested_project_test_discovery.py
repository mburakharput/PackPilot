"""r426: nested project-owned regression entries, safety and ambiguity."""
from pathlib import Path
from unittest.mock import patch
import pytest
from test_recipes import describe

RUNNER = '''import subprocess
from pathlib import Path

def test_files():
    return list(Path('tests').glob('test_*.py'))

def main():
    subprocess.run(['python', '-m', 'unittest', 'discover', '-s', 'tests'])
'''


def recipe_in(tmp_path, folder):
    (tmp_path / 'tests').mkdir(exist_ok=True)
    (tmp_path / 'tests' / 'test_demo.py').write_text('import unittest\n')
    target = tmp_path / folder / 'run_tests.py'
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(RUNNER)
    with patch('technology_detection.detect_project', return_value={'root_technologies': {'python'}}):
        result = describe(tmp_path, 'sample-app', '1.0')
    assert result['mode'] == 'project-unittest-regression'
    assert result['commands'][0][-1] == target.relative_to(tmp_path).as_posix()
    assert target.relative_to(tmp_path).as_posix() in result['fingerprints']


@pytest.mark.parametrize('folder', ['installer', 'scripts', 'tools', 'dev', 'ci',
                                     'tests', 'installer/scripts', 'installer/tests'])
def test_nested_project_runner(tmp_path, folder):
    recipe_in(tmp_path, folder)


def test_ambiguous_runners_rejected(tmp_path):
    (tmp_path / 'tests').mkdir()
    (tmp_path / 'tests' / 'test_demo.py').write_text('import unittest\n')
    (tmp_path / 'run_tests.py').write_text(RUNNER)
    (tmp_path / 'installer').mkdir()
    (tmp_path / 'installer' / 'run_tests.py').write_text(RUNNER)
    with patch('technology_detection.detect_project', return_value={'root_technologies': {'python'}}):
        with pytest.raises(ValueError, match='Birden fazla'):
            describe(tmp_path, 'sample-app', '1.0')


def test_unverified_named_script_falls_back(tmp_path):
    (tmp_path / 'tests').mkdir()
    (tmp_path / 'tests' / 'test_demo.py').write_text('def test_demo(): assert True\n')
    (tmp_path / 'installer').mkdir()
    (tmp_path / 'installer' / 'run_tests.py').write_text('print("no test runner")\n')
    with patch('technology_detection.detect_project', return_value={'root_technologies': {'python'}}):
        recipe = describe(tmp_path, 'sample-app', '1.0')
    assert recipe['mode'] == 'pytest'


def test_linked_runner_not_trusted(tmp_path):
    (tmp_path / 'tests').mkdir()
    (tmp_path / 'tests' / 'test_demo.py').write_text('def test_demo(): assert True\n')
    outside = tmp_path.parent / (tmp_path.name + '-external.py')
    outside.write_text(RUNNER)
    (tmp_path / 'installer').mkdir()
    try:
        (tmp_path / 'installer' / 'run_tests.py').symlink_to(outside)
    except (NotImplementedError, OSError):
        pytest.skip('Symlinks unavailable')
    with patch('technology_detection.detect_project', return_value={'root_technologies': {'python'}}):
        recipe = describe(tmp_path, 'sample-app', '1.0')
    assert recipe['mode'] == 'pytest'


def test_nested_explicit_contract_beats_fallback(tmp_path):
    import json
    (tmp_path / 'tests').mkdir()
    (tmp_path / 'tests' / 'test_demo.py').write_text('import unittest\n')
    (tmp_path / 'installer').mkdir()
    (tmp_path / 'installer' / 'packpilot-tests.json').write_text(json.dumps({
        'schema': 1, 'app': 'sample-app',
        'commands': [['python', '-m', 'unittest', 'discover', '-s', 'tests']],
        'inputs': ['tests/test_demo.py']
    }))
    with patch('technology_detection.detect_project', return_value={'root_technologies': {'python'}}):
        recipe = describe(tmp_path, 'sample-app', '1.0')
    assert recipe['mode'] == 'project-declared-tests'
    assert 'installer/packpilot-tests.json' in recipe['fingerprints']


def test_ambiguous_explicit_contracts_rejected(tmp_path):
    import json
    data = {'schema': 1, 'app': 'sample-app',
            'commands': [['python', '-m', 'unittest', 'discover', '-s', 'tests']],
            'inputs': ['tests/test_demo.py']}
    (tmp_path / 'tests').mkdir()
    (tmp_path / 'tests' / 'test_demo.py').write_text('import unittest\n')
    (tmp_path / 'packpilot-tests.json').write_text(json.dumps(data))
    (tmp_path / 'installer').mkdir()
    (tmp_path / 'installer' / 'packpilot-tests.json').write_text(json.dumps(data))
    with patch('technology_detection.detect_project', return_value={'root_technologies': {'python'}}):
        with pytest.raises(ValueError, match='Birden fazla proje test sözleşmesi'):
            describe(tmp_path, 'sample-app', '1.0')
