import json
from types import SimpleNamespace
import pytest
pytestmark = pytest.mark.usefixtures("registered_test_apps")
from common_job_workspace import create, record, state
from common_job_test import execute as run_tests
from common_job_build import execute as build
from common_recipe_audit import inspect_source
from test_recipes import describe


def _teacher_ci_files(source):
    (source / 'tsconfig.json').write_text('{}')
    (source / 'eslint.config.mjs').write_text('export default [];')
    workflows = source / '.github' / 'workflows'
    workflows.mkdir(parents=True, exist_ok=True)
    workflow = workflows / 'ci.yml'
    workflow.write_text(
        'name: checks\njobs:\n  test:\n    steps:\n'
        '      - run: npm ci\n'
        '      - run: npx tsc --noEmit\n'
        '      - run: npx eslint app/api/sinav-hesap-kayit/origin-guard.ts app/api/sinav-hesap-kayit/origin-guard.test.ts app/ayarlar/UpdateCheck.tsx app/ayarlar/update-version.ts\n'
        '      - run: npx --yes tsx --test app/api/sinav-hesap-kayit/origin-guard.test.ts app/ayarlar/UpdateCheck.test.ts\n')
    for name in (
            'app/api/sinav-hesap-kayit/origin-guard.ts',
            'app/api/sinav-hesap-kayit/origin-guard.test.ts',
            'app/ayarlar/UpdateCheck.tsx',
            'app/ayarlar/update-version.ts',
            'app/ayarlar/UpdateCheck.test.ts'):
        path = source / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text('export {};')


@pytest.fixture
def node_job(tmp_path, monkeypatch):
    import common_job_source
    monkeypatch.setattr(common_job_source, 'run', lambda *args, **kwargs: 'a' * 40 if 'rev-parse' in args else '')
    path = create(tmp_path / 'Jobs', 'rundows', '1.2.3')
    (path / 'source' / 'package.json').write_text(json.dumps({'scripts': {'test': 'node tests.js'}}))
    (path / 'source' / 'package-lock.json').write_text('{}')
    (path / 'source' / 'Windows_Kurulum_Olustur.ps1').write_text('# synthetic build entry')
    record(path, 'source', {'commit': 'a' * 40})
    return path


def test_node_uses_actual_npm_test_and_records_recipe(node_job):
    calls = []
    def runner(command, **kwargs):
        calls.append(command)
        return SimpleNamespace(returncode=0)
    result = run_tests(node_job, authorized=True, runner=runner)
    assert calls[0][0] in ('npm', 'npm.cmd') and calls[0][1:] == ['ci']
    assert calls[1][0] in ('npm', 'npm.cmd') and calls[1][1:] == ['test']
    assert result['recipe']['mode'] == 'npm'
    assert 'package.json' in result['recipe']['fingerprints']
    assert result['report_kind'] == 'command-exit-checks'


def test_script_change_blocks_build_even_if_git_boundary_reports_clean(node_job):
    run_tests(node_job, authorized=True, runner=lambda *a, **k: SimpleNamespace(returncode=0))
    (node_job / 'source' / 'package.json').write_text(json.dumps({'scripts': {'test': 'node other-tests.js'}}))
    with pytest.raises(ValueError, match='eski iş akışında çalıştırılamaz|tarifi veya commit değişti'):
        build(node_job, authorized=True, runner=lambda *a, **k: pytest.fail('must not build stale tests'))


def test_recipe_change_during_test_is_not_saved(node_job):
    def runner(*args, **kwargs):
        (node_job / 'source' / 'package.json').write_text(json.dumps({'scripts': {'test': 'node changed.js'}}))
        return SimpleNamespace(returncode=0)
    with pytest.raises(ValueError, match='sırasında tarif değişti'):
        run_tests(node_job, authorized=True, runner=runner)
    assert 'test' not in state(node_job)['steps']


def test_missing_test_script_is_blocked_not_a_syntax_success(node_job):
    (node_job / 'source' / 'package.json').write_text(json.dumps({'scripts': {'build': 'next build'}}))
    result = inspect_source(node_job / 'source', 'rundows', '1.2.3')
    assert not result['test_available'] and not result['ready_for_build']
    called = []

    def forbidden_runner(*args, **kwargs):
        called.append((args, kwargs))
        pytest.fail('Eksik test tarifi herhangi bir komutu çalıştıramaz')

    with pytest.raises(ValueError) as error:
        run_tests(node_job, authorized=True, runner=forbidden_runner)
    # The interface may reword diagnostics, but it must identify the missing
    # test contract and never authorize execution or retain success evidence.
    diagnostic = str(error.value).casefold()
    assert 'test' in diagnostic and ('tarif' in diagnostic or 'betiğ' in diagnostic)
    assert called == []
    steps = state(node_job)['steps']
    assert 'test' not in steps and 'build' not in steps
    assert not (node_job / 'tests.xml').exists()
    with pytest.raises(ValueError):
        build(node_job, authorized=True, runner=forbidden_runner)
    assert called == []


def test_failed_npm_test_removes_previous_success(node_job):
    run_tests(node_job, authorized=True, runner=lambda *a, **k: SimpleNamespace(returncode=0))
    with pytest.raises(RuntimeError):
        run_tests(node_job, authorized=True, runner=lambda *a, **k: SimpleNamespace(returncode=2))
    assert 'test' not in state(node_job)['steps']


def test_mixed_python_node_project_validates_both_test_suites(node_job):
    (node_job / 'source' / 'tests').mkdir()
    (node_job / 'source' / 'tests' / 'test_sample.py').write_text('def test_sample(): pass')
    recipe = describe(node_job / 'source', 'rundows', '1.2.3')
    assert recipe['mode'] == 'python-node-full-validation'
    commands = recipe['commands']
    assert any('-m' in cmd and 'pytest' in cmd and 'tests' in cmd for cmd in commands)
    assert any(cmd[0] in ('npm', 'npm.cmd') and cmd[-2:] == ['run', 'test'] for cmd in commands)
    assert 'package.json' in recipe['fingerprints']
    assert 'tests/test_sample.py' in recipe['fingerprints']


def test_unverified_windows_recipe_stays_blocked_with_test_script(tmp_path):
    package = {'scripts': {'build': 'next build', 'lint': 'eslint'}}
    (tmp_path / 'package.json').write_text(json.dumps(package))
    (tmp_path / 'package-lock.json').write_text('{}')
    _teacher_ci_files(tmp_path)
    result = inspect_source(tmp_path, 'ogretmen-asistani', '1.2.3')
    assert result['test_available'] is False
    assert result['build_enabled'] is False
    assert result['ready_for_build'] is False
    assert 'test' in result['test_problem'].casefold()


def test_unverified_ci_workflow_cannot_replace_missing_native_test_script(tmp_path):
    package = {'scripts': {'build': 'next build', 'lint': 'eslint'}}
    (tmp_path / 'package.json').write_text(json.dumps(package))
    (tmp_path / 'package-lock.json').write_text('{}')
    _teacher_ci_files(tmp_path)
    # A CI YAML file is not a project-owned authorized test contract. The
    # safety-first test selector must not execute its shell commands implicitly.
    with pytest.raises(ValueError) as error:
        describe(tmp_path, 'ogretmen-asistani', '1.0.1')
    assert 'test' in str(error.value).casefold()
