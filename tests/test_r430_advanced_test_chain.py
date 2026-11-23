"""r430 full validation: direct translation, isolation, native managers."""
import json
from pathlib import Path
from unittest.mock import patch
import pytest
from test_recipes import describe
from project_test_environment import plan


def recipe(root):
    with patch('technology_detection.detect_project', return_value={'root_technologies': {'python', 'node'}}):
        return describe(root, 'kapcatch', '1.0')


def test_simple_windows_chain_uses_direct_commands_and_npm_ci(tmp_path):
    (tmp_path / 'tests').mkdir()
    (tmp_path / 'tests' / 'test_one.py').write_text('def test_ok(): assert True')
    (tmp_path / 'package.json').write_text(json.dumps({'scripts': {
        'test': 'vitest run', 'typecheck': 'tsc --noEmit', 'build': 'vite build'}}))
    (tmp_path / 'package-lock.json').write_text('{}')
    (tmp_path / 'run-tests.cmd').write_text('@echo off\npython -m pytest -v tests\nnpm run test\nnpm run typecheck\nnpm run build\n')
    r = recipe(tmp_path)
    assert r['mode'] == 'verified-windows-test-chain'
    assert len(r['commands']) == 5
    assert r['commands'][1][-1] == 'ci'
    assert [c[-1] for c in r['commands'][2:]] == ['test', 'typecheck', 'build']
    assert 'run-tests.cmd' in r['fingerprints']
    assert 'tests/test_one.py' in r['fingerprints']


def test_unsafe_shell_flow_blocks_fallback(tmp_path):
    (tmp_path / 'tests').mkdir()
    (tmp_path / 'tests' / 'test_one.py').write_text('def test_ok(): assert True')
    (tmp_path / 'run-tests.cmd').write_text('@echo off\nif exist tests python -m pytest tests\n')
    with pytest.raises(ValueError, match='karmaşık akış'):
        recipe(tmp_path)


def test_unknown_shell_tool_blocks_fallback(tmp_path):
    (tmp_path / 'tests').mkdir()
    (tmp_path / 'tests' / 'test_one.py').write_text('def test_ok(): assert True')
    (tmp_path / 'run-tests.ps1').write_text('Invoke-WebRequest https://example.com/run.ps1\n')
    with pytest.raises(ValueError, match='doğrulanamayan komut'):
        recipe(tmp_path)


def test_launcher_in_installer_selects_installer_tests(tmp_path):
    (tmp_path / 'installer' / 'tests').mkdir(parents=True)
    (tmp_path / 'installer' / 'tests' / 'test_smoke.py').write_text('def test_ok(): assert True')
    (tmp_path / 'installer' / 'run-tests.bat').write_text('@echo off\npython -m pytest -v tests\n')
    r = recipe(tmp_path)
    assert r['mode'] == 'verified-windows-test-chain'
    assert r['commands'][0][-1] == 'installer/tests'


def test_nested_yarn_and_bun_have_native_directory_switches(tmp_path):
    for sub, lock in [('desktop', 'yarn.lock'), ('extension', 'bun.lock')]:
        node = tmp_path / sub
        node.mkdir()
        (node / 'package.json').write_text(json.dumps({'scripts': {'test': 'vitest run'}}))
        (node / lock).write_text('lock')
    r = recipe(tmp_path)
    assert any([Path(c[0]).name.casefold().removesuffix('.cmd'), *c[1:3]] == ['yarn', '--cwd', 'desktop'] and c[-2:] == ['run', 'test'] for c in r['commands'])
    assert any([Path(c[0]).name.casefold().removesuffix('.exe'), *c[1:3]] == ['bun', '--cwd', 'extension'] and c[-2:] == ['run', 'test'] for c in r['commands'])


def test_per_component_dependencies_can_be_planned_separately(tmp_path):
    for sub, dep in [('backend', 'somepackage==1.0'), ('installer', 'somepackage==2.0')]:
        (tmp_path / sub).mkdir()
        (tmp_path / sub / 'requirements-test.txt').write_text(dep + '\n')
    a = plan(tmp_path / 'backend', 'pytest', cache_root=tmp_path / 'cache', include_nested=False)
    b = plan(tmp_path / 'installer', 'pytest', cache_root=tmp_path / 'cache', include_nested=False)
    assert a['root'] != b['root']
    assert a['dependencies'] != b['dependencies']


