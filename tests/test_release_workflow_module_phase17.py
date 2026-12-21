"""Regression guard for moving release actions out of MainWindow."""
import ast
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MAIN = ast.parse((ROOT / 'main.py').read_text(encoding='utf-8'))
RELEASE = ast.parse((ROOT / 'src/publishing/release_workflow_actions.py').read_text(encoding='utf-8'))
ACTIONS = {
    '_select_release_job', '_release_public_key', '_change_release_job',
    '_automatic_prepare_publish', '_prepare_full_draft', '_prepare_local_draft',
    '_retry_local_draft', '_cleanup_local_candidate', '_prepare_managed_candidate',
    '_sign_managed_candidate', '_sign_mizansen_bridge', '_sign_and_prepare_draft',
    '_inspect_release_job', '_create_release_draft', '_verify_release_draft',
    '_publish_release_job',
}


def _cls(tree, name):
    return next(n for n in tree.body if isinstance(n, ast.ClassDef) and n.name == name)


def test_release_actions_all_live_in_one_mixin():
    main = _cls(MAIN, 'MainWindow')
    mixin = _cls(RELEASE, 'ReleaseWorkflowActionsMixin')
    assert ACTIONS <= {m.name for m in mixin.body if isinstance(m, ast.FunctionDef)}
    assert not ACTIONS & {m.name for m in main.body if isinstance(m, ast.FunctionDef)}
    assert 'ReleaseWorkflowActionsMixin' in [base.id for base in main.bases if isinstance(base, ast.Name)]


def test_release_actions_preserve_explicit_approval_steps():
    mixin = _cls(RELEASE, 'ReleaseWorkflowActionsMixin')
    methods = {n.name: n for n in mixin.body if isinstance(n, ast.FunctionDef)}
    names = lambda method: {n.id for n in ast.walk(method) if isinstance(n, ast.Name)}
    assert 'ask_publication_approval' in names(methods['_publish_release_job'])
    assert 'publication_windows_test_args' in names(methods['_publish_release_job'])
    assert 'validate' in names(methods['_select_release_job'])
    assert '_start_automatic_stages' in ast.unparse(methods['_prepare_full_draft'])
    assert '_launch' not in ast.unparse(methods['_prepare_full_draft'])


def test_release_module_resolves_shared_project_paths_without_main_import():
    assert not any(isinstance(n, ast.ImportFrom) and n.module == 'main' for n in RELEASE.body)
    assignments = {target.id for n in RELEASE.body if isinstance(n, ast.Assign)
                   for target in n.targets if isinstance(target, ast.Name)}
    assert {'ROOT', 'SIGNING_SETTINGS'} <= assignments
