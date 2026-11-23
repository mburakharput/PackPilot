"""r428: independently configured nested Node apps must not be silently skipped."""
import json
from pathlib import Path
from unittest.mock import patch
import pytest
from test_recipes import describe


def pkg(root, sub, *, script=True, lock=True):
    parent = root / sub
    parent.mkdir(parents=True, exist_ok=True)
    (parent / 'package.json').write_text(json.dumps({'scripts': {'test': 'vitest run', 'typecheck': 'tsc --noEmit', 'build': 'vite build'} if script else {}}))
    if lock:
        (parent / 'package-lock.json').write_text('{}')
    (parent / 'src').mkdir()
    (parent / 'src' / 'index.ts').write_text('export const x = 1;')
    return parent


def recipe(root, tech):
    with patch('technology_detection.detect_project', return_value={'root_technologies': tech}):
        return describe(root, 'kapcatch', '1.0')


def test_two_nested_node_packages_have_all_gates(tmp_path):
    pkg(tmp_path, 'extension')
    pkg(tmp_path, 'desktop')
    r = recipe(tmp_path, {'node'})
    assert r['mode'] == 'node-full-validation'
    assert len(r['commands']) == 8
    for sub in ('extension', 'desktop'):
        assert ['npm', '--prefix', sub, 'ci'] in [[c[0].replace('.cmd', ''), *c[1:]] for c in r['commands']]
        assert any(c[-2:] == ['run', 'build'] and sub in c for c in r['commands'])
        assert f'{sub}/src/index.ts' in r['fingerprints']


def test_python_and_nested_node_keep_all_gates(tmp_path):
    (tmp_path / 'tests').mkdir()
    (tmp_path / 'tests' / 'test_a.py').write_text('def test_a(): assert True')
    pkg(tmp_path, 'installer')
    r = recipe(tmp_path, {'python', 'node'})
    assert r['mode'] == 'python-node-full-validation'
    assert any('-m' in c and 'pytest' in c for c in r['commands'])
    assert any('installer' in c and c[-1] == 'build' for c in r['commands'])


def test_nested_node_source_changes_invalidate_fingerprints(tmp_path):
    p = pkg(tmp_path, 'extension')
    before = recipe(tmp_path, {'node'})['fingerprints']['extension/src/index.ts']
    (p / 'src' / 'index.ts').write_text('export const x = 2;')
    after = recipe(tmp_path, {'node'})['fingerprints']['extension/src/index.ts']
    assert before != after


def test_nested_pnpm_manager_runs_with_own_lockfile(tmp_path):
    p = pkg(tmp_path, 'extension', lock=False)
    (p / 'pnpm-lock.yaml').write_text('lockfileVersion: 9.0')
    r = recipe(tmp_path, {'node'})
    assert any([Path(c[0]).name.casefold().removesuffix('.cmd'), *c[1:3]] == ['pnpm', '--dir', 'extension'] and c[-2:] == ['run', 'test'] for c in r['commands'])
    assert any([Path(c[0]).name.casefold().removesuffix('.cmd'), *c[1:3]] == ['pnpm', '--dir', 'extension'] and c[-2:] == ['install', '--frozen-lockfile'] for c in r['commands'])


def test_nested_symlink_ignored(tmp_path):
    external = tmp_path.parent / (tmp_path.name + '-external')
    pkg(external, 'real')
    try:
        (tmp_path / 'extension').symlink_to(external / 'real', target_is_directory=True)
    except (OSError, NotImplementedError):
        pytest.skip('symlink restricted')
    with pytest.raises(Exception):
        recipe(tmp_path, {'node'})