def test_pnpm_workspace_children_share_one_root_install(tmp_path):
    (tmp_path / 'package.json').write_text(json.dumps({'packageManager': 'pnpm@9.0.0', 'scripts': {}}))
    (tmp_path / 'pnpm-lock.yaml').write_text('lockfileVersion: 9.0')
    (tmp_path / 'pnpm-workspace.yaml').write_text("packages:\n  - 'apps/*'\n")
    for name in ('one', 'two'):
        app = tmp_path / 'apps' / name
        app.mkdir(parents=True)
        (app / 'package.json').write_text(json.dumps({'name': name, 'scripts': {
            'test': 'vitest run', 'typecheck': 'tsc --noEmit', 'build': 'vite build'}}))
    r = recipe(tmp_path)
    install = [c for c in r['commands'] if 'install' in c]
    assert len(install) == 1
    assert [Path(install[0][0]).name.casefold().removesuffix('.cmd'), *install[0][1:]] == ['pnpm', 'install', '--frozen-lockfile']
    for name in ('one', 'two'):
        assert any([Path(c[0]).name.casefold().removesuffix('.cmd'), *c[1:3]] == ['pnpm', '--filter', './apps/' + name] and c[-2:] == ['run', 'test'] for c in r['commands'])
    assert 'pnpm-workspace.yaml' in r['fingerprints']
    assert 'apps/one/package.json' in r['fingerprints']


def test_npm_workspace_multiple_members(tmp_path):
    (tmp_path / 'package.json').write_text(json.dumps({'workspaces': ['packages/*'], 'scripts': {}}))
    (tmp_path / 'package-lock.json').write_text('{}')
    for name in ('alpha', 'beta'):
        app = tmp_path / 'packages' / name
        app.mkdir(parents=True)
        (app / 'package.json').write_text(json.dumps({'name': name, 'scripts': {'test': 'vitest run'}}))
    r = recipe(tmp_path)
    assert sum(Path(c[0]).name.casefold().removesuffix('.cmd') == 'npm' and c[1:] == ['ci'] for c in r['commands']) == 1
    assert any([Path(c[0]).name.casefold().removesuffix('.cmd'), *c[1:3]] == ['npm', '--workspace', 'packages/alpha'] for c in r['commands'])
    assert any([Path(c[0]).name.casefold().removesuffix('.cmd'), *c[1:3]] == ['npm', '--workspace', 'packages/beta'] for c in r['commands'])


def test_yarn_workspace_missing_safe_name_fails_closed(tmp_path):
    (tmp_path / 'package.json').write_text(json.dumps({'workspaces': ['apps/*'], 'packageManager': 'yarn@1.22.0'}))
    (tmp_path / 'yarn.lock').write_text('lock')
    app = tmp_path / 'apps' / 'client'
    app.mkdir(parents=True)
    (app / 'package.json').write_text(json.dumps({'scripts': {'test': 'vitest run'}}))
    with pytest.raises(ValueError, match='paket adı eksik'):
        recipe(tmp_path)


def test_nested_python_suites_get_separate_commands(tmp_path):
    for component, version in (('backend', '1.0'), ('installer', '2.0')):
        t = tmp_path / component / 'tests'
        t.mkdir(parents=True)
        (t / 'test_one.py').write_text('def test_one(): assert True')
        (tmp_path / component / 'requirements.txt').write_text(f'somepackage=={version}\n')
    r = recipe(tmp_path)
    assert r['mode'] == 'python-multi-project-validation'
    commands = [c for c in r['commands'] if '-m' in c and 'pytest' in c]
    assert len(commands) == 2
    assert len({c[-1] for c in commands}) == 2


