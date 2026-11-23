"""Native language-specific test plans must preserve project-owned commands."""
import json
from pathlib import Path
from unittest.mock import patch
import pytest
from test_recipes import describe
from project_native_preflight import inspect_toolchain
from project_test_environment import plan, declared_requirements


def node_project(tmp_path, manager, lock):
    (tmp_path / 'package.json').write_text(json.dumps({'name': 'example', 'packageManager':manager+'@9.0.0', 'scripts': {'test': 'vitest run'}}))
    (tmp_path / lock).write_text('lock')
    return tmp_path


@pytest.mark.parametrize('manager,lock,expected',[
    ('npm','package-lock.json','npm'),
    ('pnpm','pnpm-lock.yaml','node-pnpm-tests'),
    ('yarn','yarn.lock','node-yarn-tests'),
    ('bun','bun.lock','node-bun-tests'),
])
def test_node_uses_own_lockfile_manager(tmp_path, manager, lock, expected):
    node_project(tmp_path,manager,lock)
    with patch('technology_detection.detect_project',return_value={'root_technologies': {'node'}}):
        recipe=describe(tmp_path,'generic-project','1.0')
    assert recipe['mode']==expected
    assert Path(recipe['commands'][0][0]).stem.lower() in (manager, manager+'.cmd')
    assert lock in recipe['fingerprints']
    assert recipe['commands'][-1][1:] in (['test'], ['run','test'])


def test_node_conflicting_managers_fail_closed(tmp_path):
    node_project(tmp_path,'pnpm','pnpm-lock.yaml')
    (tmp_path/'yarn.lock').write_text('lock')
    with patch('technology_detection.detect_project',return_value={'root_technologies': {'node'}}):
        with pytest.raises(ValueError,match='belirsiz'):
            describe(tmp_path,'generic-project','1.0')


def test_missing_native_tool_is_actionable(tmp_path):
    recipe={'mode':'go-tests','commands':[['go','test','./...']]}
    with pytest.raises(RuntimeError,match='go'):
        inspect_toolchain(recipe,tmp_path,emit=lambda _:None,which=lambda _:None)


def test_python_environment_hash_changes_with_deps(tmp_path):
    req=tmp_path/'requirements.txt'
    req.write_text('pytest==9.0.0\n')
    old=plan(tmp_path,'pytest',cache_root=tmp_path/'cache')
    req.write_text('pytest==9.1.0\n')
    new=plan(tmp_path,'pytest',cache_root=tmp_path/'cache')
    assert old['key']!=new['key']
    assert old['root']!=new['root']


def test_python_unsafe_direct_url_fails_before_install(tmp_path):
    (tmp_path/'requirements.txt').write_text('some-lib @ https://example.test/x.whl')
    with pytest.raises(ValueError,match='güvenli olmayan'):
        declared_requirements(tmp_path)


def test_recognized_project_unittest_runner_beats_pytest(tmp_path):
    tests=tmp_path/'tests'
    tests.mkdir()
    (tests/'test_example.py').write_text('import unittest\nclass T(unittest.TestCase):\n def test_x(self): assert True\n')
    (tmp_path/'Test-Tam-Regresyon.py').write_text("import subprocess\n# 'unittest' 'discover' 'tests' test_files\n")
    with patch('technology_detection.detect_project',return_value={'root_technologies': {'python'}}):
        recipe=describe(tmp_path,'generic-project','1.0')
    assert recipe['mode']=='project-unittest-regression'
    assert recipe['commands'][0][-1]=='Test-Tam-Regresyon.py'