def test_installer_unittest_discover_rewrites_own_suite(tmp_path):
    (tmp_path / 'installer' / 'tests').mkdir(parents=True)
    (tmp_path / 'installer' / 'tests' / 'test_foo.py').write_text('import unittest\n')
    (tmp_path / 'installer' / 'run-tests.cmd').write_text('@echo off\npython -m unittest discover -s tests -v\n')
    r = recipe(tmp_path)
    assert ['-m', 'unittest', 'discover', '-s', 'installer/tests', '-v'] == r['commands'][0][1:]


def test_unsupported_pytest_option_fails_closed(tmp_path):
    (tmp_path / 'tests').mkdir()
    (tmp_path / 'tests' / 'test_foo.py').write_text('def test_foo(): assert True\n')
    (tmp_path / 'run-tests.cmd').write_text('@echo off\npython -m pytest -k smoke tests\n')
    with pytest.raises(ValueError, match='Test seçeneği'):
        recipe(tmp_path)


def test_execute_routes_python_components_to_separate_environments(tmp_path, monkeypatch):
    import sys
    import subprocess
    import profile_test_cli
    import project_test_environment
    root = tmp_path
    for name in ('backend', 'installer'):
        (root / name / 'tests').mkdir(parents=True)
    result = {'mode': 'python-multi-project-validation', 'fingerprints': {},
              'commands': [[sys.executable, '-m', 'pytest', '-v', f'{name}/tests']
                           for name in ('backend', 'installer')]}
    monkeypatch.setattr(profile_test_cli, 'describe', lambda *a: result)
    monkeypatch.setenv('PACKPILOT_TEST_ENV_AUTO', '1')
    scopes = []
    def fake_plan(source, mode, *, include_nested):
        scopes.append((source, mode, include_nested))
        return {'scope': str(source)}
    monkeypatch.setattr(project_test_environment, 'plan', fake_plan)
    monkeypatch.setattr(project_test_environment, 'prepare',
                        lambda spec, **k: spec['scope'] + '/python')
    commands = []
    def runner(command, **kwargs):
        commands.append(command)
        return subprocess.CompletedProcess(command, 0, '', '')
    runner._packpilot_real_runner = True
    profile_test_cli.execute('kapcatch', root, '1.0', runner=runner,
                             windows=False, source_analysis=False, emit=lambda _: None)
    assert [str(x[0].relative_to(root)) for x in scopes] == ['backend', 'installer']
    assert all(mode == 'pytest' and nested is False for _, mode, nested in scopes)
    assert commands[0][0] != commands[1][0]


def test_dynamic_python_service_component_discovered(tmp_path):
    t = tmp_path / 'services' / 'transcode' / 'tests'
    t.mkdir(parents=True)
    (t / 'test_codec.py').write_text('def test_codec(): assert True')
    (t.parent / 'requirements-test.txt').write_text('pytest==9.0.0\n')
    r = recipe(tmp_path)
    assert any('services/transcode/tests' in c for c in r['commands'])
    assert 'services/transcode/tests/test_codec.py' in r['fingerprints']
    assert 'services/transcode/requirements-test.txt' in r['fingerprints']


def test_dynamic_python_service_own_regression_detected(tmp_path):
    t = tmp_path / 'services' / 'transcode' / 'tests'
    t.mkdir(parents=True)
    (t / 'test_codec.py').write_text('import unittest')
    script = t.parent / 'run_tests.py'
    script.write_text('import subprocess, unittest\ndef test_files(): pass\nsubprocess.run(["python", "-m", "unittest", "discover"])')
    r = recipe(tmp_path)
    assert r['mode'] == 'project-unittest-regression'
    assert r['commands'][0][-1] == 'services/transcode/run_tests.py'


def test_workspace_unsupported_glob_does_not_claim_success(tmp_path):
    (tmp_path / 'package.json').write_text(json.dumps({'workspaces': ['apps/**']}))
    (tmp_path / 'package-lock.json').write_text('{}')
    with pytest.raises(ValueError, match='workspace kalıbı'):
        recipe(tmp_path)


def test_empty_unittest_environment_still_isolated(tmp_path):
    from project_test_environment import plan
    spec = plan(tmp_path, 'project-unittest-regression', cache_root=tmp_path / 'cache')
    assert spec is not None
    assert spec['dependencies'] == []
